import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import yaml

from pipeline.ai import AIError
from pipeline.github import GitHubError
from pipeline.models import RepoMeta
from dataclasses import replace
from pipeline.runner import PipelineError, run_digest

NOW = datetime(2026, 12, 10, 0, 0, tzinfo=timezone.utc)


def make_repo(repo_id=1, full_name="acme/agent-kit"):
    return RepoMeta(
        repo_id=repo_id,
        full_name=full_name,
        owner=full_name.split("/")[0],
        name=full_name.split("/")[1],
        html_url=f"https://github.com/{full_name}",
        description="A small agent runtime with tool calling.",
        stars=1200,
        forks=30,
        language="Python",
        topics=("agent", "llm"),
        pushed_at=NOW - timedelta(days=1),
        archived=False,
        fork=False,
        license_spdx="MIT",
    )


class FakeGitHub:
    def __init__(self, repos=None):
        self.repos = repos if repos is not None else [make_repo()]
        self.calls = 0

    def search_all(self, query, **kwargs):
        self.calls += 1
        return list(self.repos)

    def close(self):
        pass


class FailingGitHub:
    def search_all(self, query, **kwargs):
        raise GitHubError("simulated failure")

    def close(self):
        pass


class FakeAI:
    def __init__(self, *, fail=False):
        self.calls = 0
        self.fail = fail

    def enrich(self, candidate):
        self.calls += 1
        if self.fail:
            raise AIError("simulated AI failure")
        return replace(
            candidate,
            score=0.97,
            summary_original="AI-generated abstractive summary.",
            summary_zh="AI 生成的中文摘要。",
            translated=True,
            ai_status="ok",
        )


class FakeNotifier:
    def __init__(self):
        self.calls = []

    def send(self, items, *, generated_at):
        self.calls.append((items, generated_at))
        return len(items)

    def close(self):
        pass


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        config = yaml.safe_load(
            Path("config.example.yaml").read_text(encoding="utf-8")
        )
        config["paths"] = {
            "data_dir": str(self.root),
            "database": str(self.root / "repodigest.sqlite3"),
            "projects_json": str(self.root / "projects.json"),
            "public_json": str(self.root / "web" / "projects.json"),
        }
        config["ai"]["enabled"] = False
        config["notify"]["webhook"]["enabled"] = True
        self.config = config
        self.config_path = self.root / "config.yaml"
        self.config_path.write_text(
            yaml.safe_dump(config, allow_unicode=True), encoding="utf-8"
        )
        self.categories_path = self.root / "categories.yaml"
        self.categories_path.write_text(
            Path("categories.example.yaml").read_text(encoding="utf-8"),
            encoding="utf-8",
        )

    def tearDown(self):
        self.tempdir.cleanup()

    def test_first_run_pushes_and_second_run_deduplicates(self):
        notifier = FakeNotifier()
        with mock.patch.dict(
            os.environ,
            {"WEBHOOK_URL": "https://hooks.example.invalid/repodigest"},
            clear=False,
        ):
            first = run_digest(
                str(self.config_path),
                str(self.categories_path),
                now=NOW,
                github_client=FakeGitHub(),
                notifier=notifier,
            )
            second = run_digest(
                str(self.config_path),
                str(self.categories_path),
                now=NOW,
                github_client=FakeGitHub(),
                notifier=notifier,
            )

        self.assertEqual(first.status, "ok")
        self.assertEqual(first.selected, 1)
        self.assertEqual(first.pushed, 1)
        self.assertEqual(first.webhook, "sent")
        self.assertEqual(second.pushed, 0)
        self.assertEqual(second.skipped_notified, 1)
        self.assertEqual(second.webhook, "skipped_no_new")
        self.assertEqual(len(notifier.calls), 1)

        document = json.loads(
            (self.root / "projects.json").read_text(encoding="utf-8")
        )
        self.assertEqual(document["items"][0]["id"], "acme/agent-kit")
        self.assertTrue((self.root / "web" / "projects.json").is_file())

    def test_dry_run_does_not_call_github(self):
        client = FakeGitHub()
        summary = run_digest(
            str(self.config_path),
            str(self.categories_path),
            dry_run=True,
            now=NOW,
            github_client=client,
        )
        self.assertEqual(summary.status, "dry_run")
        self.assertEqual(client.calls, 0)
        self.assertFalse((self.root / "projects.json").exists())

    def test_all_categories_failing_does_not_overwrite(self):
        output = self.root / "projects.json"
        output.write_text('{"schema_version":1,"generated_at":"x","items":[]}')
        with self.assertRaises(PipelineError):
            run_digest(
                str(self.config_path),
                str(self.categories_path),
                now=NOW,
                github_client=FailingGitHub(),
            )

    def test_link_rewrite_sets_display_url(self):
        self.config["link_rewrite"] = {
            "enabled": True,
            "template": "https://viewer.example/{owner}/{repo}",
            "allowed_schemes": ["https"],
        }
        self.config_path.write_text(
            yaml.safe_dump(self.config, allow_unicode=True), encoding="utf-8"
        )
        with mock.patch.dict(
            os.environ,
            {"WEBHOOK_URL": "https://hooks.example.invalid/repodigest"},
            clear=False,
        ):
            run_digest(
                str(self.config_path),
                str(self.categories_path),
                now=NOW,
                github_client=FakeGitHub(),
                notifier=FakeNotifier(),
            )
        document = json.loads(
            (self.root / "projects.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            document["items"][0]["display_url"],
            "https://viewer.example/acme/agent-kit",
        )



    def test_ai_enrichment_and_fallback(self):
        self.config["ai"]["enabled"] = True
        self.config["ai"]["max_candidates"] = 1
        self.config["ai"]["translate"] = True
        self.config_path.write_text(
            yaml.safe_dump(self.config, allow_unicode=True), encoding="utf-8"
        )

        ai = FakeAI()
        summary = run_digest(
            str(self.config_path),
            str(self.categories_path),
            now=NOW,
            github_client=FakeGitHub(),
            ai_enricher=ai,
        )
        self.assertEqual(summary.ai_attempted, 1)
        self.assertEqual(summary.ai_ok, 1)
        self.assertEqual(ai.calls, 1)
        document = json.loads(
            (self.root / "projects.json").read_text(encoding="utf-8")
        )
        self.assertEqual(document["items"][0]["ai_status"], "ok")
        self.assertEqual(document["items"][0]["summary_zh"], "AI 生成的中文摘要。")


    def test_ai_only_enriches_max_candidates(self):
        self.config["ai"]["enabled"] = True
        self.config["ai"]["max_candidates"] = 1
        self.config["ai"]["translate"] = True
        self.config_path.write_text(
            yaml.safe_dump(self.config, allow_unicode=True), encoding="utf-8"
        )
        repos = [
            make_repo(1, "acme/one"),
            make_repo(2, "acme/two"),
            make_repo(3, "acme/three"),
        ]
        ai = FakeAI()
        summary = run_digest(
            str(self.config_path),
            str(self.categories_path),
            now=NOW,
            github_client=FakeGitHub(repos=repos),
            ai_enricher=ai,
        )
        self.assertEqual(ai.calls, 1)
        self.assertEqual(summary.ai_attempted, 1)
        self.assertEqual(summary.ai_ok, 1)

    def test_ai_failure_falls_back_to_rule_summary(self):
        self.config["ai"]["enabled"] = True
        self.config["ai"]["max_candidates"] = 1
        self.config_path.write_text(
            yaml.safe_dump(self.config, allow_unicode=True), encoding="utf-8"
        )
        ai = FakeAI(fail=True)
        summary = run_digest(
            str(self.config_path),
            str(self.categories_path),
            now=NOW,
            github_client=FakeGitHub(),
            ai_enricher=ai,
        )
        self.assertEqual(summary.ai_attempted, 1)
        self.assertEqual(summary.ai_ok, 0)
        document = json.loads(
            (self.root / "projects.json").read_text(encoding="utf-8")
        )
        self.assertEqual(document["items"][0]["ai_status"], "fallback")
        self.assertEqual(document["items"][0]["translated"], False)

if __name__ == "__main__":
    unittest.main()

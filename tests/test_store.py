import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pipeline.config import validate_document
from pipeline.models import Candidate, RepoMeta
from pipeline.store import Store, StoreError

NOW = datetime(2026, 12, 10, 0, 0, tzinfo=timezone.utc)


def make_candidate(repo_id=1, full_name="acme/agent-kit", stars=1200, score=0.8):
    repo = RepoMeta(
        repo_id=repo_id,
        full_name=full_name,
        owner=full_name.split("/")[0],
        name=full_name.split("/")[1],
        html_url=f"https://github.com/{full_name}",
        description="A small agent runtime.",
        stars=stars,
        forks=10,
        language="Python",
        topics=("agent", "llm"),
        pushed_at=NOW - timedelta(days=1),
        archived=False,
        fork=False,
        license_spdx="MIT",
        category="ai-agents",
        category_name="AI Agents",
    )
    return Candidate(
        repo=repo,
        score=score,
        summary_original="A small agent runtime.",
        ai_status="disabled",
    )


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        self.db = self.root / "repodigest.sqlite3"
        self.projects = self.root / "projects.json"
        self.public = self.root / "web" / "projects.json"
        self.store = Store(
            self.db,
            projects_json=self.projects,
            public_json=self.public,
        )

    def tearDown(self):
        self.store.close()
        self.tempdir.cleanup()

    def test_upsert_deduplicates_by_repo_id(self):
        candidate = make_candidate()
        self.store.upsert([candidate], seen_at=NOW)
        self.store.upsert([candidate], seen_at=NOW)
        with sqlite3.connect(self.db) as connection:
            count = connection.execute("SELECT COUNT(*) FROM repos").fetchone()[0]
        self.assertEqual(count, 1)

    def test_notified_state_round_trip(self):
        candidate = make_candidate()
        self.store.upsert([candidate], seen_at=NOW)
        self.assertEqual(self.store.filter_unnotified([candidate]), [candidate])
        self.store.mark_notified([candidate], notified_at=NOW)
        self.assertEqual(self.store.filter_unnotified([candidate]), [])
        self.assertEqual(self.store.notified_ids([candidate]), {1})

    def test_write_projects_and_public_copy(self):
        candidate = make_candidate()
        self.store.upsert([candidate], seen_at=NOW)
        item = candidate.to_json(discovered_at=NOW)
        count = self.store.write_projects([item], generated_at=NOW)
        self.assertEqual(count, 1)
        document = json.loads(self.projects.read_text(encoding="utf-8"))
        self.assertEqual(validate_document(document, "projects.schema.json"), [])
        self.assertEqual(document["items"][0]["id"], "acme/agent-kit")
        self.assertTrue(self.public.is_file())

    def test_write_projects_merges_and_orders(self):
        first = make_candidate(repo_id=1, full_name="acme/one", score=0.7)
        second = make_candidate(repo_id=2, full_name="acme/two", score=0.9)
        self.store.upsert([first, second], seen_at=NOW)
        self.store.write_projects(
            [first.to_json(discovered_at=NOW)],
            generated_at=NOW,
        )
        self.store.write_projects(
            [second.to_json(discovered_at=NOW)],
            generated_at=NOW,
        )
        document = json.loads(self.projects.read_text(encoding="utf-8"))
        self.assertEqual([item["id"] for item in document["items"]], ["acme/two", "acme/one"])

    def test_invalid_existing_json_raises(self):
        self.projects.write_text("{not json", encoding="utf-8")
        candidate = make_candidate()
        with self.assertRaises(StoreError):
            self.store.write_projects(
                [candidate.to_json(discovered_at=NOW)],
                generated_at=NOW,
            )

    def test_run_lifecycle(self):
        run_id = self.store.start_run(NOW)
        self.store.finish_run(
            run_id,
            finished_at=NOW,
            status="ok",
            discovered=3,
            filtered=2,
            selected=1,
            pushed=1,
        )
        with sqlite3.connect(self.db) as connection:
            row = connection.execute(
                "SELECT status, discovered, filtered, selected, pushed FROM runs WHERE id = ?",
                (run_id,),
            ).fetchone()
        self.assertEqual(row, ("ok", 3, 2, 1, 1))


if __name__ == "__main__":
    unittest.main()

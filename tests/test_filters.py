import unittest
from datetime import datetime, timedelta, timezone

from pipeline.filters import filter_reason, rule_score, rule_summary
from pipeline.link_rewrite import rewrite_github_url
from pipeline.models import RepoMeta

NOW = datetime(2026, 12, 10, 0, 0, tzinfo=timezone.utc)


def make_repo(**overrides):
    values = {
        "repo_id": 1,
        "full_name": "acme/agent-kit",
        "owner": "acme",
        "name": "agent-kit",
        "html_url": "https://github.com/acme/agent-kit",
        "description": "A small agent runtime with tool calling.",
        "stars": 1200,
        "forks": 30,
        "language": "Python",
        "topics": ("agent", "llm"),
        "pushed_at": NOW - timedelta(days=1),
        "archived": False,
        "fork": False,
        "license_spdx": "MIT",
        "category": "ai-agents",
        "category_name": "AI Agents",
    }
    values.update(overrides)
    return RepoMeta(**values)


class FilterTests(unittest.TestCase):
    def reason(self, repo, **overrides):
        values = {
            "min_stars": 300,
            "max_age_days": 30,
            "exclude_archived": True,
            "exclude_forks": True,
            "blocked_owners": (),
            "blocked_repos": (),
            "now": NOW,
        }
        values.update(overrides)
        return filter_reason(repo, **values)

    def test_accepts_healthy_repo(self):
        self.assertIsNone(self.reason(make_repo()))

    def test_rejects_low_stars(self):
        self.assertIn("stars", self.reason(make_repo(stars=10)))

    def test_rejects_stale_repo(self):
        self.assertIn("stale", self.reason(make_repo(pushed_at=NOW - timedelta(days=90))))

    def test_rejects_archived_and_fork(self):
        self.assertEqual(self.reason(make_repo(archived=True)), "archived")
        self.assertEqual(self.reason(make_repo(fork=True)), "fork")

    def test_rejects_blocklists(self):
        self.assertEqual(
            self.reason(make_repo(), blocked_owners=("acme",)),
            "blocked owner",
        )
        self.assertEqual(
            self.reason(make_repo(), blocked_repos=("acme/agent-kit",)),
            "blocked repo",
        )

    def test_rejects_missing_pushed_at(self):
        self.assertEqual(self.reason(make_repo(pushed_at=None)), "missing pushed_at")

    def test_score_is_bounded_and_rewards_keywords(self):
        with_keywords = rule_score(
            make_repo(),
            max_age_days=30,
            keywords=("agent", "llm"),
            now=NOW,
        )
        without_keywords = rule_score(
            make_repo(),
            max_age_days=30,
            keywords=(),
            now=NOW,
        )
        self.assertGreaterEqual(with_keywords, 0.0)
        self.assertLessEqual(with_keywords, 1.0)
        self.assertGreater(with_keywords, without_keywords)

    def test_summary_truncates(self):
        summary = rule_summary(make_repo(description="x" * 100), max_chars=20)
        self.assertEqual(len(summary), 20)

    def test_summary_falls_back(self):
        self.assertEqual(
            rule_summary(make_repo(description=None), max_chars=40),
            "No description provided.",
        )


class LinkRewriteTests(unittest.TestCase):
    def test_disabled_returns_original(self):
        self.assertEqual(
            rewrite_github_url(
                html_url="https://github.com/acme/repo",
                owner="acme",
                repo="repo",
                enabled=False,
                template="",
            ),
            "https://github.com/acme/repo",
        )

    def test_enabled_uses_placeholders(self):
        result = rewrite_github_url(
            html_url="https://github.com/acme/repo",
            owner="acme",
            repo="repo",
            enabled=True,
            template="https://viewer.example/{owner}/{repo}",
        )
        self.assertEqual(result, "https://viewer.example/acme/repo")

    def test_rejects_unknown_placeholder(self):
        with self.assertRaises(ValueError):
            rewrite_github_url(
                html_url="https://github.com/acme/repo",
                owner="acme",
                repo="repo",
                enabled=True,
                template="https://viewer.example/{unknown}",
            )

    def test_rejects_non_https(self):
        with self.assertRaises(ValueError):
            rewrite_github_url(
                html_url="https://github.com/acme/repo",
                owner="acme",
                repo="repo",
                enabled=True,
                template="http://viewer.example/{owner}/{repo}",
            )


if __name__ == "__main__":
    unittest.main()

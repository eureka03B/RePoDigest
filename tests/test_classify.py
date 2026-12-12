import unittest
from datetime import datetime, timezone

from pipeline.classify import classify_repo
from pipeline.config import CategoryConfig
from pipeline.models import RepoMeta


def category(category_id, topics):
    return CategoryConfig(
        id=category_id,
        name=category_id.title(),
        min_stars=0,
        max_age_days=30,
        per_category_limit=10,
        query="q",
        keywords=(),
        ai_hint="",
        topics=topics,
    )


def repo(topics):
    return RepoMeta(
        repo_id=1,
        full_name="acme/demo",
        owner="acme",
        name="demo",
        html_url="https://github.com/acme/demo",
        description="demo",
        stars=100,
        forks=1,
        language="Python",
        topics=topics,
        pushed_at=datetime(2026, 12, 12, tzinfo=timezone.utc),
        archived=False,
        fork=False,
        license_spdx="MIT",
    )


class ClassifyTests(unittest.TestCase):
    def setUp(self):
        self.categories = [
            category("ai-agents", ("llm", "rag", "ai-agents")),
            category("devtools", ("cli", "developer-tools")),
        ]

    def test_uses_strongest_topic_overlap(self):
        selected = classify_repo(
            repo(("llm", "rag")),
            self.categories,
            fallback_category_id="devtools",
        )
        self.assertEqual(selected.id, "ai-agents")

    def test_falls_back_without_topic_match(self):
        selected = classify_repo(
            repo(("unrelated",)),
            self.categories,
            fallback_category_id="devtools",
        )
        self.assertEqual(selected.id, "devtools")

    def test_prefers_fallback_on_tie(self):
        selected = classify_repo(
            repo(("llm", "cli")),
            self.categories,
            fallback_category_id="devtools",
        )
        self.assertEqual(selected.id, "devtools")

    def test_empty_topics_use_fallback(self):
        selected = classify_repo(
            repo(()),
            self.categories,
            fallback_category_id="ai-agents",
        )
        self.assertEqual(selected.id, "ai-agents")


if __name__ == "__main__":
    unittest.main()

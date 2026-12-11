import unittest

from adapters.mcp import store

SNAPSHOT = {
    "schema_version": 1,
    "generated_at": "2026-12-10T00:00:00+08:00",
    "items": [
        {
            "full_name": "acme/agent-kit",
            "category": "ai-agents",
            "stars": 1200,
            "score": 0.91,
            "summary_original": "A small agent runtime with tool calling.",
            "summary_zh": "一个支持工具调用的轻量 Agent 运行时。",
            "description": "Agent runtime",
            "topics": ["agent", "llm"],
        },
        {
            "full_name": "acme/cli-tool",
            "category": "devtools",
            "stars": 800,
            "score": 0.77,
            "summary_original": "A fast command line helper.",
            "summary_zh": None,
            "description": "CLI helper",
            "topics": ["cli"],
        },
        {
            "full_name": "acme/data-box",
            "category": "data-infra",
            "stars": 200,
            "score": 0.55,
            "summary_original": "Streaming data utilities.",
            "summary_zh": None,
            "description": "Data tools",
            "topics": ["streaming"],
        },
    ],
}


class McpStoreTests(unittest.TestCase):
    def test_search_by_text(self) -> None:
        items = store.search_projects(SNAPSHOT, query="agent")
        self.assertEqual([item["full_name"] for item in items], ["acme/agent-kit"])

    def test_filter_by_category_and_stars(self) -> None:
        items = store.search_projects(SNAPSHOT, category="devtools", min_stars=700)
        self.assertEqual([item["full_name"] for item in items], ["acme/cli-tool"])

    def test_limit_and_score_order(self) -> None:
        items = store.search_projects(SNAPSHOT, limit=2)
        self.assertEqual(
            [item["full_name"] for item in items],
            ["acme/agent-kit", "acme/cli-tool"],
        )

    def test_get_project_is_case_insensitive(self) -> None:
        item = store.get_project(SNAPSHOT, "ACME/Agent-Kit")
        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item["category"], "ai-agents")

    def test_missing_project(self) -> None:
        self.assertIsNone(store.get_project(SNAPSHOT, "acme/does-not-exist"))

    def test_build_digest_keeps_timestamp(self) -> None:
        digest = store.build_digest(SNAPSHOT, limit=2)
        self.assertEqual(digest["generated_at"], SNAPSHOT["generated_at"])
        self.assertEqual(len(digest["items"]), 2)

    def test_missing_snapshot_is_empty(self) -> None:
        snapshot = store.load_snapshot("/nonexistent/repodigest-projects.json")
        self.assertEqual(snapshot["items"], [])


if __name__ == "__main__":
    unittest.main()

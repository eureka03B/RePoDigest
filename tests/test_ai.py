import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import httpx

from pipeline.ai import AIEnricher, AIError
from pipeline.config import CategoryConfig
from pipeline.models import Candidate, RepoMeta

NOW = datetime(2026, 12, 10, 0, 0, tzinfo=timezone.utc)

CATEGORIES = [
    CategoryConfig(
        id="ai-agents",
        name="AI Agents",
        min_stars=500,
        max_age_days=30,
        per_category_limit=10,
        query="q",
        keywords=("agent",),
        ai_hint="",
    ),
    CategoryConfig(
        id="devtools",
        name="Developer Tools",
        min_stars=300,
        max_age_days=30,
        per_category_limit=10,
        query="q",
        keywords=("cli",),
        ai_hint="",
    ),
]


def make_candidate():
    repo = RepoMeta(
        repo_id=1,
        full_name="acme/agent-kit",
        owner="acme",
        name="agent-kit",
        html_url="https://github.com/acme/agent-kit",
        description="A small agent runtime with tool calling.",
        stars=1200,
        forks=30,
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
        score=0.8,
        summary_original="Rule summary.",
        ai_status="fallback",
    )


def make_enricher(handler, *, translate=True, **kwargs):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return AIEnricher(
        base_url="https://api.example.invalid/v1",
        api_key="test-key",
        model="test-model",
        categories=CATEGORIES,
        translate=translate,
        timeout_seconds=5,
        max_summary_chars=80,
        description_chars=50,
        client=client,
        **kwargs,
    )


def ai_response(**overrides):
    payload = {
        "category": "ai-agents",
        "score": 0.93,
        "summary_original": "A compact agent runtime with tool calling.",
        "translated": True,
        "summary_zh": "一个支持工具调用的轻量 Agent 运行时。",
        "reason": "Fits the category.",
    }
    payload.update(overrides)
    return {"choices": [{"message": {"content": json.dumps(payload)}}]}


class AIEnricherTests(unittest.TestCase):
    def test_enriches_and_does_not_send_readme(self):
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            seen["body"] = body
            return httpx.Response(200, json=ai_response())

        enricher = make_enricher(handler)
        result = enricher.enrich(make_candidate())
        enricher.close()

        self.assertEqual(result.ai_status, "ok")
        self.assertEqual(result.repo.category, "ai-agents")
        self.assertEqual(result.score, 0.93)
        self.assertEqual(result.translated, True)
        self.assertEqual(
            result.summary_zh, "一个支持工具调用的轻量 Agent 运行时。"
        )
        user_content = seen["body"]["messages"][1]["content"]
        self.assertNotIn("README", user_content)
        self.assertIn("A small agent runtime", user_content)

    def test_translate_false(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json=ai_response(translated=False, summary_zh=None),
            )

        enricher = make_enricher(handler, translate=False)
        result = enricher.enrich(make_candidate())
        enricher.close()
        self.assertFalse(result.translated)
        self.assertIsNone(result.summary_zh)

    def test_http_error_falls_back(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(503)

        enricher = make_enricher(handler)
        with self.assertRaises(AIError):
            enricher.enrich(make_candidate())
        enricher.close()

    def test_invalid_json_falls_back(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "not-json"}}]},
            )

        enricher = make_enricher(handler)
        with self.assertRaises(AIError):
            enricher.enrich(make_candidate())
        enricher.close()

    def test_unknown_category_falls_back(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json=ai_response(category="unknown-category"),
            )

        enricher = make_enricher(handler)
        with self.assertRaises(AIError):
            enricher.enrich(make_candidate())
        enricher.close()

    def test_translation_flag_mismatch_falls_back(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json=ai_response(translated=False, summary_zh=None),
            )

        enricher = make_enricher(handler, translate=True)
        with self.assertRaises(AIError):
            enricher.enrich(make_candidate())
        enricher.close()


    def test_schema_invalid_output_falls_back(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json=ai_response(summary_zh=None),
            )

        enricher = make_enricher(handler, translate=True)
        with self.assertRaises(AIError):
            enricher.enrich(make_candidate())
        enricher.close()

    def test_from_config_missing_env_returns_none(self):
        config = {
            "ai": {
                "enabled": True,
                "provider": "openai-compatible",
                "base_url_env": "TEST_AI_BASE_URL",
                "api_key_env": "TEST_AI_API_KEY",
                "model_env": "TEST_AI_MODEL",
                "translate": True,
                "max_candidates": 2,
                "timeout_seconds": 5,
                "max_summary_chars": 80,
                "description_chars": 100,
                "fallback": "rule",
            }
        }
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(AIEnricher.from_config(config, CATEGORIES))

    def test_from_config_rejects_http_base_url(self):
        config = {
            "ai": {
                "enabled": True,
                "provider": "openai-compatible",
                "base_url_env": "TEST_AI_BASE_URL",
                "api_key_env": "TEST_AI_API_KEY",
                "model_env": "TEST_AI_MODEL",
                "translate": True,
                "max_candidates": 2,
                "timeout_seconds": 5,
                "max_summary_chars": 80,
                "description_chars": 100,
                "fallback": "rule",
            }
        }
        env = {
            "TEST_AI_BASE_URL": "http://api.example.invalid/v1",
            "TEST_AI_API_KEY": "key",
            "TEST_AI_MODEL": "model",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertIsNone(AIEnricher.from_config(config, CATEGORIES))


if __name__ == "__main__":
    unittest.main()

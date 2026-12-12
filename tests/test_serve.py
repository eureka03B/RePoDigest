import http.client
import json
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from pipeline.github import GitHubError
from pipeline.serve import DashboardServer

WEB_DIR = Path(__file__).resolve().parents[1] / "web"


class DashboardServerTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        self.data = self.root / "projects.json"
        self.data.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "generated_at": "2026-12-12T00:00:00+00:00",
                    "items": [{"id": "acme/demo", "score": 0.9, "stars": 10}],
                }
            ),
            encoding="utf-8",
        )
        self.server = DashboardServer(
            self.data,
            web_dir=WEB_DIR,
        )
        self.base = self.server.start().rstrip("/")

    def tearDown(self):
        self.server.stop()
        self.tempdir.cleanup()

    def test_serves_index_and_assets(self):
        with urllib.request.urlopen(self.base + "/", timeout=5) as response:
            body = response.read().decode("utf-8")
            self.assertEqual(response.status, 200)
            self.assertIn("RePoDigest", body)
            self.assertIn("Content-Security-Policy", response.headers)

        with urllib.request.urlopen(self.base + "/app.js", timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertIn("javascript", response.headers["Content-Type"])

    def test_serves_projects_json(self):
        with urllib.request.urlopen(self.base + "/api/projects", timeout=5) as response:
            payload = json.loads(response.read())
        self.assertEqual(payload["items"][0]["id"], "acme/demo")
        self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_health(self):
        with urllib.request.urlopen(self.base + "/api/health", timeout=5) as response:
            payload = json.loads(response.read())
        self.assertEqual(payload["status"], "ok")
        self.assertTrue(payload["projects_exists"])

    def test_rejects_public_bind(self):
        with self.assertRaises(ValueError):
            DashboardServer(self.data, host="0.0.0.0", web_dir=WEB_DIR)

    def test_rejects_path_traversal(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=5)
        try:
            connection.request("GET", "/../../etc/passwd")
            response = connection.getresponse()
            self.assertEqual(response.status, 404)
        finally:
            connection.close()


    def test_search_requires_query(self):
        with self.assertRaises(urllib.error.HTTPError) as raised:
            urllib.request.urlopen(self.base + "/api/search?q=a", timeout=5)
        self.assertEqual(raised.exception.code, 400)

    def test_search_uses_github_provider(self):
        calls = []

        def provider(query, limit):
            calls.append((query, limit))
            return {
                "query": query,
                "count": 1,
                "items": [{"id": "live/result", "full_name": "live/result"}],
            }

        self.server.set_search_provider(provider)
        with urllib.request.urlopen(
            self.base + "/api/search?q=python&limit=5",
            timeout=5,
        ) as response:
            payload = json.loads(response.read())
        self.assertEqual(payload["items"][0]["id"], "live/result")
        self.assertEqual(calls, [("python", 5)])

    def test_search_cache_avoids_duplicate_calls(self):
        calls = []

        def provider(query, limit):
            calls.append(query)
            return {"query": query, "count": 0, "items": []}

        self.server.set_search_provider(provider)
        for _ in range(2):
            with urllib.request.urlopen(
                self.base + "/api/search?q=cache-me",
                timeout=5,
            ) as response:
                response.read()
        self.assertEqual(calls, ["cache-me"])

    def test_search_provider_error_is_502(self):
        def provider(query, limit):
            raise GitHubError("simulated")

        self.server.set_search_provider(provider)
        with self.assertRaises(urllib.error.HTTPError) as raised:
            urllib.request.urlopen(
                self.base + "/api/search?q=error",
                timeout=5,
            )
        self.assertEqual(raised.exception.code, 502)

    def test_missing_projects_file_returns_empty_snapshot(self):
        missing = self.root / "missing.json"
        with DashboardServer(missing, web_dir=WEB_DIR) as server:
            with urllib.request.urlopen(server.url + "api/projects", timeout=5) as response:
                payload = json.loads(response.read())
        self.assertEqual(payload["items"], [])
        self.assertIsNone(payload["generated_at"])


if __name__ == "__main__":
    unittest.main()

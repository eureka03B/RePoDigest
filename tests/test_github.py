import unittest

import httpx

from pipeline.github import GitHubClient, GitHubError, parse_repo

ITEM = {
    "id": 42,
    "full_name": "acme/agent-kit",
    "name": "agent-kit",
    "owner": {"login": "acme"},
    "html_url": "https://github.com/acme/agent-kit",
    "description": "A small agent runtime.",
    "stargazers_count": 1200,
    "forks_count": 30,
    "language": "Python",
    "topics": ["agent", "llm"],
    "pushed_at": "2026-12-09T12:00:00Z",
    "archived": False,
    "fork": False,
    "license": {"spdx_id": "MIT"},
}


def make_client(handler, **kwargs):
    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(transport=transport)
    return GitHubClient(
        token="test-token",
        user_agent="RePoDigest-test",
        timeout_seconds=5,
        max_retries=1,
        min_interval_seconds=0,
        max_wait_seconds=1,
        client=http_client,
        sleep=kwargs.pop("sleep", lambda _: None),
        **kwargs,
    )


class GitHubClientTests(unittest.TestCase):
    def test_parses_repository_and_sends_headers(self):
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["request"] = request
            return httpx.Response(200, json={"items": [ITEM]})

        client = make_client(handler)
        repos = client.search_all(
            "topic:ai-agents stars:>=500",
            sort="stars",
            order="desc",
            per_page=30,
            max_pages=1,
        )
        client.close()

        self.assertEqual(len(repos), 1)
        self.assertEqual(repos[0].full_name, "acme/agent-kit")
        self.assertEqual(repos[0].stars, 1200)
        self.assertEqual(repos[0].topics, ("agent", "llm"))
        self.assertEqual(repos[0].license_spdx, "MIT")
        self.assertIsNotNone(repos[0].pushed_at)
        self.assertEqual(
            seen["request"].headers["Authorization"], "Bearer test-token"
        )
        self.assertEqual(
            seen["request"].headers["User-Agent"], "RePoDigest-test"
        )
        self.assertEqual(
            seen["request"].url.params["q"],
            "topic:ai-agents stars:>=500",
        )

    def test_retries_429_with_retry_after(self):
        calls = {"count": 0}
        sleeps: list[float] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls["count"] += 1
            if calls["count"] == 1:
                return httpx.Response(429, headers={"Retry-After": "0"})
            return httpx.Response(200, json={"items": [ITEM]})

        client = make_client(handler, sleep=sleeps.append)
        repos = client.search_all(
            "q",
            sort="stars",
            order="desc",
            per_page=30,
            max_pages=1,
        )
        client.close()
        self.assertEqual(len(repos), 1)
        self.assertEqual(calls["count"], 2)
        self.assertEqual(sleeps, [0.0])

    def test_retries_500(self):
        calls = {"count": 0}
        sleeps: list[float] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls["count"] += 1
            if calls["count"] == 1:
                return httpx.Response(500)
            return httpx.Response(200, json={"items": [ITEM]})

        client = make_client(handler, sleep=sleeps.append)
        repos = client.search_all(
            "q",
            sort="stars",
            order="desc",
            per_page=30,
            max_pages=1,
        )
        client.close()
        self.assertEqual(len(repos), 1)
        self.assertEqual(calls["count"], 2)
        self.assertEqual(sleeps, [1])

    def test_422_is_not_retried(self):
        calls = {"count": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            calls["count"] += 1
            return httpx.Response(422, json={"message": "Validation Failed"})

        client = make_client(handler)
        with self.assertRaises(GitHubError):
            client.search_page(
                "bad query",
                sort="stars",
                order="desc",
                per_page=30,
            )
        client.close()
        self.assertEqual(calls["count"], 1)

    def test_malformed_item_is_skipped(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"items": [{"id": 0, "full_name": ""}, ITEM]},
            )

        client = make_client(handler)
        repos = client.search_all(
            "q",
            sort="stars",
            order="desc",
            per_page=30,
            max_pages=1,
        )
        client.close()
        self.assertEqual([repo.full_name for repo in repos], ["acme/agent-kit"])

    def test_no_token_means_no_authorization_header(self):
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["authorization"] = request.headers.get("Authorization")
            return httpx.Response(200, json={"items": [ITEM]})

        transport = httpx.MockTransport(handler)
        http_client = httpx.Client(transport=transport)
        client = GitHubClient(
            token=None,
            user_agent="RePoDigest-test",
            client=http_client,
            min_interval_seconds=0,
            sleep=lambda _: None,
        )
        client.search_all(
            "q",
            sort="stars",
            order="desc",
            per_page=30,
            max_pages=1,
        )
        client.close()
        self.assertIsNone(seen["authorization"])

    def test_parse_repo_handles_missing_license(self):
        item = dict(ITEM)
        item["license"] = None
        repo = parse_repo(item)
        self.assertIsNone(repo.license_spdx)


if __name__ == "__main__":
    unittest.main()

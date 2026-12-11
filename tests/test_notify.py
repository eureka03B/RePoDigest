import json
import unittest
from datetime import datetime, timezone

import httpx

from pipeline.notify import (
    NotifyError,
    WebhookNotifier,
    build_payload,
    signature,
)

NOW = datetime(2026, 12, 10, 0, 0, tzinfo=timezone.utc)
ITEMS = [{"id": "acme/agent-kit", "score": 0.8}]


def make_notifier(handler, **kwargs):
    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(transport=transport)
    return WebhookNotifier(
        "https://hooks.example.invalid/repodigest",
        client=http_client,
        **kwargs,
    )


class NotifyTests(unittest.TestCase):
    def test_payload_contract(self):
        payload = build_payload(ITEMS, generated_at=NOW)
        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(payload["source"], "RePoDigest")
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["items"], ITEMS)

    def test_hmac_signature(self):
        body = b'{"ok":true}'
        self.assertEqual(
            signature("secret", body),
            "sha256=f6b4a2841c93f8bf2fb8f2c13d8fb0b6"
            "c8e8019f09ee405d248daa8385fad638",
        )

    def test_sends_signed_payload(self):
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["signature"] = request.headers.get("X-RePoDigest-Signature")
            seen["body"] = request.content
            return httpx.Response(200)

        notifier = make_notifier(handler, secret="secret")
        pushed = notifier.send(ITEMS, generated_at=NOW)
        notifier.close()
        self.assertEqual(pushed, 1)
        self.assertTrue(seen["signature"].startswith("sha256="))
        self.assertEqual(json.loads(seen["body"])["count"], 1)

    def test_retries_500_then_succeeds(self):
        calls = {"count": 0}
        sleeps: list[float] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls["count"] += 1
            if calls["count"] == 1:
                return httpx.Response(500)
            return httpx.Response(204)

        notifier = make_notifier(
            handler,
            sleep=sleeps.append,
            max_retries=1,
        )
        pushed = notifier.send(ITEMS, generated_at=NOW)
        notifier.close()
        self.assertEqual(pushed, 1)
        self.assertEqual(calls["count"], 2)
        self.assertEqual(sleeps, [1])

    def test_4xx_does_not_leak_url(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(400, json={"error": "bad"})

        notifier = make_notifier(handler)
        with self.assertRaises(NotifyError) as raised:
            notifier.send(ITEMS, generated_at=NOW)
        notifier.close()
        self.assertNotIn("hooks.example.invalid", str(raised.exception))

    def test_rejects_non_https_url(self):
        with self.assertRaises(NotifyError):
            WebhookNotifier("http://hooks.example.invalid/repodigest")


if __name__ == "__main__":
    unittest.main()

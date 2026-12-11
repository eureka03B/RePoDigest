"""Generic webhook delivery with optional HMAC signing.

The webhook URL is treated as a secret: it is never logged or embedded in an
exception message. Delivery retries are bounded and only apply to transient
HTTP failures.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from datetime import datetime
from typing import Any, Callable

import httpx


class NotifyError(RuntimeError):
    """Webhook delivery failed; messages must not contain the URL."""


def build_payload(
    items: list[dict[str, Any]],
    *,
    generated_at: datetime,
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "source": "RePoDigest",
        "generated_at": generated_at.isoformat(),
        "count": len(items),
        "items": items,
    }


def signature(secret: str, body: bytes) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


class WebhookNotifier:
    def __init__(
        self,
        url: str,
        *,
        secret: str | None = None,
        timeout_seconds: float = 15.0,
        max_retries: int = 3,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not url.startswith("https://"):
            raise NotifyError("webhook URL must start with https://")
        self._url = url
        self._secret = secret or None
        self._max_retries = max(0, int(max_retries))
        self._sleep = sleep
        self._owns_client = client is None
        self._client = client or httpx.Client(
            timeout=float(timeout_seconds),
            follow_redirects=False,
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def send(
        self,
        items: list[dict[str, Any]],
        *,
        generated_at: datetime,
    ) -> int:
        payload = build_payload(items, generated_at=generated_at)
        body = json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "RePoDigest/0.3",
        }
        if self._secret:
            headers["X-RePoDigest-Signature"] = signature(self._secret, body)

        for attempt in range(self._max_retries + 1):
            try:
                response = self._client.post(
                    self._url,
                    content=body,
                    headers=headers,
                )
            except httpx.HTTPError as exc:
                if attempt < self._max_retries:
                    self._sleep(min(2**attempt, 10))
                    continue
                raise NotifyError(
                    f"webhook request failed after retries: {type(exc).__name__}"
                ) from exc

            if 200 <= response.status_code < 300:
                return len(items)

            if response.status_code == 429 or 500 <= response.status_code < 600:
                if attempt < self._max_retries:
                    wait = 2**attempt
                    retry_after = response.headers.get("Retry-After")
                    if retry_after:
                        try:
                            wait = max(0.0, float(retry_after))
                        except ValueError:
                            pass
                    self._sleep(min(wait, 30))
                    continue

            raise NotifyError(
                f"webhook returned HTTP {response.status_code}"
            )

        raise NotifyError("webhook delivery failed after retries")

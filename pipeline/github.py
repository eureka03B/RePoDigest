"""Low-frequency GitHub Search API client with bounded retries.

Only public repository metadata is requested. The client never fetches README
bodies, source code, releases, or authenticated private data.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any, Callable

import httpx

from .models import RepoMeta

LOG = logging.getLogger(__name__)
API_BASE = "https://api.github.com"


class GitHubError(RuntimeError):
    """Non-retryable GitHub API failure."""


class GitHubRateLimitError(GitHubError):
    """Rate limit would require waiting longer than the configured cap."""


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def parse_repo(item: dict[str, Any]) -> RepoMeta:
    owner_data = item.get("owner")
    owner = owner_data.get("login", "") if isinstance(owner_data, dict) else ""
    license_data = item.get("license")
    license_spdx = (
        license_data.get("spdx_id")
        if isinstance(license_data, dict)
        else None
    )
    topics = item.get("topics")
    topic_tuple = (
        tuple(str(topic) for topic in topics if isinstance(topic, str) and topic)
        if isinstance(topics, list)
        else ()
    )
    return RepoMeta(
        repo_id=int(item.get("id", 0) or 0),
        full_name=str(item.get("full_name", "")),
        owner=owner,
        name=str(item.get("name", "")),
        html_url=str(item.get("html_url", "")),
        description=(
            str(item["description"]) if item.get("description") is not None else None
        ),
        stars=int(item.get("stargazers_count", 0) or 0),
        forks=int(item.get("forks_count", 0) or 0),
        language=(
            str(item["language"]) if item.get("language") is not None else None
        ),
        homepage=(
            str(item["homepage"]) if item.get("homepage") else None
        ),
        topics=topic_tuple,
        pushed_at=parse_datetime(item.get("pushed_at")),
        archived=bool(item.get("archived", False)),
        fork=bool(item.get("fork", False)),
        license_spdx=str(license_spdx) if license_spdx else None,
    )


class GitHubClient:
    """Small, synchronous client for the few Search API calls per run."""

    def __init__(
        self,
        *,
        token: str | None,
        user_agent: str,
        timeout_seconds: float = 20.0,
        max_retries: int = 3,
        min_interval_seconds: float = 2.5,
        max_wait_seconds: float = 120.0,
        base_url: str = API_BASE,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": user_agent,
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"

        self._base_url = base_url.rstrip("/")
        self._max_retries = max(0, int(max_retries))
        self._min_interval = max(0.0, float(min_interval_seconds))
        self._max_wait = max(0.0, float(max_wait_seconds))
        self._sleep = sleep
        self._monotonic = monotonic
        self._last_request: float | None = None
        self._owns_client = client is None

        if client is None:
            self._client = httpx.Client(
                headers=headers,
                timeout=float(timeout_seconds),
                follow_redirects=False,
            )
        else:
            self._client = client
            self._client.headers.update(headers)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def search_all(
        self,
        query: str,
        *,
        sort: str,
        order: str,
        per_page: int,
        max_pages: int,
    ) -> list[RepoMeta]:
        """Fetch up to ``max_pages`` of Search results, with a short page loop."""

        results: list[RepoMeta] = []
        for page in range(1, max(1, max_pages) + 1):
            batch = self.search_page(
                query,
                sort=sort,
                order=order,
                per_page=per_page,
                page=page,
            )
            results.extend(batch)
            if len(batch) < per_page:
                break
        return results

    def search_page(
        self,
        query: str,
        *,
        sort: str,
        order: str,
        per_page: int,
        page: int = 1,
    ) -> list[RepoMeta]:
        data = self._request(
            "/search/repositories",
            params={
                "q": query,
                "sort": sort,
                "order": order,
                "per_page": max(1, min(int(per_page), 100)),
                "page": max(1, int(page)),
            },
        )
        items = data.get("items")
        if not isinstance(items, list):
            raise GitHubError("GitHub response is missing the items array")

        repositories: list[RepoMeta] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            repo = parse_repo(item)
            if repo.repo_id <= 0 or not repo.full_name:
                LOG.warning("skipping malformed GitHub item without id/full_name")
                continue
            repositories.append(repo)
        return repositories

    def _throttle(self) -> None:
        if self._last_request is None:
            return
        elapsed = self._monotonic() - self._last_request
        remaining = self._min_interval - elapsed
        if remaining > 0:
            self._sleep(remaining)

    def _wait_seconds(self, response: httpx.Response) -> float:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                return max(0.0, float(retry_after))
            except ValueError:
                pass
        reset = response.headers.get("X-RateLimit-Reset")
        if reset:
            try:
                return max(0.0, float(reset) - time.time() + 1.0)
            except ValueError:
                pass
        return 10.0

    def _request(
        self,
        path: str,
        *,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        last_status: int | None = None
        for attempt in range(self._max_retries + 1):
            self._throttle()
            try:
                response = self._client.get(
                    f"{self._base_url}{path}",
                    params=params,
                )
            except httpx.HTTPError as exc:
                last_status = None
                if attempt < self._max_retries:
                    self._sleep(min(2**attempt, 10))
                    continue
                raise GitHubError(
                    f"GitHub request failed after retries: {type(exc).__name__}"
                ) from exc

            self._last_request = self._monotonic()
            last_status = response.status_code

            if response.status_code == 200:
                try:
                    data = response.json()
                except ValueError as exc:
                    raise GitHubError("GitHub returned invalid JSON") from exc
                if not isinstance(data, dict):
                    raise GitHubError("GitHub returned an unexpected JSON shape")
                return data

            if response.status_code == 422:
                raise GitHubError(
                    "GitHub rejected a search query (422); check categories.yaml"
                )

            if response.status_code in (403, 429):
                remaining = response.headers.get("X-RateLimit-Remaining")
                retry_after = response.headers.get("Retry-After")
                if response.status_code == 429 or remaining == "0" or retry_after:
                    wait = self._wait_seconds(response)
                    if attempt >= self._max_retries or wait > self._max_wait:
                        raise GitHubRateLimitError(
                            f"GitHub rate limit; need to wait {wait:.0f}s "
                            f"(cap {self._max_wait:.0f}s)"
                        )
                    self._sleep(wait)
                    continue
                raise GitHubError(
                    f"GitHub API 403: {response.text[:200]}"
                )

            if 500 <= response.status_code < 600:
                if attempt < self._max_retries:
                    self._sleep(min(2**attempt, 10))
                    continue
                raise GitHubError(
                    f"GitHub API {response.status_code} after retries"
                )

            raise GitHubError(
                f"GitHub API {response.status_code}: {response.text[:200]}"
            )

        raise GitHubError(f"GitHub request failed (last status {last_status})")

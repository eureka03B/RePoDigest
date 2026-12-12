"""Local-only, read-only dashboard server.

The server binds to loopback by default and serves a whitelist of static files
plus ``/api/projects``. It never fetches remote content, never serves arbitrary
paths, and never proxies GitHub.
"""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

from .github import GitHubClient, GitHubError, GitHubRateLimitError
from .models import RepoMeta

LOG = logging.getLogger(__name__)

WEB_DIR = Path(__file__).resolve().parents[1] / "web"
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}

_STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
}


class _DashboardHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        address: tuple[str, int],
        *,
        data_path: Path,
        web_dir: Path,
    ) -> None:
        self.data_path = data_path
        self.web_dir = web_dir
        self.owner: Any = None
        super().__init__(address, _DashboardHandler)


class _DashboardHandler(BaseHTTPRequestHandler):
    server_version = "RePoDigest/0.4"
    sys_version = ""

    def do_GET(self) -> None:  # noqa: N802 - standard library API
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/search":
            self._serve_search(parsed.query)
            return
        if path == "/api/projects":
            self._serve_projects()
            return
        if path == "/api/health":
            self._serve_health()
            return
        if path == "/favicon.ico":
            self._send_bytes(204, b"", "image/x-icon")
            return

        spec = _STATIC_FILES.get(path)
        if spec is None:
            self._send_json(404, {"error": "not found"})
            return

        filename, content_type = spec
        file_path = self.server.web_dir / filename
        if not file_path.is_file():
            self._send_json(500, {"error": "dashboard asset missing"})
            return
        self._send_bytes(200, file_path.read_bytes(), content_type)

    def do_HEAD(self) -> None:  # noqa: N802 - standard library API
        self.do_GET()

    def _serve_search(self, raw_query: str) -> None:
        params = parse_qs(raw_query)
        query = (params.get("q") or [""])[0].strip()
        if len(query) < 2:
            self._send_json(
                400,
                {"error": "search query must be at least 2 characters"},
            )
            return
        if len(query) > 200:
            self._send_json(
                400,
                {"error": "search query must be at most 200 characters"},
            )
            return
        try:
            limit = int((params.get("limit") or ["12"])[0])
        except ValueError:
            limit = 12
        limit = max(1, min(limit, 20))

        try:
            payload = self.server.owner.search(query, limit)
        except GitHubRateLimitError:
            self._send_json(
                429,
                {"error": "GitHub rate limit reached; retry later"},
            )
            return
        except GitHubError:
            self._send_json(502, {"error": "GitHub search failed"})
            return
        except Exception:  # defensive boundary; never expose token/path
            self._send_json(500, {"error": "search failed"})
            return
        self._send_json(200, payload)

    def _serve_projects(self) -> None:
        data_path: Path = self.server.data_path
        if not data_path.is_file():
            self._send_json(
                200,
                {"schema_version": 1, "generated_at": None, "items": []},
            )
            return
        try:
            document = json.loads(data_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self._send_json(500, {"error": "projects.json is unreadable"})
            return
        if not isinstance(document, dict) or not isinstance(
            document.get("items"), list
        ):
            self._send_json(500, {"error": "projects.json has an unexpected shape"})
            return
        self._send_json(200, document)

    def _serve_health(self) -> None:
        data_path: Path = self.server.data_path
        self._send_json(
            200,
            {
                "status": "ok",
                "service": "RePoDigest",
                "projects_exists": data_path.is_file(),
            },
        )

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8")

    def _send_bytes(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "connect-src 'self'; img-src 'self' data:; base-uri 'none'; "
            "form-action 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        LOG.debug("dashboard %s - %s", self.address_string(), format % args)


def _search_item(repo: RepoMeta, discovered_at: str) -> dict[str, Any]:
    description = repo.description
    summary = " ".join((description or "").split())[:500]
    if not summary:
        summary = "No description provided."
    return {
        "id": repo.full_name,
        "full_name": repo.full_name,
        "html_url": repo.html_url,
        "description": description,
        "summary_original": summary,
        "summary_zh": None,
        "translated": False,
        "category": "github-search",
        "score": None,
        "stars": repo.stars,
        "forks": repo.forks,
        "language": repo.language,
        "topics": list(dict.fromkeys(repo.topics))[:20],
        "homepage": repo.homepage,
        "pushed_at": (
            repo.pushed_at.isoformat() if repo.pushed_at is not None else None
        ),
        "discovered_at": discovered_at,
        "source": "github_search",
        "license_spdx": repo.license_spdx,
        "ai_status": "disabled",
    }


class DashboardServer:
    """Own a loopback HTTP server; callers can read the URL before waiting."""

    def __init__(
        self,
        data_path: str | Path,
        *,
        host: str = "127.0.0.1",
        port: int = 0,
        web_dir: str | Path | None = None,
    ) -> None:
        if host not in LOOPBACK_HOSTS:
            raise ValueError(
                "dashboard host must be a loopback address "
                f"({', '.join(sorted(LOOPBACK_HOSTS))})"
            )
        if not 0 <= int(port) <= 65535:
            raise ValueError("port must be between 0 and 65535")
        self.host = host
        self.port = int(port)
        self.data_path = Path(data_path)
        self.web_dir = Path(web_dir) if web_dir else WEB_DIR
        self._httpd: _DashboardHTTPServer | None = None
        self._thread: Thread | None = None
        self._search_cache: dict[tuple[str, int], tuple[float, dict[str, Any]]] = {}
        self._search_lock = Lock()
        self._search_provider: Callable[[str, int], dict[str, Any]] | None = None

    def set_search_provider(
        self,
        provider: Callable[[str, int], dict[str, Any]] | None,
    ) -> None:
        """Test hook; production uses the GitHub Search API."""

        self._search_provider = provider

    def search(self, query: str, limit: int) -> dict[str, Any]:
        key = (query.casefold(), int(limit))
        now = time.monotonic()
        with self._search_lock:
            cached = self._search_cache.get(key)
            if cached is not None and now - cached[0] < 60:
                return cached[1]

        payload = (
            self._search_provider(query, limit)
            if self._search_provider is not None
            else self._fetch_github_search(query, limit)
        )
        with self._search_lock:
            self._search_cache[key] = (now, payload)
        return payload

    @staticmethod
    def _fetch_github_search(query: str, limit: int) -> dict[str, Any]:
        client = GitHubClient(
            token=os.environ.get("GITHUB_TOKEN"),
            user_agent="RePoDigest/0.4",
            timeout_seconds=15,
            max_retries=1,
            min_interval_seconds=0,
            max_wait_seconds=10,
        )
        try:
            repos = client.search_page(
                query,
                sort="stars",
                order="desc",
                per_page=limit,
            )
        finally:
            client.close()

        discovered_at = datetime.now(timezone.utc).isoformat()
        return {
            "query": query,
            "count": len(repos),
            "items": [
                _search_item(repo, discovered_at)
                for repo in repos
            ],
        }

    @property
    def url(self) -> str:
        display_host = f"[{self.host}]" if ":" in self.host else self.host
        return f"http://{display_host}:{self.port}/"

    def start(self) -> str:
        if self._httpd is not None:
            return self.url
        self._httpd = _DashboardHTTPServer(
            (self.host, self.port),
            data_path=self.data_path,
            web_dir=self.web_dir,
        )
        self._httpd.owner = self
        self.port = int(self._httpd.server_address[1])
        self._thread = Thread(
            target=self._httpd.serve_forever,
            name="repodigest-dashboard",
            daemon=True,
        )
        self._thread.start()
        LOG.info("local dashboard listening on %s", self.url)
        return self.url

    def wait(self) -> None:
        if self._thread is not None:
            self._thread.join()

    def stop(self) -> None:
        if self._httpd is None:
            return
        self._httpd.shutdown()
        self._httpd.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2)
        self._httpd = None
        self._thread = None

    def __enter__(self) -> "DashboardServer":
        self.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.stop()

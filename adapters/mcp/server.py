"""RePoDigest MCP server (V1, read-only, local stdio).

Run after the pipeline has produced ``data/projects.json``:

    pip install -e ".[mcp]"
    repodigest mcp --config config.yaml
    # or: python -m adapters.mcp

The server never fetches the network, never reads secrets, and exposes no write
tools. It only filters the local snapshot.
"""

from __future__ import annotations

from typing import Any

try:
    from mcp.server.fastmcp import FastMCP
except ImportError as exc:  # pragma: no cover - depends on optional extra
    raise SystemExit(
        "RePoDigest MCP adapter requires the optional 'mcp' extra. "
        'Install it with: pip install -e ".[mcp]"'
    ) from exc

from .store import build_digest as _build_digest
from .store import get_project as _get_project
from .store import load_snapshot, search_projects as _search_projects

mcp = FastMCP("RePoDigest")


@mcp.tool()
def search_projects(
    query: str = "",
    category: str = "",
    min_stars: int = 0,
    limit: int = 20,
) -> dict[str, Any]:
    """Search the local RePoDigest snapshot.

    Args:
        query: Case-insensitive text matched against name, description,
            summaries and topics. Empty means no text filter.
        category: Exact category id, for example ``ai-agents``.
        min_stars: Minimum GitHub star count.
        limit: Maximum number of items (1-50).
    """

    snapshot = load_snapshot()
    items = _search_projects(snapshot, query, category, min_stars, limit)
    return {
        "generated_at": snapshot.get("generated_at"),
        "count": len(items),
        "items": items,
    }


@mcp.tool()
def get_project(full_name: str) -> dict[str, Any]:
    """Get one project by its ``owner/repo`` full name from the local snapshot."""

    snapshot = load_snapshot()
    item = _get_project(snapshot, full_name)
    if item is None:
        return {"found": False, "full_name": full_name}
    return {"found": True, "item": item}


@mcp.tool()
def get_digest(limit: int = 10) -> dict[str, Any]:
    """Return the top-scored projects from the latest local digest."""

    return _build_digest(load_snapshot(), limit)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()

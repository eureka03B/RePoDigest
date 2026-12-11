"""Read-only data access for the MCP adapter.

This module deliberately has no dependency on the MCP SDK or on network code.
It can be unit-tested in environments where the optional ``mcp`` extra is not
installed.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "projects.json"


def data_path() -> Path:
    """Resolve the snapshot path, allowing a local override for tests/agents."""

    return Path(os.environ.get("REPODIGEST_PROJECTS_JSON", DEFAULT_PATH))


def load_snapshot(path: str | Path | None = None) -> dict[str, Any]:
    """Load ``projects.json``; a missing file is an empty, valid snapshot."""

    snapshot_path = Path(path) if path is not None else data_path()
    if not snapshot_path.is_file():
        return {"schema_version": 1, "generated_at": None, "items": []}

    data = json.loads(snapshot_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise ValueError(f"invalid projects snapshot: {snapshot_path}")
    return data


def _matches(item: dict[str, Any], query: str, category: str, min_stars: int) -> bool:
    if category and item.get("category") != category:
        return False
    try:
        stars = int(item.get("stars", 0))
    except (TypeError, ValueError):
        stars = 0
    if stars < min_stars:
        return False
    if not query:
        return True

    haystack = " ".join(
        str(item.get(key, "") or "")
        for key in ("full_name", "description", "summary_original", "summary_zh")
    )
    topics = item.get("topics", [])
    if isinstance(topics, list):
        haystack += " " + " ".join(str(topic) for topic in topics)
    return query.casefold() in haystack.casefold()


def search_projects(
    snapshot: dict[str, Any],
    query: str = "",
    category: str = "",
    min_stars: int = 0,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Filter and rank snapshot items. Pure function, no I/O."""

    query = query.strip()
    category = category.strip()
    limit = max(1, min(int(limit), 50))
    selected = [
        item
        for item in snapshot.get("items", [])
        if isinstance(item, dict) and _matches(item, query, category, int(min_stars))
    ]
    selected.sort(
        key=lambda item: (
            -float(item.get("score", 0) or 0),
            -int(item.get("stars", 0) or 0),
            str(item.get("full_name", "")).casefold(),
        )
    )
    return selected[:limit]


def get_project(
    snapshot: dict[str, Any], full_name: str
) -> dict[str, Any] | None:
    """Case-insensitive lookup by ``owner/repo``."""

    needle = full_name.strip().casefold()
    for item in snapshot.get("items", []):
        if isinstance(item, dict) and str(item.get("full_name", "")).casefold() == needle:
            return item
    return None


def build_digest(
    snapshot: dict[str, Any], limit: int = 10
) -> dict[str, Any]:
    """Return the top items by score, preserving the snapshot timestamp."""

    limit = max(1, min(int(limit), 50))
    items = search_projects(snapshot, limit=limit)
    return {
        "schema_version": snapshot.get("schema_version", 1),
        "generated_at": snapshot.get("generated_at"),
        "items": items,
    }

"""SQLite dedupe/state plus atomic JSON output.

The database is a local cache, not a source of truth for other services. It
stores only public metadata and short summaries; README bodies and source code
are never persisted.
"""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from .config import validate_document
from .models import Candidate


class StoreError(RuntimeError):
    """Raised when local state or output JSON cannot be read/written safely."""


_SCHEMA = """
CREATE TABLE IF NOT EXISTS repos (
    repo_id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    stars INTEGER NOT NULL DEFAULT 0,
    score REAL NOT NULL DEFAULT 0,
    pushed_at TEXT,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    notified_at TEXT,
    payload_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_repos_notified ON repos(notified_at);
CREATE INDEX IF NOT EXISTS idx_repos_last_seen ON repos(last_seen_at);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    discovered INTEGER NOT NULL DEFAULT 0,
    filtered INTEGER NOT NULL DEFAULT 0,
    selected INTEGER NOT NULL DEFAULT 0,
    pushed INTEGER NOT NULL DEFAULT 0,
    error TEXT
);
"""


class Store:
    def __init__(
        self,
        db_path: str | Path,
        *,
        projects_json: str | Path | None = None,
        public_json: str | Path | None = None,
    ) -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).expanduser().resolve().parent.mkdir(
                parents=True, exist_ok=True
            )
        self._conn = sqlite3.connect(self._db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()
        self._projects_json = Path(projects_json) if projects_json else None
        self._public_json = Path(public_json) if public_json else None

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def start_run(self, started_at: datetime) -> int:
        cursor = self._conn.execute(
            "INSERT INTO runs (started_at, status) VALUES (?, ?)",
            (started_at.isoformat(), "running"),
        )
        self._conn.commit()
        return int(cursor.lastrowid)

    def finish_run(
        self,
        run_id: int,
        *,
        finished_at: datetime,
        status: str,
        discovered: int = 0,
        filtered: int = 0,
        selected: int = 0,
        pushed: int = 0,
        error: str | None = None,
    ) -> None:
        self._conn.execute(
            """
            UPDATE runs
               SET finished_at = ?, status = ?, discovered = ?, filtered = ?,
                   selected = ?, pushed = ?, error = ?
             WHERE id = ?
            """,
            (
                finished_at.isoformat(),
                status,
                discovered,
                filtered,
                selected,
                pushed,
                error,
                run_id,
            ),
        )
        self._conn.commit()

    def upsert(self, candidates: Iterable[Candidate], *, seen_at: datetime) -> None:
        rows = []
        for candidate in candidates:
            repo = candidate.repo
            payload = candidate.to_json(discovered_at=seen_at)
            rows.append(
                (
                    repo.repo_id,
                    repo.full_name,
                    repo.category,
                    repo.stars,
                    candidate.score,
                    repo.pushed_at.isoformat() if repo.pushed_at else None,
                    seen_at.isoformat(),
                    seen_at.isoformat(),
                    json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                )
            )
        if not rows:
            return
        self._conn.executemany(
            """
            INSERT INTO repos (
                repo_id, full_name, category, stars, score, pushed_at,
                first_seen_at, last_seen_at, notified_at, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)
            ON CONFLICT(repo_id) DO UPDATE SET
                full_name = excluded.full_name,
                category = excluded.category,
                stars = excluded.stars,
                score = excluded.score,
                pushed_at = excluded.pushed_at,
                last_seen_at = excluded.last_seen_at,
                payload_json = excluded.payload_json
            """,
            rows,
        )
        self._conn.commit()

    def notified_ids(self, candidates: Iterable[Candidate]) -> set[int]:
        ids = [candidate.repo.repo_id for candidate in candidates]
        if not ids:
            return set()
        placeholders = ",".join("?" for _ in ids)
        rows = self._conn.execute(
            f"""
            SELECT repo_id FROM repos
             WHERE repo_id IN ({placeholders}) AND notified_at IS NOT NULL
            """,
            ids,
        ).fetchall()
        return {int(row["repo_id"]) for row in rows}

    def filter_unnotified(self, candidates: Iterable[Candidate]) -> list[Candidate]:
        candidates = list(candidates)
        notified = self.notified_ids(candidates)
        return [
            candidate
            for candidate in candidates
            if candidate.repo.repo_id not in notified
        ]

    def mark_notified(
        self,
        candidates: Iterable[Candidate],
        *,
        notified_at: datetime,
    ) -> None:
        rows = [
            (notified_at.isoformat(), candidate.repo.repo_id)
            for candidate in candidates
        ]
        if not rows:
            return
        self._conn.executemany(
            "UPDATE repos SET notified_at = ? WHERE repo_id = ?",
            rows,
        )
        self._conn.commit()

    def write_projects(
        self,
        items: list[dict[str, Any]],
        *,
        generated_at: datetime,
        limit: int = 50,
    ) -> int:
        """Merge new items with the existing snapshot, then write atomically.

        The snapshot is what the local MCP adapter and the future static site
        read. It is deliberately capped to keep the JSON small.
        """

        if self._projects_json is None:
            return 0

        existing = self._read_projects()
        merged: dict[str, dict[str, Any]] = {}
        for item in existing:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                merged[item["id"]] = item
        for item in items:
            merged[item["id"]] = item

        ordered = sorted(
            merged.values(),
            key=lambda item: (
                -float(item.get("score", 0) or 0),
                -int(item.get("stars", 0) or 0),
                str(item.get("id", "")),
            ),
        )[: max(1, int(limit))]

        document = {
            "schema_version": 1,
            "generated_at": generated_at.isoformat(),
            "items": ordered,
        }
        errors = validate_document(document, "projects.schema.json")
        if errors:
            raise StoreError(
                "generated projects.json is invalid: " + "; ".join(errors[:5])
            )

        self._atomic_write_json(self._projects_json, document)
        if self._public_json is not None and self._public_json != self._projects_json:
            self._atomic_write_json(self._public_json, document)
        return len(ordered)

    def _read_projects(self) -> list[Any]:
        if self._projects_json is None or not self._projects_json.is_file():
            return []
        try:
            data = json.loads(self._projects_json.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise StoreError(
                f"cannot read existing projects JSON: {type(exc).__name__}"
            ) from exc
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise StoreError("existing projects JSON has an unexpected shape")
        legacy_keys = {"summary_zh", "translated"}
        return [
            {key: value for key, value in item.items() if key not in legacy_keys}
            if isinstance(item, dict)
            else item
            for item in data["items"]
        ]

    @staticmethod
    def _atomic_write_json(path: Path, document: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(document, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_name, path)
        except Exception:
            try:
                os.unlink(temporary_name)
            except OSError:
                pass
            raise

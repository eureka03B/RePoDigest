"""Core domain objects for the RePoDigest pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class RepoMeta:
    """Normalized subset of a GitHub repository.

    Only public metadata is stored; README bodies and source code are never
    fetched by the pipeline.
    """

    repo_id: int
    full_name: str
    owner: str
    name: str
    html_url: str
    description: str | None
    stars: int
    forks: int
    language: str | None
    topics: tuple[str, ...]
    pushed_at: datetime | None
    archived: bool
    fork: bool
    license_spdx: str | None
    category: str = ""
    category_name: str = ""
    homepage: str | None = None


@dataclass(frozen=True)
class Candidate:
    """A filtered repository plus the rule-based digest fields."""

    repo: RepoMeta
    score: float
    summary_original: str
    summary_zh: str | None = None
    translated: bool = False
    ai_status: str = "fallback"

    def to_json(
        self,
        *,
        discovered_at: datetime,
        display_url: str | None = None,
    ) -> dict[str, Any]:
        description = self.repo.description
        if description is not None:
            description = " ".join(description.split())[:1000] or None

        summary = " ".join(self.summary_original.split())[:500]
        if not summary:
            summary = "No description provided."

        topics = list(dict.fromkeys(self.repo.topics))[:20]
        item: dict[str, Any] = {
            "id": self.repo.full_name,
            "full_name": self.repo.full_name,
            "html_url": self.repo.html_url,
            "description": description,
            "summary_original": summary,
            "summary_zh": self.summary_zh,
            "translated": self.translated,
            "category": self.repo.category,
            "score": round(float(self.score), 4),
            "stars": int(self.repo.stars),
            "forks": int(self.repo.forks),
            "language": self.repo.language,
            "topics": topics,
            "homepage": self.repo.homepage,
            "pushed_at": (
                self.repo.pushed_at.isoformat()
                if self.repo.pushed_at is not None
                else None
            ),
            "discovered_at": discovered_at.isoformat(),
            "source": "github_search",
            "license_spdx": self.repo.license_spdx,
            "ai_status": self.ai_status,
        }
        if display_url:
            item["display_url"] = display_url
        return item

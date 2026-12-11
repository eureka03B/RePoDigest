"""Deterministic rules and scoring, applied before any optional AI step."""

from __future__ import annotations

import math
from datetime import datetime

from .models import RepoMeta


def _haystack(repo: RepoMeta) -> str:
    parts = [
        repo.full_name,
        repo.description or "",
        " ".join(repo.topics),
    ]
    return " ".join(parts).casefold()


def filter_reason(
    repo: RepoMeta,
    *,
    min_stars: int,
    max_age_days: int,
    exclude_archived: bool,
    exclude_forks: bool,
    blocked_owners: tuple[str, ...],
    blocked_repos: tuple[str, ...],
    now: datetime,
) -> str | None:
    """Return a human-readable rejection reason, or None when accepted."""

    if repo.stars < min_stars:
        return f"stars {repo.stars} < {min_stars}"
    if exclude_archived and repo.archived:
        return "archived"
    if exclude_forks and repo.fork:
        return "fork"
    if repo.owner.casefold() in blocked_owners:
        return "blocked owner"
    if repo.full_name.casefold() in blocked_repos:
        return "blocked repo"
    if repo.pushed_at is None:
        return "missing pushed_at"

    age_days = (now - repo.pushed_at).total_seconds() / 86400
    if age_days > max_age_days:
        return f"stale ({age_days:.1f} days > {max_age_days})"
    if age_days < -1:
        return "pushed_at is in the future"
    return None


def rule_score(
    repo: RepoMeta,
    *,
    max_age_days: int,
    keywords: tuple[str, ...],
    now: datetime,
) -> float:
    """A 0..1 explainable score used when AI is disabled or unavailable."""

    if repo.pushed_at is None:
        return 0.0

    age_days = max(0.0, (now - repo.pushed_at).total_seconds() / 86400)
    recency = max(0.0, min(1.0, 1.0 - age_days / max(1, max_age_days)))
    star_score = min(1.0, math.log10(max(repo.stars, 1)) / 4.0)

    keyword_score = 0.0
    if keywords:
        haystack = _haystack(repo)
        matches = sum(1 for keyword in keywords if keyword.casefold() in haystack)
        keyword_score = min(1.0, matches / 3.0)

    score = 0.55 * star_score + 0.35 * recency + 0.10 * keyword_score
    return round(max(0.0, min(1.0, score)), 4)


def rule_summary(repo: RepoMeta, *, max_chars: int) -> str:
    text = " ".join((repo.description or "").split())
    if not text:
        text = "No description provided."
    return text[: max(1, max_chars)]

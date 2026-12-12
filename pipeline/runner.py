"""Stage 3 orchestration: discover, filter, optionally enrich with AI, dedupe, persist, notify."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Any

from .ai import AIEnricher, AIError
from .classify import classify_repo
from .config import CategoryConfig, load_runtime
from .filters import filter_reason, rule_score, rule_summary
from .github import GitHubClient, GitHubError
from .link_rewrite import rewrite_github_url
from .models import Candidate
from .notify import NotifyError, WebhookNotifier
from .store import Store, StoreError

LOG = logging.getLogger(__name__)


class PipelineError(RuntimeError):
    """The digest could not be produced safely."""


@dataclass
class RunSummary:
    status: str
    categories: int = 0
    discovered: int = 0
    accepted: int = 0
    selected: int = 0
    pushed: int = 0
    skipped_notified: int = 0
    webhook: str = "disabled"
    ai_attempted: int = 0
    ai_ok: int = 0
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "categories": self.categories,
            "discovered": self.discovered,
            "accepted": self.accepted,
            "selected": self.selected,
            "pushed": self.pushed,
            "skipped_notified": self.skipped_notified,
            "webhook": self.webhook,
            "ai_attempted": self.ai_attempted,
            "ai_ok": self.ai_ok,
            "errors": self.errors,
        }

    def human(self) -> str:
        base = (
            f"RePoDigest status={self.status} categories={self.categories} "
            f"discovered={self.discovered} accepted={self.accepted} "
            f"selected={self.selected} pushed={self.pushed} "
            f"skipped_notified={self.skipped_notified} webhook={self.webhook} "
            f"ai_attempted={self.ai_attempted} ai_ok={self.ai_ok}"
        )
        if self.errors:
            base += f" errors={len(self.errors)}"
        return base


def _normalise_now(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _github_client(config: dict[str, Any]) -> GitHubClient:
    discovery = config["discovery"]
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        LOG.warning("GITHUB_TOKEN is not set; using unauthenticated GitHub Search API")
    return GitHubClient(
        token=token,
        user_agent=str(discovery["user_agent"]),
        timeout_seconds=float(discovery["timeout_seconds"]),
        max_retries=int(discovery["max_retries"]),
        min_interval_seconds=float(discovery["request_interval_seconds"]),
    )


def _collect_candidates(
    *,
    config: dict[str, Any],
    categories: list[CategoryConfig],
    client: GitHubClient,
    now: datetime,
) -> tuple[list[Candidate], int, int, list[str]]:
    discovery = config["discovery"]
    filters = config["filters"]
    pushed_since = (
        now - timedelta(days=int(discovery["lookback_days"]))
    ).date().isoformat()
    blocked_owners = tuple(
        owner.casefold() for owner in filters["blocked_owners"]
    )
    blocked_repos = tuple(
        repo.casefold() for repo in filters["blocked_repos"]
    )
    min_score = float(config["digest"]["min_score"])
    max_summary = int(config["ai"]["max_summary_chars"])
    ai_enabled = bool(config["ai"]["enabled"])
    ai_status = "fallback" if ai_enabled else "disabled"

    by_repo: dict[int, Candidate] = {}
    discovered = 0
    accepted = 0
    errors: list[str] = []

    for category in categories:
        query = category.query_for(pushed_since)
        try:
            repos = client.search_all(
                query,
                sort=str(discovery["sort"]),
                order=str(discovery["order"]),
                per_page=int(discovery["per_page"]),
                max_pages=int(discovery["max_pages_per_category"]),
            )
        except GitHubError as exc:
            message = f"{category.id}: {exc}"
            errors.append(message)
            LOG.error("category failed: %s", message)
            continue

        discovered += len(repos)
        LOG.info("category=%s fetched=%d", category.id, len(repos))
        category_candidates: list[Candidate] = []
        for repo in repos:
            category_repo = replace(
                repo,
                category=category.id,
                category_name=category.name,
            )
            classified = classify_repo(
                category_repo,
                categories,
                fallback_category_id=category.id,
            )
            category_repo = replace(
                category_repo,
                category=classified.id,
                category_name=classified.name,
            )
            reason = filter_reason(
                category_repo,
                min_stars=category.min_stars,
                max_age_days=category.max_age_days,
                exclude_archived=bool(filters["exclude_archived"]),
                exclude_forks=bool(filters["exclude_forks"]),
                blocked_owners=blocked_owners,
                blocked_repos=blocked_repos,
                now=now,
            )
            if reason:
                LOG.debug("skip %s: %s", repo.full_name, reason)
                continue

            score = rule_score(
                category_repo,
                max_age_days=category.max_age_days,
                keywords=category.keywords,
                now=now,
            )
            if score < min_score:
                LOG.debug("skip %s: score %.3f < %.3f", repo.full_name, score, min_score)
                continue

            accepted += 1
            category_candidates.append(
                Candidate(
                    repo=category_repo,
                    score=score,
                    summary_original=rule_summary(
                        category_repo, max_chars=max_summary
                    ),
                    summary_zh=None,
                    translated=False,
                    ai_status=ai_status,
                )
            )

        category_candidates.sort(
            key=lambda candidate: (
                -candidate.score,
                -candidate.repo.stars,
                candidate.repo.full_name.casefold(),
            )
        )
        for candidate in category_candidates[: category.per_category_limit]:
            previous = by_repo.get(candidate.repo.repo_id)
            if previous is None or candidate.score > previous.score:
                by_repo[candidate.repo.repo_id] = candidate

    candidates = sorted(
        by_repo.values(),
        key=lambda candidate: (
            -candidate.score,
            -candidate.repo.stars,
            candidate.repo.full_name.casefold(),
        ),
    )
    return candidates, discovered, accepted, errors


def _apply_ai(
    candidates: list[Candidate],
    *,
    config: dict[str, Any],
    enricher: AIEnricher,
) -> tuple[list[Candidate], int, int]:
    """Enrich the top N rule-ranked candidates, falling back per item."""

    limit = max(0, min(100, int(config["ai"]["max_candidates"])))
    if limit == 0:
        return candidates, 0, 0

    enriched: list[Candidate] = []
    attempted = 0
    for candidate in candidates[:limit]:
        attempted += 1
        try:
            enriched.append(enricher.enrich(candidate))
        except AIError as exc:
            LOG.warning(
                "AI fallback for %s: %s",
                candidate.repo.full_name,
                exc,
            )
            enriched.append(replace(candidate, ai_status="fallback"))

    result = sorted(
        enriched + candidates[limit:],
        key=lambda candidate: (
            -candidate.score,
            -candidate.repo.stars,
            candidate.repo.full_name.casefold(),
        ),
    )
    ai_ok = sum(1 for candidate in result if candidate.ai_status == "ok")
    return result, attempted, ai_ok


def _build_items(
    candidates: list[Candidate],
    *,
    config: dict[str, Any],
    now: datetime,
) -> list[dict[str, Any]]:
    link_cfg = config["link_rewrite"]
    enabled = bool(link_cfg["enabled"])
    template = str(link_cfg["template"])
    items: list[dict[str, Any]] = []
    for candidate in candidates:
        try:
            display_url = rewrite_github_url(
                html_url=candidate.repo.html_url,
                owner=candidate.repo.owner,
                repo=candidate.repo.name,
                enabled=enabled,
                template=template,
            )
        except ValueError as exc:
            raise PipelineError(f"link_rewrite failed: {exc}") from exc
        items.append(
            candidate.to_json(
                discovered_at=now,
                display_url=display_url if enabled else None,
            )
        )
    return items


def _notify(
    *,
    config: dict[str, Any],
    store: Store,
    candidates: list[Candidate],
    items_by_id: dict[str, dict[str, Any]],
    now: datetime,
    notifier: WebhookNotifier | None,
) -> tuple[int, int, str]:
    webhook = config["notify"]["webhook"]
    if not webhook["enabled"]:
        return 0, 0, "disabled"

    url = os.environ.get(str(webhook["url_env"]), "")
    if not url:
        LOG.warning("webhook enabled but %s is empty; skipping", webhook["url_env"])
        return 0, 0, "skipped_no_url"

    unnotified = store.filter_unnotified(candidates)
    skipped = len(candidates) - len(unnotified)
    if not unnotified:
        LOG.info("all selected projects were already notified; skipping webhook")
        return 0, skipped, "skipped_no_new"

    to_send = unnotified[: int(webhook["max_items"])]
    payload_items = [
        items_by_id[candidate.repo.full_name]
        for candidate in to_send
        if candidate.repo.full_name in items_by_id
    ]
    secret = os.environ.get(str(webhook["hmac_secret_env"]), "") or None
    owns_notifier = notifier is None
    active_notifier = notifier or WebhookNotifier(
        url,
        secret=secret,
        timeout_seconds=float(webhook["timeout_seconds"]),
    )
    try:
        pushed = active_notifier.send(payload_items, generated_at=now)
    finally:
        if owns_notifier:
            active_notifier.close()

    store.mark_notified(to_send, notified_at=now)
    return pushed, skipped, "sent"


def run_digest(
    config_path: str,
    categories_path: str,
    *,
    dry_run: bool = False,
    now: datetime | None = None,
    github_client: GitHubClient | None = None,
    notifier: WebhookNotifier | None = None,
    ai_enricher: AIEnricher | None = None,
) -> RunSummary:
    """Run one digest cycle.

    Dependency injection is used by tests; production callers pass nothing and
    let the function create the HTTP clients.
    """

    config, categories = load_runtime(config_path, categories_path)
    current = _normalise_now(now)
    summary = RunSummary(status="dry_run", categories=len(categories))
    if dry_run:
        for category in categories:
            LOG.info(
                "dry-run category=%s min_stars=%d max_age_days=%d limit=%d",
                category.id,
                category.min_stars,
                category.max_age_days,
                category.per_category_limit,
            )
        return summary

    owns_client = github_client is None
    client = github_client or _github_client(config)
    store: Store | None = None
    run_id: int | None = None
    active_ai: AIEnricher | None = ai_enricher
    owns_ai = False

    try:
        candidates, discovered, accepted, errors = _collect_candidates(
            config=config,
            categories=categories,
            client=client,
            now=current,
        )
        summary.discovered = discovered
        summary.accepted = accepted
        summary.errors = errors

        if not candidates and errors:
            raise PipelineError(
                "all categories failed; refusing to overwrite existing data"
            )

        if config["ai"]["enabled"] and active_ai is None:
            active_ai = AIEnricher.from_config(config, categories)
            owns_ai = active_ai is not None
        if config["ai"]["enabled"] and active_ai is None:
            LOG.warning("AI is enabled but unavailable; using rule fallback")
        if config["ai"]["enabled"] and active_ai is not None:
            candidates, attempted, ai_ok = _apply_ai(
                candidates,
                config=config,
                enricher=active_ai,
            )
            summary.ai_attempted = attempted
            summary.ai_ok = ai_ok

        digest_cfg = config["digest"]
        max_items = int(digest_cfg["max_items"])
        if not config["ai"]["enabled"] and not digest_cfg["include_without_ai"]:
            LOG.warning(
                "AI is disabled and include_without_ai=false; no digest items"
            )
            selected: list[Candidate] = []
        else:
            selected = [
                candidate
                for candidate in candidates
                if candidate.score >= float(digest_cfg["min_score"])
            ][:max_items]
        summary.selected = len(selected)

        paths = config["paths"]
        store = Store(
            paths["database"],
            projects_json=paths["projects_json"],
            public_json=paths["public_json"],
        )
        run_id = store.start_run(current)
        store.upsert(candidates, seen_at=current)

        items = _build_items(selected, config=config, now=current)
        store.write_projects(
            items,
            generated_at=current,
            limit=max(50, max_items),
        )

        items_by_id = {item["id"]: item for item in items}
        pushed, skipped, webhook_status = _notify(
            config=config,
            store=store,
            candidates=selected,
            items_by_id=items_by_id,
            now=current,
            notifier=notifier,
        )
        summary.pushed = pushed
        summary.skipped_notified = skipped
        summary.webhook = webhook_status
        summary.status = "partial" if errors else "ok"
        store.finish_run(
            run_id,
            finished_at=current,
            status=summary.status,
            discovered=discovered,
            filtered=accepted,
            selected=len(selected),
            pushed=pushed,
        )
        return summary

    except Exception as exc:
        if store is not None and run_id is not None:
            store.finish_run(
                run_id,
                finished_at=current,
                status="failed",
                discovered=summary.discovered,
                filtered=summary.accepted,
                selected=summary.selected,
                pushed=summary.pushed,
                error=f"{type(exc).__name__}: {exc}"[:500],
            )
        raise
    finally:
        if store is not None:
            store.close()
        if owns_client:
            client.close()
        if owns_ai and active_ai is not None:
            active_ai.close()


__all__ = [
    "PipelineError",
    "RunSummary",
    "run_digest",
    "NotifyError",
    "StoreError",
]

"""Rule-based category assignment using GitHub repository topics.

GitHub repository "topics" are the closest public equivalent to labels. Search
queries already provide a fallback category; this layer only changes it when a
different enabled category has a stronger exact topic overlap.
"""

from __future__ import annotations

from .config import CategoryConfig
from .models import RepoMeta


def classify_repo(
    repo: RepoMeta,
    categories: list[CategoryConfig],
    *,
    fallback_category_id: str,
) -> CategoryConfig:
    if not categories:
        raise ValueError("at least one category is required")

    by_id = {category.id: category for category in categories}
    fallback = by_id.get(fallback_category_id, categories[0])
    repo_topics = {topic.casefold() for topic in repo.topics if topic}

    best = fallback
    best_score = 0
    for category in categories:
        category_topics = {topic.casefold() for topic in category.topics if topic}
        if not category_topics:
            continue
        score = len(repo_topics & category_topics)
        if score > best_score or (
            score == best_score and category.id == fallback.id
        ):
            best = category
            best_score = score

    return best

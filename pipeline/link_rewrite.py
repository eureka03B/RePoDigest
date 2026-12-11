"""Optional display-link rewriting.

This is intentionally a pure string operation. It never fetches the rewritten
URL, never proxies content, and never forwards credentials. The feature is
disabled by default.
"""

from __future__ import annotations

from urllib.parse import quote

_ALLOWED_KEYS = {"owner", "repo", "full_name", "url"}


def rewrite_github_url(
    *,
    html_url: str,
    owner: str,
    repo: str,
    enabled: bool,
    template: str,
) -> str:
    """Return the original URL, or a configured display URL.

    Supported placeholders: ``{owner}``, ``{repo}``, ``{full_name}``, ``{url}``.
    Unknown placeholders and non-HTTPS results are rejected.
    """

    if not enabled:
        return html_url
    if not template.startswith("https://"):
        raise ValueError("link_rewrite.template must start with https://")

    values = {
        "owner": quote(owner, safe=""),
        "repo": quote(repo, safe=""),
        "full_name": quote(f"{owner}/{repo}", safe="/"),
        "url": quote(html_url, safe=":/"),
    }
    try:
        rendered = template.format(**values)
    except KeyError as exc:
        raise ValueError(f"unknown link_rewrite placeholder: {exc}") from exc
    if not rendered.startswith("https://"):
        raise ValueError("link_rewrite result must start with https://")
    return rendered

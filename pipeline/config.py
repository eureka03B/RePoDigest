"""Typed-ish config loading and JSON Schema validation.

Loads and validates the two YAML files, then resolves effective category
thresholds for the pipeline. Keeping schema paths and precedence here avoids
duplicating them in the CLI and tests.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"


class ConfigError(ValueError):
    """Raised when a config file cannot be read or parsed."""


def load_yaml(path: str | Path) -> Any:
    file_path = Path(path)
    if not file_path.is_file():
        raise ConfigError(f"file not found: {file_path}")
    try:
        with file_path.open("r", encoding="utf-8") as handle:
            document = yaml.safe_load(handle)
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML in {file_path}: {exc}") from exc
    if document is None:
        raise ConfigError(f"empty YAML document: {file_path}")
    return document


def load_schema(name: str) -> dict[str, Any]:
    path = SCHEMA_DIR / name
    if not path.is_file():
        raise ConfigError(f"schema not found: {path}")
    try:
        schema = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"invalid JSON schema {path}: {exc}") from exc
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as exc:
        raise ConfigError(f"invalid JSON schema {path}: {exc.message}") from exc
    return schema


def _format_path(parts: Any) -> str:
    rendered = "$"
    for part in parts:
        if isinstance(part, int):
            rendered += f"[{part}]"
        else:
            rendered += f".{part}"
    return rendered


def validate_document(document: Any, schema_name: str) -> list[str]:
    validator = Draft202012Validator(load_schema(schema_name))
    errors = sorted(
        validator.iter_errors(document),
        key=lambda error: tuple(str(part) for part in error.absolute_path),
    )
    return [
        f"{_format_path(error.absolute_path)}: {error.message}" for error in errors
    ]


def validate_files(
    config_path: str | Path,
    categories_path: str | Path,
) -> list[str]:
    """Validate config and categories, returning human-readable errors."""

    errors = validate_document(load_yaml(config_path), "config.schema.json")
    errors.extend(
        validate_document(load_yaml(categories_path), "categories.schema.json")
    )
    return errors


@dataclass(frozen=True)
class CategoryConfig:
    """A resolved category with its effective thresholds."""

    id: str
    name: str
    min_stars: int
    max_age_days: int
    per_category_limit: int
    query: str
    keywords: tuple[str, ...]
    ai_hint: str
    topics: tuple[str, ...] = ()

    def query_for(self, pushed_since: str) -> str:
        formatted = self.query.replace("{min_stars}", str(self.min_stars)).replace(
            "{pushed_since}", pushed_since
        )
        if "{" in formatted or "}" in formatted:
            raise ConfigError(
                f"unknown placeholder in query for category {self.id!r}: {formatted}"
            )
        return formatted


def load_runtime(
    config_path: str | Path,
    categories_path: str | Path,
) -> tuple[dict[str, Any], list[CategoryConfig]]:
    """Load, validate and resolve the two YAML files.

    Raises ConfigError with all schema errors, duplicate ids or unknown query
    placeholders. No network or file writes happen here.
    """

    config = load_yaml(config_path)
    categories_document = load_yaml(categories_path)
    errors = validate_document(config, "config.schema.json")
    errors.extend(
        validate_document(categories_document, "categories.schema.json")
    )
    if errors:
        raise ConfigError("invalid configuration:\n" + "\n".join(errors))

    defaults = categories_document["defaults"]
    fallback_min_stars = int(config["filters"]["min_stars"])
    fallback_max_age = int(config["filters"]["max_age_days"])
    enabled: list[CategoryConfig] = []
    seen: set[str] = set()

    for raw in categories_document["categories"]:
        if not raw["enabled"]:
            continue
        category_id = raw["id"]
        if category_id in seen:
            raise ConfigError(f"duplicate category id: {category_id}")
        seen.add(category_id)
        enabled.append(
            CategoryConfig(
                id=category_id,
                name=raw["name"],
                min_stars=int(
                    raw.get("min_stars", defaults.get("min_stars", fallback_min_stars))
                ),
                max_age_days=int(
                    raw.get(
                        "max_age_days",
                        defaults.get("max_age_days", fallback_max_age),
                    )
                ),
                per_category_limit=int(
                    raw.get(
                        "per_category_limit",
                        defaults.get("per_category_limit", 10),
                    )
                ),
                query=raw["query"],
                keywords=tuple(raw.get("keywords", [])),
                ai_hint=raw.get("ai_hint", ""),
                topics=tuple(raw.get("topics", [])),
            )
        )

    if not enabled:
        raise ConfigError("no enabled categories in categories file")
    return config, enabled

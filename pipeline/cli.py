"""RePoDigest command line entry point.

Stage 3 exposes config validation, the daily digest pipeline and a launcher
for the read-only MCP adapter. The pipeline validates inputs before touching
the network or writing data.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .config import ConfigError, load_runtime, load_yaml, validate_document
from .notify import NotifyError
from .runner import PipelineError, run_digest
from .serve import DashboardServer
from .store import StoreError


def _add_config_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config.yaml"),
        help="runtime config YAML (default: config.yaml)",
    )
    parser.add_argument(
        "--categories",
        type=Path,
        default=Path("categories.yaml"),
        help="categories YAML (default: categories.yaml)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repodigest",
        description="RePoDigest — non-official GitHub project discovery and digest tool",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"RePoDigest {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser(
        "validate-config",
        help="validate config.yaml and categories.yaml against JSON Schema",
    )
    _add_config_arguments(validate)

    run = subparsers.add_parser(
        "run",
        help="run the daily digest pipeline",
    )
    _add_config_arguments(run)
    run.add_argument(
        "--dry-run",
        action="store_true",
        help="validate inputs and print the resolved plan without fetching",
    )
    run.add_argument(
        "--json",
        action="store_true",
        help="print only the run summary as JSON on stdout",
    )

    mcp = subparsers.add_parser(
        "mcp",
        help="launch the read-only MCP adapter over stdio (requires the mcp extra)",
    )
    mcp.add_argument(
        "--config",
        type=Path,
        default=Path("config.yaml"),
        help="runtime config YAML (default: config.yaml)",
    )

    serve = subparsers.add_parser(
        "serve",
        help="serve the read-only local dashboard on a loopback URL",
    )
    serve.add_argument(
        "--config",
        type=Path,
        default=Path("config.yaml"),
        help="runtime config YAML (default: config.yaml)",
    )
    serve.add_argument(
        "--host",
        default="127.0.0.1",
        help="loopback host (default: 127.0.0.1)",
    )
    serve.add_argument(
        "--port",
        type=int,
        default=0,
        help="port; 0 chooses a free port (default: 0)",
    )
    serve.add_argument(
        "--json",
        action="store_true",
        help="print the local URL as JSON before serving",
    )
    return parser


def _validate(args: argparse.Namespace) -> int:
    try:
        load_runtime(args.config, args.categories)
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    print(f"config OK: {args.config} / {args.categories}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate-config":
        return _validate(args)

    if args.command == "run":
        logging.basicConfig(
            level=logging.INFO,
            format="%(levelname)s %(message)s",
            stream=sys.stderr,
        )
        try:
            summary = run_digest(
                str(args.config),
                str(args.categories),
                dry_run=bool(args.dry_run),
            )
        except ConfigError as exc:
            print(f"config error: {exc}", file=sys.stderr)
            return 2
        except (PipelineError, NotifyError, StoreError) as exc:
            print(f"pipeline error: {exc}", file=sys.stderr)
            return 1
        except Exception as exc:  # pragma: no cover - defensive CLI boundary
            print(
                f"pipeline failed: {type(exc).__name__}: {exc}",
                file=sys.stderr,
            )
            return 1

        if args.json:
            print(json.dumps(summary.as_dict(), ensure_ascii=False))
        else:
            print(summary.human())
            for error in summary.errors:
                print(f"  warning: {error}", file=sys.stderr)
        return 0

    if args.command == "mcp":
        try:
            config = load_yaml(args.config)
            errors = validate_document(config, "config.schema.json")
        except ConfigError as exc:
            print(f"config error: {exc}", file=sys.stderr)
            return 2
        if errors:
            print("config is invalid:", file=sys.stderr)
            for error in errors:
                print(f"  - {error}", file=sys.stderr)
            return 2
        if not config["mcp"]["enabled"]:
            print("mcp.enabled is false; not starting the adapter.", file=sys.stderr)
            return 2
        env = os.environ.copy()
        env["REPODIGEST_PROJECTS_JSON"] = str(config["mcp"]["projects_json"])
        return subprocess.call([sys.executable, "-m", "adapters.mcp"], env=env)

    if args.command == "serve":
        logging.basicConfig(
            level=logging.INFO,
            format="%(levelname)s %(message)s",
            stream=sys.stderr,
        )
        try:
            config = load_yaml(args.config)
            errors = validate_document(config, "config.schema.json")
        except ConfigError as exc:
            print(f"config error: {exc}", file=sys.stderr)
            return 2
        if errors:
            print("config is invalid:", file=sys.stderr)
            for error in errors:
                print(f"  - {error}", file=sys.stderr)
            return 2

        try:
            server = DashboardServer(
                config["paths"]["projects_json"],
                host=str(args.host),
                port=int(args.port),
            )
            url = server.start()
        except (OSError, ValueError) as exc:
            print(f"dashboard error: {exc}", file=sys.stderr)
            return 1

        try:
            if args.json:
                print(
                    json.dumps(
                        {
                            "url": url,
                            "host": server.host,
                            "port": server.port,
                            "data": config["paths"]["projects_json"],
                        },
                        ensure_ascii=False,
                    ),
                    flush=True,
                )
            else:
                print(f"RePoDigest local dashboard: {url}", flush=True)
                print("Press Ctrl+C to stop.", flush=True)
            server.wait()
        except KeyboardInterrupt:
            print("\nstopping dashboard", file=sys.stderr)
        finally:
            server.stop()
        return 0

    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

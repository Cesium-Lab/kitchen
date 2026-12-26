"""Operator CLI.

Commands:
  check-config     validate configuration (exit 1 with a redacted message on error)
  export-openapi   write the OpenAPI schema used to generate frontend types
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import create_engine

from app.config import ConfigError, Settings

DEFAULT_OPENAPI_PATH = Path(__file__).resolve().parents[2] / "openapi.json"


def check_config() -> int:
    try:
        settings = Settings()
        settings.resolved_database_url()
    except (ConfigError, ValueError) as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 1
    print(f"configuration ok (APP_ENV={settings.app_env})")
    return 0


def openapi_document() -> str:
    from app.main import create_app

    # The schema does not depend on the database; an unconnected engine suffices.
    settings = Settings(app_env="test", database_url="postgresql+psycopg://unused/unused")
    app = create_app(settings, engine=create_engine(settings.resolved_database_url()))
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


def export_openapi(output: Path) -> int:
    output.write_text(openapi_document(), encoding="utf-8")
    print(f"wrote {output}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check-config", help="validate configuration")
    export = sub.add_parser("export-openapi", help="write OpenAPI JSON")
    export.add_argument("--output", type=Path, default=DEFAULT_OPENAPI_PATH)
    args = parser.parse_args(argv)

    if args.command == "check-config":
        return check_config()
    if args.command == "export-openapi":
        return export_openapi(args.output)
    parser.error(f"unknown command {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

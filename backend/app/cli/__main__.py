"""Operator CLI: ``python -m app.cli <command>``.

Commands:
  check-config     validate configuration (exit 1 with a redacted message on error)
  export-openapi   write the OpenAPI schema used to generate frontend types
  bootstrap-owner  create the first local owner account and their household
  add-member       add a local account to an existing household
  seed-demo        add synthetic locations/categories/products (development/test only)
  purge-idempotency  delete idempotency records older than N days (min and default 30)

Passwords are never accepted as arguments: they are read interactively, from
--password-file, or from one line of stdin with --password-stdin.
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.auth.passwords import PasswordPolicyError, check_password_policy
from app.clock import utc_now
from app.config import ConfigError, Settings, read_secret_file
from app.db import build_engine
from app.models import Household
from app.services.households import (
    ProvisioningError,
    add_member,
    bootstrap_owner,
    create_local_user,
)
from app.services.idempotency import RETENTION_DAYS, purge
from app.services.seed import seed_demo

DEFAULT_OPENAPI_PATH = Path(__file__).resolve().parents[2] / "openapi.json"


class CliError(Exception):
    pass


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


def read_password(args: argparse.Namespace) -> str:
    if args.password_file is not None:
        password = read_secret_file(args.password_file, "--password-file")
    elif args.password_stdin:
        password = sys.stdin.readline().rstrip("\r\n")
    else:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Repeat password: ") != password:
            raise CliError("passwords do not match")
    try:
        check_password_policy(password)
    except PasswordPolicyError as exc:
        raise CliError(str(exc)) from exc
    return password


@contextmanager
def _db(settings: Settings) -> Iterator[Session]:
    """One session on a short-lived engine, always disposed (no leaked connections)."""
    engine = build_engine(settings)
    try:
        with sessionmaker(bind=engine, expire_on_commit=False)() as session:
            yield session
    finally:
        engine.dispose()


def cmd_bootstrap_owner(args: argparse.Namespace, settings: Settings) -> int:
    password = read_password(args)
    with _db(settings) as db:
        user, household = bootstrap_owner(
            db, args.email, args.display_name, password, args.household_name, args.timezone
        )
        db.commit()
        print(f"created owner {user.id} and household {household.id} ({household.name})")
    return 0


def cmd_add_member(args: argparse.Namespace, settings: Settings) -> int:
    password = read_password(args)
    with _db(settings) as db:
        household = db.get(Household, args.household_id)
        if household is None:
            raise CliError("household not found")
        user = create_local_user(db, args.email, args.display_name, password)
        add_member(db, household, user, args.role)
        db.commit()
        print(f"added {args.role} {user.id} to household {household.id}")
    return 0


def cmd_seed_demo(args: argparse.Namespace, settings: Settings) -> int:
    if settings.app_env == "production":
        raise CliError("seed-demo is only available in development and test")
    with _db(settings) as db:
        household_id: uuid.UUID | None = args.household_id
        if household_id is None:
            ids = db.scalars(select(Household.id).limit(2)).all()
            if len(ids) != 1:
                raise CliError("pass --household-id (there is not exactly one household)")
            household_id = ids[0]
        elif db.get(Household, household_id) is None:
            raise CliError("household not found")
        result = seed_demo(db, household_id)
        db.commit()
    print(
        f"seeded household {household_id}: {result.locations_created} locations, "
        f"{result.categories_created} categories, {result.products_created} products created"
    )
    return 0


def _add_password_options(parser: argparse.ArgumentParser) -> None:
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--password-file", type=Path, help="read the password from this file")
    group.add_argument(
        "--password-stdin", action="store_true", help="read the password from one line of stdin"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check-config", help="validate configuration")
    export = sub.add_parser("export-openapi", help="write OpenAPI JSON")
    export.add_argument("--output", type=Path, default=DEFAULT_OPENAPI_PATH)

    boot = sub.add_parser("bootstrap-owner", help="create the first owner and household")
    boot.add_argument("--email", required=True)
    boot.add_argument("--display-name", required=True)
    boot.add_argument("--household-name", default="Home")
    boot.add_argument("--timezone", required=True, help="IANA zone, e.g. America/Los_Angeles")
    _add_password_options(boot)

    member = sub.add_parser("add-member", help="add a local account to a household")
    member.add_argument("--household-id", type=uuid.UUID, required=True)
    member.add_argument("--email", required=True)
    member.add_argument("--display-name", required=True)
    member.add_argument("--role", choices=("member", "owner"), default="member")
    _add_password_options(member)

    seed = sub.add_parser("seed-demo", help="synthetic demo catalog (development/test only)")
    seed.add_argument("--household-id", type=uuid.UUID)

    purge_cmd = sub.add_parser("purge-idempotency", help="delete old idempotency records")
    purge_cmd.add_argument("--older-than-days", type=int, default=RETENTION_DAYS)
    return parser


def cmd_purge_idempotency(args: argparse.Namespace, settings: Settings) -> int:
    try:
        with _db(settings) as db:
            removed = purge(db, utc_now(), args.older_than_days)
            db.commit()
    except ValueError as exc:
        raise CliError(str(exc)) from exc
    print(f"removed {removed} idempotency records older than {args.older_than_days} days")
    return 0


DB_COMMANDS: dict[str, Callable[[argparse.Namespace, Settings], int]] = {
    "bootstrap-owner": cmd_bootstrap_owner,
    "add-member": cmd_add_member,
    "seed-demo": cmd_seed_demo,
    "purge-idempotency": cmd_purge_idempotency,
}


def main(argv: list[str] | None = None, settings: Settings | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "check-config":
        return check_config()
    if args.command == "export-openapi":
        return export_openapi(args.output)
    try:
        return DB_COMMANDS[args.command](args, settings or Settings())
    except (CliError, ProvisioningError, ConfigError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

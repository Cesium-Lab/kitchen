"""Owner bootstrap, member provisioning and demo seed (A01 bootstrap portion)."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cli.__main__ import main
from app.models import Category, Household, HouseholdMember, Location, Product, User
from tests.conftest import make_settings
from tests.helpers import PASSWORD, Api


@pytest.fixture
def password_file(tmp_path: Path) -> Path:
    path = tmp_path / "pw"
    path.write_text(PASSWORD + "\n", encoding="utf-8")
    return path


def run(argv: list[str], url: str, **overrides: object) -> int:
    return main(argv, settings=make_settings(**({"database_url": url} | overrides)))


def bootstrap(url: str, password_file: Path, email: str = "owner@example.test") -> int:
    return run(
        [
            "bootstrap-owner",
            "--email", email,
            "--display-name", "Owner",
            "--household-name", "Home",
            "--timezone", "America/Chicago",
            "--password-file", str(password_file),
        ],
        url,
    )  # fmt: skip


def test_bootstrap_owner_then_login(
    migrated_database_url: str, password_file: Path, db: Session, api: Api
) -> None:
    assert bootstrap(migrated_database_url, password_file) == 0
    user = db.scalar(select(User))
    assert user is not None
    assert user.password_hash is not None
    assert user.password_hash.startswith("$argon2id$")
    assert PASSWORD not in user.password_hash
    membership = db.scalar(select(HouseholdMember))
    assert membership is not None
    assert membership.role == "owner"
    household = db.get(Household, membership.household_id)
    assert household is not None
    assert household.timezone == "America/Chicago"
    assert api.login("owner@example.test").status_code == 200


def test_bootstrap_refuses_duplicate_email(
    migrated_database_url: str, password_file: Path, db: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    assert bootstrap(migrated_database_url, password_file) == 0
    assert bootstrap(migrated_database_url, password_file, "OWNER@example.test") == 1
    assert "already exists" in capsys.readouterr().err
    assert db.scalar(select(func.count()).select_from(Household)) == 1  # nothing half-created


def test_bootstrap_rejects_weak_password_and_bad_timezone(
    migrated_database_url: str, tmp_path: Path, db: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    weak = tmp_path / "weak"
    weak.write_text("", encoding="utf-8")
    assert bootstrap(migrated_database_url, weak) == 1
    assert "is empty" in capsys.readouterr().err
    good = tmp_path / "good"
    good.write_text(PASSWORD, encoding="utf-8")
    code = run(
        ["bootstrap-owner", "--email", "a@example.test", "--display-name", "A",
         "--timezone", "Not/AZone", "--password-file", str(good)],
        migrated_database_url,
    )  # fmt: skip
    assert code == 1
    assert "unknown IANA timezone" in capsys.readouterr().err
    assert db.scalar(select(func.count()).select_from(User)) == 0


def test_password_from_stdin(
    migrated_database_url: str, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(PASSWORD + "\n"))
    code = run(
        ["bootstrap-owner", "--email", "stdin@example.test", "--display-name", "S",
         "--timezone", "UTC", "--password-stdin"],
        migrated_database_url,
    )  # fmt: skip
    assert code == 0
    assert db.scalar(select(User.login_email)) == "stdin@example.test"


def test_password_is_not_an_argument() -> None:
    with pytest.raises(SystemExit):
        main(["bootstrap-owner", "--email", "x@example.test", "--display-name", "X",
              "--timezone", "UTC", "--password", PASSWORD])  # fmt: skip


def test_add_member(migrated_database_url: str, password_file: Path, db: Session, api: Api) -> None:
    bootstrap(migrated_database_url, password_file)
    household_id = db.scalar(select(Household.id))
    code = run(
        ["add-member", "--household-id", str(household_id), "--email", "m@example.test",
         "--display-name", "Member", "--password-file", str(password_file)],
        migrated_database_url,
    )  # fmt: skip
    assert code == 0
    response = api.login("m@example.test")
    assert response.json()["memberships"][0]["role"] == "member"


def test_seed_demo_is_idempotent(
    migrated_database_url: str, password_file: Path, db: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    bootstrap(migrated_database_url, password_file)
    assert run(["seed-demo"], migrated_database_url) == 0
    assert "4 locations, 5 categories, 8 products created" in capsys.readouterr().out
    assert run(["seed-demo"], migrated_database_url) == 0
    assert "0 locations, 0 categories, 0 products created" in capsys.readouterr().out
    assert db.scalar(select(func.count()).select_from(Location)) == 4
    assert db.scalar(select(func.count()).select_from(Category)) == 5
    assert db.scalar(select(func.count()).select_from(Product)) == 8
    assert (
        db.scalar(select(func.count()).select_from(Product).where(Product.barcode.is_not(None)))
        == 0
    )


def test_seed_demo_refused_in_production(
    migrated_database_url: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    secret = tmp_path / "secret"
    secret.write_text("q9V3n0xR2m7LkT8pW4sY6zB1cD5fG0hJ", encoding="utf-8")
    code = run(
        ["seed-demo"],
        migrated_database_url,
        app_env="production",
        public_base_url="https://kitchen.example.net",
        allowed_hosts=["kitchen.example.net"],
        session_cookie_secure=True,
        session_secret_file=secret,
        database_url=None,
        database_url_file=_dsn_file(tmp_path, migrated_database_url),
    )
    assert code == 1
    assert "only available in development and test" in capsys.readouterr().err


def _dsn_file(tmp_path: Path, url: str) -> Path:
    path = tmp_path / "dsn"
    path.write_text(url, encoding="utf-8")
    return path


def test_purge_idempotency(
    migrated_database_url: str, db: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    import uuid as _uuid
    from datetime import UTC, datetime, timedelta

    from app.models import IdempotencyRecord
    from tests.helpers import make_account

    account = make_account(db, email="purge@example.test")
    now = datetime.now(UTC)
    for age in (31, 29):
        db.add(
            IdempotencyRecord(
                household_id=account.household.id,
                actor_user_id=account.user.id,
                operation="stock_in",
                key=_uuid.uuid4(),
                request_hash="x" * 64,
                response_status=201,
                response_json={},
                created_at=now - timedelta(days=age),
            )
        )
    db.commit()
    assert run(["purge-idempotency"], migrated_database_url) == 0
    assert "removed 1 " in capsys.readouterr().out
    assert run(["purge-idempotency", "--older-than-days", "7"], migrated_database_url) == 1
    assert "at least 30 days" in capsys.readouterr().err
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(IdempotencyRecord)) == 1

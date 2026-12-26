from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import ConfigError, Settings

STRONG_SECRET = "q9V3n0xR2m7LkT8pW4sY6zB1cD5fG0hJ"  # synthetic test value


def write(tmp_path: Path, name: str, content: str) -> Path:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def production(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "production",
        "public_base_url": "https://kitchen.example.net",
        "allowed_hosts": "kitchen.example.net",
        "session_secret_file": write(tmp_path, "session_secret", STRONG_SECRET),
        "postgres_password_file": write(tmp_path, "pg_password", "s3cr3t/with:chars@"),
        "session_cookie_secure": True,
    }
    values.update(overrides)
    return Settings.model_validate(values)


def test_valid_production_config(tmp_path: Path) -> None:
    settings = production(tmp_path)
    assert settings.allowed_hosts == ["kitchen.example.net"]


@pytest.mark.parametrize(
    ("overrides", "fragment"),
    [
        ({"session_cookie_secure": False}, "SESSION_COOKIE_SECURE"),
        ({"public_base_url": "http://kitchen.example.net"}, "https"),
        ({"allowed_hosts": "*"}, "ALLOWED_HOSTS"),
        ({"session_secret_file": None}, "SESSION_SECRET_FILE is required"),
        ({"database_url": "postgresql+psycopg://u:p@db/k"}, "DATABASE_URL_FILE"),
    ],
)
def test_production_rejects_unsafe_settings(
    tmp_path: Path, overrides: dict[str, object], fragment: str
) -> None:
    with pytest.raises(ValidationError, match=fragment):
        production(tmp_path, **overrides)


@pytest.mark.parametrize("secret", ["too-short", "change-me-change-me-change-me-change-me"])
def test_production_rejects_weak_session_secret(tmp_path: Path, secret: str) -> None:
    path = write(tmp_path, "weak", secret)
    with pytest.raises(ValidationError, match="random secret") as exc_info:
        production(tmp_path, session_secret_file=path)
    assert secret not in str(exc_info.value)


def test_production_rejects_missing_secret_file(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="cannot read secret file"):
        production(tmp_path, session_secret_file=tmp_path / "missing")


def test_development_allows_insecure_local_defaults() -> None:
    settings = Settings(app_env="development", session_cookie_secure=False)
    assert settings.public_base_url.scheme == "http"


def test_dsn_from_password_file_is_url_quoted(tmp_path: Path) -> None:
    settings = production(tmp_path, postgres_host="db", postgres_db="kitchen")
    assert settings.resolved_database_url() == (
        "postgresql+psycopg://kitchen:s3cr3t%2Fwith%3Achars%40@db:5432/kitchen"
    )


def test_dsn_from_file(tmp_path: Path) -> None:
    path = write(tmp_path, "dsn", "postgresql+psycopg://a:b@h/d\n")
    assert Settings(database_url_file=path).resolved_database_url() == (
        "postgresql+psycopg://a:b@h/d"
    )


def test_missing_database_config_is_explained() -> None:
    with pytest.raises(ConfigError, match="database not configured"):
        Settings().resolved_database_url()


def test_non_postgres_dsn_rejected() -> None:
    with pytest.raises(ConfigError, match="PostgreSQL"):
        Settings(database_url="sqlite:///kitchen.db").resolved_database_url()


def test_production_rejects_placeholder_db_password(tmp_path: Path) -> None:
    settings = production(tmp_path, postgres_password_file=write(tmp_path, "pw", "change-me"))
    with pytest.raises(ConfigError, match="placeholder"):
        settings.resolved_database_url()


def test_empty_heart_url_is_none() -> None:
    assert Settings(heart_home_url="").heart_home_url is None


def test_validation_errors_do_not_echo_environment_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:leaky-password@db/k")
    with pytest.raises(ValidationError) as exc_info:
        Settings()
    assert "leaky-password" not in str(exc_info.value)


def test_settings_load_from_compose_style_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mirror compose.yaml's environment exactly: values arrive as strings."""
    password = write(tmp_path, "pw", "pw")
    for name, value in {
        "APP_ENV": "development",
        "POSTGRES_HOST": "db",
        "POSTGRES_PASSWORD_FILE": str(password),
        "SESSION_COOKIE_SECURE": "false",
        "ALLOWED_HOSTS": "localhost, 127.0.0.1",
        "HEART_HOME_URL": "",
        "PUBLIC_BASE_URL": "http://localhost:8080",
    }.items():
        monkeypatch.setenv(name, value)
    settings = Settings()
    assert settings.allowed_hosts == ["localhost", "127.0.0.1"]
    assert settings.session_cookie_secure is False
    assert settings.heart_home_url is None
    assert settings.resolved_database_url() == "postgresql+psycopg://kitchen:pw@db:5432/kitchen"

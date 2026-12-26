"""Runtime configuration, validated once at startup.

Secrets are read from files (``*_FILE`` variables) so they never need to appear in
process arguments, image layers or ``docker compose config`` output.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote

from pydantic import Field, HttpUrl, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

AppEnv = Literal["development", "test", "production"]

PLACEHOLDER_MARKERS: tuple[str, ...] = ("change-me", "changeme", "placeholder", "example")
MIN_SECRET_BYTES = 32


class ConfigError(ValueError):
    """Raised when configuration is missing or unsafe; message never includes secret values."""


def read_secret_file(path: Path, name: str) -> str:
    try:
        value = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise ConfigError(f"{name}: cannot read secret file {path} ({exc.strerror})") from exc
    if not value:
        raise ConfigError(f"{name}: secret file {path} is empty")
    return value


def looks_like_placeholder(value: str) -> bool:
    lowered = value.lower()
    return any(marker in lowered for marker in PLACEHOLDER_MARKERS)


class Settings(BaseSettings):
    # hide_input_in_errors: validation errors must never echo env values (may be DSNs).
    model_config = SettingsConfigDict(
        extra="ignore", case_sensitive=False, hide_input_in_errors=True
    )

    app_env: AppEnv = "development"
    public_base_url: HttpUrl = HttpUrl("http://localhost:8080")
    app_log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Database: either a full DSN (DATABASE_URL / DATABASE_URL_FILE) or components
    # with the password in a file, which is what Compose uses.
    database_url: str | None = None
    database_url_file: Path | None = None
    postgres_host: str = "localhost"
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_db: str = "kitchen"
    postgres_user: str = "kitchen"
    postgres_password_file: Path | None = None
    db_connect_timeout_seconds: int = Field(default=3, ge=1, le=30)

    session_secret_file: Path | None = None
    session_cookie_secure: bool = True

    # NoDecode: env value is a comma-separated list, not JSON (split_hosts parses it).
    allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1"]
    )

    heart_home_url: HttpUrl | None = None

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def split_hosts(cls, value: object) -> object:
        if isinstance(value, str):
            return [h.strip() for h in value.split(",") if h.strip()]
        return value

    @field_validator("heart_home_url", mode="before")
    @classmethod
    def empty_url_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def validate_production(self) -> Settings:
        if self.app_env != "production":
            return self
        problems: list[str] = []
        if not self.session_cookie_secure:
            problems.append("SESSION_COOKIE_SECURE must be true in production")
        if self.public_base_url.scheme != "https":
            problems.append("PUBLIC_BASE_URL must use https in production")
        if "*" in self.allowed_hosts:
            problems.append("ALLOWED_HOSTS must not contain '*' in production")
        if self.session_secret_file is None:
            problems.append("SESSION_SECRET_FILE is required in production")
        else:
            try:
                secret = read_secret_file(self.session_secret_file, "SESSION_SECRET_FILE")
            except ConfigError as exc:
                problems.append(str(exc))
            else:
                if len(secret.encode()) < MIN_SECRET_BYTES or looks_like_placeholder(secret):
                    problems.append(
                        f"SESSION_SECRET_FILE must hold a random secret of at least "
                        f"{MIN_SECRET_BYTES} bytes (not a placeholder)"
                    )
        if self.database_url is not None:
            problems.append("use DATABASE_URL_FILE or POSTGRES_PASSWORD_FILE in production")
        if problems:
            raise ConfigError("invalid production configuration: " + "; ".join(problems))
        return self

    def resolved_database_url(self) -> str:
        """Return the SQLAlchemy DSN. Never log the return value."""
        if self.database_url:
            dsn = self.database_url
        elif self.database_url_file is not None:
            dsn = read_secret_file(self.database_url_file, "DATABASE_URL_FILE")
        elif self.postgres_password_file is not None:
            password = read_secret_file(self.postgres_password_file, "POSTGRES_PASSWORD_FILE")
            if self.app_env == "production" and looks_like_placeholder(password):
                raise ConfigError("POSTGRES_PASSWORD_FILE contains a placeholder value")
            dsn = (
                f"postgresql+psycopg://{quote(self.postgres_user, safe='')}:"
                f"{quote(password, safe='')}@{self.postgres_host}:{self.postgres_port}/"
                f"{quote(self.postgres_db, safe='')}"
            )
        else:
            raise ConfigError(
                "database not configured: set DATABASE_URL, DATABASE_URL_FILE or "
                "POSTGRES_PASSWORD_FILE (with POSTGRES_HOST/DB/USER)"
            )
        if not dsn.startswith("postgresql"):
            raise ConfigError("database DSN must be a PostgreSQL URL (postgresql+psycopg://...)")
        return dsn


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

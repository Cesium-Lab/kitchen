"""Runtime configuration, validated once at startup.

Secrets are read from files (``*_FILE`` variables) so they never need to appear in
process arguments, image layers or ``docker compose config`` output.
"""

from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote, urlsplit

from pydantic import Field, HttpUrl, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

AppEnv = Literal["development", "test", "production"]

PLACEHOLDER_MARKERS: tuple[str, ...] = ("change-me", "changeme", "placeholder", "example")
MIN_SECRET_BYTES = 32
DEV_SERVER_ORIGINS: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")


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


def origin_of(url: str) -> str:
    """scheme://host[:port] with default ports omitted, as browsers send in Origin."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ConfigError(f"not an http(s) origin: {url!r}")
    default_port = {"http": 80, "https": 443}[parts.scheme]
    port = f":{parts.port}" if parts.port and parts.port != default_port else ""
    return f"{parts.scheme}://{parts.hostname}{port}"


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
    # Sessions end after this much inactivity, and unconditionally after the absolute TTL.
    session_idle_days: int = Field(default=14, ge=1, le=90)
    session_absolute_days: int = Field(default=30, ge=1, le=365)

    # Login throttling (failures within the window). Counters are per API process.
    login_max_failures_per_account: int = Field(default=5, ge=1, le=100)
    login_max_failures_per_client: int = Field(default=20, ge=1, le=1000)
    login_failure_window_minutes: int = Field(default=15, ge=1, le=1440)

    # Origins allowed to send unsafe requests besides PUBLIC_BASE_URL's origin
    # (comma-separated). Development also trusts the Vite dev server.
    trusted_origins_extra: Annotated[list[str], NoDecode] = Field(default_factory=list)

    # NoDecode: env value is a comma-separated list, not JSON (split_hosts parses it).
    allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1"]
    )

    heart_home_url: HttpUrl | None = None

    # External barcode lookup (Open Food Facts). Off until the owner picks a contact for
    # the provider's User-Agent policy (DECISIONS D29).
    product_lookup_enabled: bool = False
    product_lookup_contact: str | None = None
    product_lookup_timeout_seconds: float = Field(default=3.0, gt=0, le=10)
    product_lookup_per_minute: int = Field(default=30, ge=1, le=600)

    @field_validator("allowed_hosts", "trusted_origins_extra", mode="before")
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
        self.trusted_origins()  # raises ConfigError on malformed TRUSTED_ORIGINS_EXTRA
        if self.product_lookup_enabled and not (self.product_lookup_contact or "").strip():
            raise ConfigError("PRODUCT_LOOKUP_ENABLED requires PRODUCT_LOOKUP_CONTACT")
        if self.app_env != "production":
            return self
        problems: list[str] = []
        if not self.session_cookie_secure:
            problems.append("SESSION_COOKIE_SECURE must be true in production")
        if self.public_base_url.scheme != "https":
            problems.append("PUBLIC_BASE_URL must use https in production")
        if any(not o.startswith("https://") for o in self.trusted_origins_extra):
            problems.append("TRUSTED_ORIGINS_EXTRA must only contain https origins in production")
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

    def trusted_origins(self) -> frozenset[str]:
        origins = {origin_of(str(self.public_base_url))}
        origins.update(origin_of(o) for o in self.trusted_origins_extra)
        if self.app_env == "development":
            origins.update(DEV_SERVER_ORIGINS)
        return frozenset(origins)

    def session_secret(self) -> bytes:
        """Key for deriving CSRF tokens. Outside production a missing file yields a
        per-process random key (tokens then change on restart; clients refetch them)."""
        if self.session_secret_file is not None:
            return read_secret_file(self.session_secret_file, "SESSION_SECRET_FILE").encode()
        if self.app_env == "production":  # unreachable: validate_production requires it
            raise ConfigError("SESSION_SECRET_FILE is required in production")
        return secrets.token_bytes(32)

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

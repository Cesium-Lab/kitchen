"""Argon2id password hashing via argon2-cffi (RFC 9106 low-memory defaults)."""

from __future__ import annotations

from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

MIN_PASSWORD_LENGTH = 1  # owner choice: no strength rules (DECISIONS D17)
MAX_PASSWORD_LENGTH = 1024

_hasher = PasswordHasher()


class PasswordPolicyError(ValueError):
    pass


def check_password_policy(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise PasswordPolicyError("password must not be empty")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise PasswordPolicyError(f"password must be at most {MAX_PASSWORD_LENGTH} characters")


def hash_password(password: str) -> str:
    check_password_policy(password)
    return _hasher.hash(password)


def rehash_password(password: str) -> str:
    """Re-hash an already-verified password with current parameters (no policy check,
    so existing accounts keep working if the policy tightens)."""
    return _hasher.hash(password)


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    return _hasher.hash("timing-equalisation-dummy-password")


def verify_password(stored_hash: str | None, password: str) -> tuple[bool, bool]:
    """Return ``(ok, needs_rehash)``.

    When there is no stored hash (unknown user, SSO-only user) a dummy hash is still
    verified so response timing does not reveal whether the account exists.
    """
    if len(password) > MAX_PASSWORD_LENGTH:
        return False, False
    target = stored_hash or _dummy_hash()
    try:
        _hasher.verify(target, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False, False
    if stored_hash is None:
        return False, False
    return True, _hasher.check_needs_rehash(stored_hash)

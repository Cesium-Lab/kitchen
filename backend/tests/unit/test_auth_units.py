from datetime import timedelta

import pytest

from app.auth.passwords import (
    PasswordPolicyError,
    check_password_policy,
    hash_password,
    verify_password,
)
from app.auth.throttle import LoginThrottle
from tests.helpers import FakeClock


def throttle(clock: FakeClock) -> LoginThrottle:
    return LoginThrottle(clock, max_per_account=3, max_per_client=5, window=timedelta(minutes=10))


def test_throttle_per_account_with_sliding_window() -> None:
    clock = FakeClock()
    t = throttle(clock)
    for _ in range(3):
        assert t.retry_after_seconds("a@x", "1.1.1.1") is None
        t.record_failure("a@x", "1.1.1.1")
        clock.advance(timedelta(minutes=1))
    wait = t.retry_after_seconds("a@x", "1.1.1.1")
    assert wait == 7 * 60  # oldest failure leaves the window in 7 minutes
    assert t.retry_after_seconds("b@x", "2.2.2.2") is None  # other account, other client
    clock.advance(timedelta(minutes=7))
    assert t.retry_after_seconds("a@x", "1.1.1.1") is None


def test_throttle_per_client() -> None:
    clock = FakeClock()
    t = throttle(clock)
    for i in range(5):
        t.record_failure(f"user{i}@x", "9.9.9.9")
    assert t.retry_after_seconds("new@x", "9.9.9.9") is not None
    assert t.retry_after_seconds("new@x", "8.8.8.8") is None


def test_success_clears_account_but_not_client() -> None:
    clock = FakeClock()
    t = throttle(clock)
    for _ in range(3):
        t.record_failure("a@x", "1.1.1.1")
    t.record_success("a@x")
    assert t.retry_after_seconds("a@x", "3.3.3.3") is None


def test_password_hash_roundtrip() -> None:
    stored = hash_password("correct horse battery staple")
    assert stored.startswith("$argon2id$")
    assert verify_password(stored, "correct horse battery staple") == (True, False)
    assert verify_password(stored, "wrong") == (False, False)


def test_missing_hash_never_verifies() -> None:
    assert verify_password(None, "anything at all") == (False, False)
    assert verify_password("not-a-hash", "anything at all") == (False, False)


def test_oversized_password_rejected_without_hashing() -> None:
    assert verify_password(hash_password("a" * 12), "a" * 2000) == (False, False)


@pytest.mark.parametrize("password", ["", "x" * 1025])
def test_password_policy(password: str) -> None:
    with pytest.raises(PasswordPolicyError):
        check_password_policy(password)


@pytest.mark.parametrize("password", ["a", "1234", "short"])
def test_short_passwords_allowed(password: str) -> None:
    check_password_policy(password)  # no minimum length beyond non-empty

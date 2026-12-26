"""Acceptance A12: expiry buckets against the household's local date, incl. DST."""

from datetime import UTC, date, datetime

import pytest

from app.services.expiry import classify, days_until, household_today


@pytest.mark.parametrize(
    ("expires_on", "bucket"),
    [
        (date(2026, 12, 25), "past"),
        (date(2026, 12, 26), "today"),
        (date(2026, 12, 27), "within_3_days"),
        (date(2026, 12, 29), "within_3_days"),
        (date(2026, 12, 30), "within_warning"),
        (date(2027, 1, 2), "within_warning"),  # today + 7
        (date(2027, 1, 3), "later"),
        (None, "unknown"),
    ],
)
def test_buckets(expires_on: date | None, bucket: str) -> None:
    assert classify(expires_on, date(2026, 12, 26), warning_days=7) == bucket


def test_warning_window_is_configurable() -> None:
    assert classify(date(2027, 1, 2), date(2026, 12, 26), warning_days=3) == "later"
    assert classify(date(2026, 12, 28), date(2026, 12, 26), warning_days=0) == "within_3_days"


def test_unknown_is_never_today() -> None:
    assert days_until(None, date(2026, 12, 26)) is None


def test_local_date_differs_from_utc() -> None:
    # 2026-12-27 03:00 UTC is still 26 Dec in Los Angeles (UTC-8) but 27 Dec in Berlin.
    now = datetime(2026, 12, 27, 3, 0, tzinfo=UTC)
    assert household_today(now, "America/Los_Angeles") == date(2026, 12, 26)
    assert household_today(now, "Europe/Berlin") == date(2026, 12, 27)
    assert household_today(now, "Pacific/Auckland") == date(2026, 12, 27)
    milk = date(2026, 12, 26)
    assert classify(milk, household_today(now, "America/Los_Angeles"), 7) == "today"
    assert classify(milk, household_today(now, "Europe/Berlin"), 7) == "past"


@pytest.mark.parametrize(
    ("now_utc", "expected"),
    [
        # US spring-forward 2027-03-14 02:00 local: 07:59 UTC is 23:59 PST on 13 March...
        (datetime(2027, 3, 14, 7, 59, tzinfo=UTC), date(2027, 3, 13)),
        # ...and 08:00 UTC is 00:00 PST on 14 March (clocks jump at 10:00 UTC).
        (datetime(2027, 3, 14, 8, 0, tzinfo=UTC), date(2027, 3, 14)),
        # After the jump local is PDT (UTC-7): 06:59 UTC on 15 March is 23:59 on 14 March.
        (datetime(2027, 3, 15, 6, 59, tzinfo=UTC), date(2027, 3, 14)),
        (datetime(2027, 3, 15, 7, 0, tzinfo=UTC), date(2027, 3, 15)),
        # Fall back 2027-11-07: midnight boundary shifts back to 08:00 UTC.
        (datetime(2027, 11, 7, 6, 59, tzinfo=UTC), date(2027, 11, 6)),
        (datetime(2027, 11, 8, 7, 59, tzinfo=UTC), date(2027, 11, 7)),
        (datetime(2027, 11, 8, 8, 0, tzinfo=UTC), date(2027, 11, 8)),
    ],
)
def test_dst_boundaries(now_utc: datetime, expected: date) -> None:
    assert household_today(now_utc, "America/Los_Angeles") == expected


def test_naive_now_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        household_today(datetime(2026, 12, 26, 12, 0), "UTC")

"""Expiry classification against the household's local calendar date (spec §3.3, A12).

Expiry dates are calendar dates. "Today" is the household's local date in its IANA
time zone, not the server's and not UTC. Unknown expiry is its own bucket and is never
replaced by a guessed date. These are planning aids, not food-safety statements.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

ExpiryBucket = Literal["past", "today", "within_3_days", "within_warning", "later", "unknown"]
SOON_DAYS = 3

# Sort order for "expiring first": most urgent first, unknown last.
BUCKET_ORDER: dict[ExpiryBucket, int] = {
    "past": 0,
    "today": 1,
    "within_3_days": 2,
    "within_warning": 3,
    "later": 4,
    "unknown": 5,
}


def household_today(now: datetime, timezone: str) -> date:
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    return now.astimezone(ZoneInfo(timezone)).date()


def classify(expires_on: date | None, today: date, warning_days: int) -> ExpiryBucket:
    if expires_on is None:
        return "unknown"
    if expires_on < today:
        return "past"
    if expires_on == today:
        return "today"
    if expires_on <= today + timedelta(days=SOON_DAYS):
        return "within_3_days"
    if expires_on <= today + timedelta(days=warning_days):
        return "within_warning"
    return "later"


def days_until(expires_on: date | None, today: date) -> int | None:
    return None if expires_on is None else (expires_on - today).days

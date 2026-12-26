"""GTIN validation and canonicalisation.

Canonical form is GTIN-14: digits only, left-padded with zeros. EAN-8, UPC-A (12),
EAN-13 and GTIN-14 inputs with a valid check digit all map to it, so the same item
scanned as UPC-A or EAN-13 matches one product. UPC-E expansion arrives with the
scanner (Checkpoint 3).
"""

from __future__ import annotations

import re

VALID_LENGTHS: frozenset[int] = frozenset({8, 12, 13, 14})
_SEPARATORS = re.compile(r"[\s-]")


def gtin_check_digit_valid(digits: str) -> bool:
    body, check = digits[:-1], int(digits[-1])
    # Weights alternate 3,1,... starting from the digit next to the check digit.
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return (10 - total % 10) % 10 == check


def normalize_gtin(raw: str) -> str:
    digits = _SEPARATORS.sub("", raw)
    if not digits.isascii() or not digits.isdigit():
        raise ValueError("barcode must contain only digits")
    if len(digits) not in VALID_LENGTHS:
        raise ValueError("barcode must be 8, 12, 13 or 14 digits (EAN-8, UPC-A, EAN-13, GTIN-14)")
    if not gtin_check_digit_valid(digits):
        raise ValueError("barcode check digit is invalid")
    return digits.zfill(14)

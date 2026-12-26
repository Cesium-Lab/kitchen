"""GTIN validation and canonicalisation.

Canonical form is GTIN-14: digits only, left-padded with zeros. EAN-8, UPC-A (12),
EAN-13 and GTIN-14 inputs with a valid check digit all map to it, so the same item
scanned as UPC-A or EAN-13 matches one product. UPC-E expansion arrives with the
scanner (Checkpoint 3).
"""

from __future__ import annotations

import re
from typing import Literal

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


ScanFormat = Literal["ean_13", "ean_8", "upc_a", "upc_e", "unknown"]


def expand_upce(code: str) -> str:
    """Expand an 8-digit UPC-E (number system + 6 digits + check) to 12-digit UPC-A."""
    if len(code) != 8 or not code.isascii() or not code.isdigit():
        raise ValueError("UPC-E must be 8 digits")
    ns, x, check = code[0], code[1:7], code[7]
    if ns not in "01":
        raise ValueError("UPC-E number system must be 0 or 1")
    last = x[5]
    if last in "012":
        body = f"{x[0]}{x[1]}{last}0000{x[2]}{x[3]}{x[4]}"
    elif last == "3":
        body = f"{x[0]}{x[1]}{x[2]}00000{x[3]}{x[4]}"
    elif last == "4":
        body = f"{x[0]}{x[1]}{x[2]}{x[3]}00000{x[4]}"
    else:
        body = f"{x[0]}{x[1]}{x[2]}{x[3]}{x[4]}0000{last}"
    return f"{ns}{body}{check}"


def normalize_scanned(raw: str, scan_format: ScanFormat | None = None) -> str:
    """Normalise a scanned or typed code. Eight digits are ambiguous (EAN-8 vs UPC-E),
    so UPC-E is expanded only when the scanner says so; typed codes are EAN-8."""
    digits = _SEPARATORS.sub("", raw)
    if scan_format == "upc_e":
        try:
            digits = expand_upce(digits)
        except ValueError as exc:
            raise ValueError(f"barcode {exc}") from exc
    return normalize_gtin(digits)

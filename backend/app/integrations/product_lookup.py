"""External product lookup (spec §6.4-§6.7). Open Food Facts adapter, off by default.

Only the barcode leaves the server: never household IDs, inventory or user details.
The origin is fixed (no user-supplied URLs), responses are size-limited and sanitised,
and every failure degrades to "unavailable" so manual entry always works.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

OFF_ORIGIN = "https://world.openfoodfacts.org"
OFF_FIELDS = "product_name,brands,quantity"
MAX_BODY_BYTES = 256 * 1024
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")

LookupStatus = Literal["found", "not_found", "unavailable"]


@dataclass(frozen=True)
class ProductCandidate:
    """Suggestions only: the user confirms or edits before anything is saved."""

    name: str
    brand: str | None
    quantity_text: str | None  # e.g. "500 g" as printed; never parsed into stock
    source: str
    source_ref: str

    def as_json(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "brand": self.brand,
            "quantity_text": self.quantity_text,
            "source": self.source,
            "source_ref": self.source_ref,
        }


@dataclass(frozen=True)
class LookupResult:
    status: LookupStatus
    candidate: ProductCandidate | None = None


class ProductLookup(Protocol):
    source: str

    def lookup(self, gtin14: str) -> LookupResult: ...


# (url, headers, timeout seconds) -> (HTTP status, body bytes). Injectable for tests.
Fetcher = Callable[[str, dict[str, str], float], tuple[int, bytes]]


def urllib_fetch(url: str, headers: dict[str, str], timeout: float) -> tuple[int, bytes]:
    request = urllib.request.Request(url, headers=headers, method="GET")  # noqa: S310 (fixed https origin)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            return int(response.status), response.read(MAX_BODY_BYTES + 1)
    except urllib.error.HTTPError as exc:
        return int(exc.code), b""


def _clean(value: object, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    text = _CONTROL.sub(" ", value).strip()
    return text[:limit] or None


class OpenFoodFactsLookup:
    source = "open_food_facts"

    def __init__(
        self, contact: str, version: str, timeout: float, fetch: Fetcher = urllib_fetch
    ) -> None:
        # Provider policy: identify the app and give a contact in the User-Agent.
        self._headers = {
            "User-Agent": f"CesiumKitchen/{version} ({contact})",
            "Accept": "application/json",
        }
        self._timeout = timeout
        self._fetch = fetch

    @staticmethod
    def provider_code(gtin14: str) -> str:
        """OFF keys products by EAN-13/UPC: GTIN-14 '0' + EAN-13 -> the EAN-13 (UPC-A
        becomes its 13-digit form), padded EAN-8 -> the 8 digits, true GTIN-14 as is."""
        if gtin14[0] != "0":
            return gtin14
        if gtin14.startswith("000000"):
            return gtin14[6:]
        return gtin14[1:]

    def url_for(self, gtin14: str) -> str:
        code = self.provider_code(gtin14)
        if not code.isdigit():  # defensive: only digits are ever interpolated
            raise ValueError("barcode must be digits")
        return f"{OFF_ORIGIN}/api/v2/product/{code}.json?fields={OFF_FIELDS}"

    def lookup(self, gtin14: str) -> LookupResult:
        try:
            status, body = self._fetch(self.url_for(gtin14), dict(self._headers), self._timeout)
        except (OSError, TimeoutError, ValueError):
            return LookupResult("unavailable")
        if status == 404:
            return LookupResult("not_found")
        if status != 200 or len(body) > MAX_BODY_BYTES:
            return LookupResult("unavailable")
        try:
            payload = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return LookupResult("unavailable")
        if not isinstance(payload, dict):
            return LookupResult("unavailable")
        product = payload.get("product")
        if payload.get("status") != 1 or not isinstance(product, dict):
            return LookupResult("not_found")
        name = _clean(product.get("product_name"), 120)
        if name is None:
            return LookupResult("not_found")  # metadata too poor to be useful
        brands = _clean(product.get("brands"), 200)
        return LookupResult(
            "found",
            ProductCandidate(
                name=name,
                brand=brands.split(",")[0].strip()[:120] if brands else None,
                quantity_text=_clean(product.get("quantity"), 40),
                source=self.source,
                source_ref=gtin14,
            ),
        )


class DisabledLookup:
    """Used when PRODUCT_LOOKUP_ENABLED is false (the default; DECISIONS D29)."""

    source = "disabled"

    def lookup(self, gtin14: str) -> LookupResult:
        return LookupResult("unavailable")

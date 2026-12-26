"""Open Food Facts adapter, fully mocked: no network in tests (spec §6, A11)."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.integrations.product_lookup import MAX_BODY_BYTES, OpenFoodFactsLookup

UPCA_GTIN = "00036000291452"


class FakeFetch:
    def __init__(
        self, status: int = 200, body: object = None, raises: BaseException | None = None
    ) -> None:
        self.status = status
        self.body = body
        self.raises = raises
        self.calls: list[tuple[str, dict[str, str], float]] = []

    def __call__(self, url: str, headers: dict[str, str], timeout: float) -> tuple[int, bytes]:
        self.calls.append((url, headers, timeout))
        if self.raises:
            raise self.raises
        if isinstance(self.body, bytes):
            return self.status, self.body
        return self.status, json.dumps(self.body).encode()


def adapter(fetch: FakeFetch) -> OpenFoodFactsLookup:
    return OpenFoodFactsLookup(
        contact="kitchen-test@example.test", version="0.2.0", timeout=2.5, fetch=fetch
    )


def test_request_contains_only_the_barcode_and_identifies_the_app() -> None:
    fetch = FakeFetch(body={"status": 1, "product": {"product_name": "Oats"}})
    adapter(fetch).lookup(UPCA_GTIN)
    [(url, headers, timeout)] = fetch.calls
    assert (
        url
        == "https://world.openfoodfacts.org/api/v2/product/0036000291452.json?fields=product_name,brands,quantity"
    )
    assert headers["User-Agent"] == "CesiumKitchen/0.2.0 (kitchen-test@example.test)"
    assert timeout == 2.5
    assert "household" not in url


@pytest.mark.parametrize(
    ("gtin", "code"),
    [
        ("00036000291452", "0036000291452"),
        ("00000096385074", "96385074"),
        ("10036000291459", "10036000291459"),
    ],
)
def test_provider_code_mapping(gtin: str, code: str) -> None:
    assert OpenFoodFactsLookup.provider_code(gtin) == code


def test_found_is_sanitised_suggestion() -> None:
    fetch = FakeFetch(
        body={
            "status": 1,
            "product": {
                "product_name": "  Rolled\x00 oats\n",
                "brands": "Acme, Other",
                "quantity": "500 g",
                "nutriments": {"x": 1},
            },
        }
    )
    result = adapter(fetch).lookup(UPCA_GTIN)
    assert result.status == "found"
    assert result.candidate is not None
    assert result.candidate.name == "Rolled  oats"
    assert result.candidate.brand == "Acme"
    assert result.candidate.quantity_text == "500 g"
    assert result.candidate.source_ref == UPCA_GTIN


@pytest.mark.parametrize(
    ("fetch", "status"),
    [
        (FakeFetch(body={"status": 0, "status_verbose": "product not found"}), "not_found"),
        (FakeFetch(status=404, body=b""), "not_found"),
        (FakeFetch(body={"status": 1, "product": {"product_name": ""}}), "not_found"),  # too poor
        (FakeFetch(status=503, body=b""), "unavailable"),
        (FakeFetch(raises=TimeoutError()), "unavailable"),
        (FakeFetch(raises=OSError("network down")), "unavailable"),
        (FakeFetch(body=b"<html>not json"), "unavailable"),
        (FakeFetch(body=["unexpected", "shape"]), "unavailable"),
        (FakeFetch(body=b"x" * (MAX_BODY_BYTES + 1)), "unavailable"),
    ],
)
def test_failures_degrade(fetch: FakeFetch, status: str) -> None:
    assert adapter(fetch).lookup(UPCA_GTIN).status == status


def test_enabling_lookup_requires_contact() -> None:
    with pytest.raises(ValidationError, match="PRODUCT_LOOKUP_CONTACT"):
        Settings(product_lookup_enabled=True)
    assert Settings().product_lookup_enabled is False  # off by default (DECISIONS D29)

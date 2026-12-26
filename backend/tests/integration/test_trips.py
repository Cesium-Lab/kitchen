"""Checkpoint 6: shopping trips (receipts) with edits and receipt photos (D41, D46)."""

from __future__ import annotations

import io
import uuid
from typing import Any

import pytest
from httpx2 import Response
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PurchaseLine, PurchaseReceiptImage
from tests.helpers import Api, make_account


def photo(size: tuple[int, int] = (300, 1200), fmt: str = "PNG") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, (240, 240, 230)).save(out, format=fmt)
    return out.getvalue()


class Trips:
    def __init__(self, api: Api, db: Session) -> None:
        account = make_account(db, email="trips@example.test")
        api.login(account.email)
        self.api = api
        self.base = f"/households/{account.household.id}"
        self.fridge = api.post(
            f"{self.base}/locations", {"name": "Fridge", "kind": "fridge"}
        ).json()["id"]
        self.eggs = api.post(f"{self.base}/products", {"name": "Eggs", "base_unit": "each"}).json()[
            "id"
        ]
        self.list_id = api.get(f"{self.base}/shopping-lists").json()["items"][0]["id"]

    def trip(self, merchant: str | None = "Corner shop", price: str = "4.99") -> dict[str, Any]:
        lbase = f"{self.base}/shopping-lists/{self.list_id}"
        item = self.api.post(f"{lbase}/items", {"product_id": self.eggs}).json()
        towels = self.api.post(f"{lbase}/items", {"label": "Towels"}).json()
        response = self.api.post(
            f"{lbase}/checkout",
            {
                "merchant": merchant,
                "purchased_at": "2026-12-26T12:00:00Z",
                "lines": [
                    {
                        "shopping_item_id": item["id"],
                        "expected_version": 1,
                        "location_id": self.fridge,
                        "quantity": "12",
                        "unit": "each",
                        "purchase_total": price,
                    },
                    {"shopping_item_id": towels["id"], "expected_version": 1, "stock": False},
                ],
            },
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        assert response.status_code == 200, response.text
        trip: dict[str, Any] = self.api.get(
            f"{self.base}/purchases/{response.json()['receipt_id']}"
        ).json()
        return trip

    def upload(self, trip_id: str, data: bytes, base: str | None = None) -> Response:
        return self.api.client.post(
            f"/api/v1{base or self.base}/purchases/{trip_id}/images",
            files={"file": ("receipt.png", data, "image/png")},
            headers={"Origin": "http://localhost:8080", "X-CSRF-Token": self.api.csrf or ""},
        )


@pytest.fixture
def t(api: Api, db: Session) -> Trips:
    return Trips(api, db)


def test_trip_detail(t: Trips) -> None:
    trip = t.trip()
    assert trip["merchant"] == "Corner shop"
    assert trip["occurred_at"] == "2026-12-26T12:00:00Z"
    assert (trip["line_count"], trip["priced_line_count"]) == (2, 1)
    assert trip["recorded_total"] == "4.99"
    assert sorted(line["label"] for line in trip["lines"]) == ["Eggs", "Towels"]
    assert trip["images"] == []
    assert t.api.get(f"{t.base}/purchases/{uuid.uuid4()}").status_code == 404


def test_edit_store_and_date_moves_purchase_lines(t: Trips, db: Session) -> None:
    trip = t.trip()
    renamed = t.api.patch(f"{t.base}/purchases/{trip['id']}", {"merchant": "  Big Market "})
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["merchant"] == "Big Market"
    redated = t.api.patch(
        f"{t.base}/purchases/{trip['id']}", {"occurred_at": "2026-12-20T09:00:00Z"}
    )
    assert redated.json()["occurred_at"] == "2026-12-20T09:00:00Z"
    assert redated.json()["merchant"] == "Big Market"  # unchanged when omitted
    db.expire_all()
    dates = {line.occurred_at.isoformat() for line in db.scalars(select(PurchaseLine))}
    assert dates == {"2026-12-20T09:00:00+00:00"}
    cleared = t.api.patch(f"{t.base}/purchases/{trip['id']}", {"merchant": None}).json()
    assert cleared["merchant"] is None
    future = t.api.patch(
        f"{t.base}/purchases/{trip['id']}", {"occurred_at": "2030-01-01T00:00:00Z"}
    )
    assert future.status_code == 422
    missing = t.api.patch(f"{t.base}/purchases/{trip['id']}", {"occurred_at": None})
    assert missing.status_code == 422


def test_receipt_photo_lifecycle(t: Trips, db: Session) -> None:
    trip = t.trip()
    uploaded = t.upload(trip["id"], photo((1000, 4000)))
    assert uploaded.status_code == 201, uploaded.text
    image = uploaded.json()
    assert image["url"] == f"/api/v1{t.base}/purchase-images/{image['id']}"
    assert (image["width"], image["height"]) == (600, 2400)  # long receipts keep 2400 px
    got = t.api.client.get(image["url"])
    assert got.status_code == 200
    assert got.headers["content-type"] == "image/jpeg"
    assert got.headers["content-security-policy"] == "default-src 'none'"
    assert got.content.startswith(b"\xff\xd8")
    detail = t.api.get(f"{t.base}/purchases/{trip['id']}").json()
    assert [i["id"] for i in detail["images"]] == [image["id"]]
    listed = t.api.get(f"{t.base}/purchases").json()["items"][0]
    assert len(listed["images"]) == 1
    deleted = t.api.delete(f"{t.base}/purchases/{trip['id']}/images/{image['id']}")
    assert deleted.status_code == 204
    assert t.api.client.get(image["url"]).status_code == 404
    db.expire_all()
    assert db.scalars(select(PurchaseReceiptImage)).all() == []


def test_receipt_photo_limits(t: Trips) -> None:
    trip = t.trip()
    bad = t.upload(trip["id"], b"not an image")
    assert bad.status_code == 422
    for _ in range(6):
        assert t.upload(trip["id"], photo((100, 300))).status_code == 201
    seventh = t.upload(trip["id"], photo((100, 300)))
    assert seventh.status_code == 409
    assert t.upload(str(uuid.uuid4()), photo()).status_code == 404


def test_receipt_photos_are_household_only(t: Trips, api: Api, db: Session) -> None:
    trip = t.trip()
    image = t.upload(trip["id"], photo()).json()
    api.post("/auth/logout")
    assert api.client.get(image["url"]).status_code == 401
    other = make_account(db, email="neighbour@example.test")
    api.login(other.email)
    own = f"/households/{other.household.id}"
    assert api.client.get(image["url"]).status_code == 404  # not a member of that household
    assert api.client.get(f"/api/v1{own}/purchase-images/{image['id']}").status_code == 404
    assert api.get(f"{own}/purchases/{trip['id']}").status_code == 404
    assert api.patch(f"{own}/purchases/{trip['id']}", {"merchant": "x"}).status_code == 404
    assert t.upload(trip["id"], photo(), base=own).status_code == 404
    assert api.delete(f"{own}/purchases/{trip['id']}/images/{image['id']}").status_code == 404
    assert api.get(f"{own}/purchases").json()["items"] == []

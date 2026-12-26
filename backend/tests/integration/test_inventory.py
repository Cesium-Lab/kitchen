"""Inventory acceptance tests A03-A10, A26 and A27 (inventory parts)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import pytest
from httpx2 import Response
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.models import InventoryBatch, PurchaseLine, StockEvent
from tests.helpers import Api, FakeClock, make_account


@dataclass
class Kitchen:
    api: Api
    base: str
    fridge: str
    pantry: str
    flour: str  # base unit g, package 1000 g "bag"
    eggs: str  # base unit each
    milk: str  # base unit ml

    def stock(self, product: str | None = None, **body: Any) -> Response:
        payload = {"product_id": product or self.flour, "location_id": self.pantry} | body
        if payload.get("quantity_mode", "measured") == "measured":
            payload.setdefault("quantity", "1.5")
            payload.setdefault("unit", "kg")
        return self.api.post(f"{self.base}/batches", payload, headers=key())

    def act(self, batch_id: str, action: str, idem: str | None = None, **body: Any) -> Response:
        return self.api.post(f"{self.base}/batches/{batch_id}/{action}", body, headers=key(idem))

    def batch(self, batch_id: str) -> dict[str, Any]:
        response = self.api.get(f"{self.base}/batches/{batch_id}")
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()
        return result

    def events(self, **params: Any) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = self.api.get(f"{self.base}/events", **params).json()["items"]
        return items


def key(value: str | None = None) -> dict[str, str]:
    return {"Idempotency-Key": value or str(uuid.uuid4())}


@pytest.fixture
def k(api: Api, db: Session) -> Kitchen:
    account = make_account(db, email="cook@example.test")
    api.login(account.email)
    base = f"/households/{account.household.id}"

    def make(path: str, body: dict[str, Any]) -> str:
        response = api.post(f"{base}{path}", body)
        assert response.status_code == 201, response.text
        result: str = response.json()["id"]
        return result

    fridge = make("/locations", {"name": "Fridge", "kind": "fridge"})
    pantry = make("/locations", {"name": "Pantry", "kind": "pantry"})
    flour = make(
        "/products",
        {
            "name": "Flour",
            "base_unit": "g",
            "package_quantity": "1",
            "package_unit": "kg",
            "package_label": "bag",
        },
    )
    eggs = make("/products", {"name": "Eggs", "base_unit": "each"})
    milk = make("/products", {"name": "Milk", "base_unit": "ml"})
    return Kitchen(api, base, fridge, pantry, flour, eggs, milk)


def first_batch(response: Response) -> dict[str, Any]:
    assert response.status_code == 201, response.text
    batch: dict[str, Any] = response.json()["batches"][0]
    return batch


# ---- A04: stock-in and conversion ---------------------------------------------------


def test_stock_in_converts_to_base_unit(k: Kitchen) -> None:
    response = k.stock(expires_on="2027-01-02", purchase_total="7.49")
    body = response.json()
    batch = first_batch(response)
    assert batch["quantity_remaining"] == "1500.000000"
    assert batch["unit"] == "g"
    assert batch["version"] == 1
    assert batch["quantity_estimated"] is True
    assert batch["status"] == "active"
    assert len(body["event_ids"]) == 1
    [event] = k.events(batch_id=batch["id"])
    assert event["event_type"] == "stock_in"
    assert event["delta"] == "1500.000000"
    assert event["previous_quantity"] == "0.000000"


@pytest.mark.parametrize(
    ("body", "status", "fragment"),
    [
        ({"quantity": "-1"}, 422, "quantity"),
        ({"quantity": "0"}, 422, "greater than zero"),
        ({"quantity": "1.1234567"}, 422, "decimal places"),
        ({"quantity": "1000000000000"}, 422, "too large"),
        ({"quantity": 1.5}, 422, "quantity"),  # JSON numbers are refused: decimal strings only
        ({"unit": "ml"}, 422, "convert explicitly"),
        ({"unit": "cup"}, 422, "convert explicitly"),
        ({"unit": "pinch"}, 422, "unit"),
        ({"quantity": "1000000000", "unit": "kg"}, 422, "too large"),  # 10^12 g overflows
        ({"purchase_total": "5", "purchase_currency": "EUR"}, 422, "household currency"),
        ({"kind": "adjustment", "purchase_total": "5"}, 422, "only purchases"),
    ],
)
def test_stock_in_rejects_bad_input(
    k: Kitchen, body: dict[str, Any], status: int, fragment: str
) -> None:
    response = k.stock(**body)
    assert response.status_code == status, response.text
    assert fragment in response.text
    assert k.api.get(f"{k.base}/inventory").json()["items"] == []


def test_us_volume_measures(k: Kitchen) -> None:
    batch = first_batch(k.stock(k.milk, quantity="2", unit="cup"))
    assert batch["quantity_remaining"] == "473.176473"


def test_stock_in_into_archived_or_foreign_location(k: Kitchen, db: Session) -> None:
    other = make_account(db, email="other@example.test")
    foreign = db.execute(
        text(
            "INSERT INTO locations (household_id, name, kind) "
            "VALUES (:h, 'X', 'other') RETURNING id"
        ),
        {"h": other.household.id},
    ).scalar_one()
    db.commit()
    assert k.stock(location_id=str(foreign)).status_code == 404
    k.api.delete(f"{k.base}/locations/{k.fridge}")
    archived = k.stock(location_id=k.fridge)
    assert archived.status_code == 422
    assert "archived" in archived.text


# ---- A03 / A26: one row per product, packages underneath ------------------------------


def test_one_row_per_product_with_packages(k: Kitchen) -> None:
    # A26: opened half bag (May) + unopened bag (December) of a product with a 1 kg size.
    may = first_batch(k.stock(quantity="500", unit="g", expires_on="2027-05-01"))
    dec = first_batch(k.stock(quantity="1", unit="kg", expires_on="2027-12-01"))
    first_batch(k.stock(k.eggs, quantity="12", unit="each"))
    rows = k.api.get(f"{k.base}/inventory", sort="name").json()["items"]
    assert [r["product"]["name"] for r in rows] == ["Eggs", "Flour"]
    flour = rows[1]
    assert flour["package_count"] == 2
    assert flour["measured_total"] == "1500.000000"
    assert flour["approx_packages"] == "1.5"  # "about 1½ bags"
    assert flour["product"]["package_label"] == "bag"
    assert flour["any_estimated"] is True
    # Packages listed earliest expiry first (FEFO): the May bag is suggested first.
    assert [p["id"] for p in flour["packages"]] == [may["id"], dec["id"]]
    assert flour["earliest_expiry"] == "2027-05-01"
    # A new stock-in adds a third package to the same row.
    first_batch(k.stock(quantity="250", unit="g"))
    flour = next(
        r for r in k.api.get(f"{k.base}/inventory").json()["items"] if r["product"]["id"] == k.flour
    )
    assert flour["package_count"] == 3
    assert flour["approx_packages"] == "1.75"
    # Without a package size the row shows base-unit totals only.
    eggs = rows[0]
    assert eggs["approx_packages"] is None
    assert eggs["measured_total"] == "12.000000"


def test_package_count_creates_one_batch_per_package(k: Kitchen, db: Session) -> None:
    response = k.stock(
        quantity="1", unit="kg", package_count=3, purchase_total="10.00", expires_on="2027-06-01"
    )
    batches = response.json()["batches"]
    assert len(batches) == 3
    assert {b["quantity_remaining"] for b in batches} == {"1000.000000"}
    totals = sorted(
        t for t in db.scalars(select(PurchaseLine.recorded_total)).all() if t is not None
    )
    assert totals == [Decimal("3.33"), Decimal("3.33"), Decimal("3.34")]  # exact sum 10.00
    groups = {e["related_event_group"] for e in k.events(product_id=k.flour)}
    assert len(groups) == 1
    assert None not in groups


def test_purchase_without_price_and_non_purchase_kinds(k: Kitchen, db: Session) -> None:
    first_batch(k.stock())
    first_batch(k.stock(kind="initial_stock"))
    lines = db.scalars(select(PurchaseLine)).all()
    assert len(lines) == 1  # initial stock is not a purchase
    assert lines[0].recorded_total is None
    assert lines[0].currency is None


def test_inventory_sort_orders(k: Kitchen, clock: FakeClock) -> None:
    from datetime import timedelta

    first_batch(k.stock(k.eggs, quantity="6", unit="each"))
    clock.advance(timedelta(minutes=1))
    first_batch(k.stock(quantity="1", unit="kg", package_count=3))
    clock.advance(timedelta(minutes=1))
    first_batch(k.stock(k.milk, quantity="1", unit="l"))

    def names(sort: str) -> list[str]:
        items = k.api.get(f"{k.base}/inventory", sort=sort).json()["items"]
        return [r["product"]["name"] for r in items]

    assert names("name") == ["Eggs", "Flour", "Milk"]
    assert names("name_desc") == ["Milk", "Flour", "Eggs"]
    assert names("packages") == ["Flour", "Eggs", "Milk"]
    assert k.api.get(f"{k.base}/inventory", sort="bogus").status_code == 422


def test_inventory_category_filter_any_of(k: Kitchen) -> None:
    dairy = k.api.post(f"{k.base}/categories", {"name": "Dairy"}).json()["id"]
    baking = k.api.post(f"{k.base}/categories", {"name": "Baking"}).json()["id"]
    k.api.patch(f"{k.base}/products/{k.milk}", {"category_id": dairy})
    k.api.patch(f"{k.base}/products/{k.flour}", {"category_id": baking})
    for product in (k.milk, k.flour, k.eggs):
        unit = (
            {"quantity": "1", "unit": "each"}
            if product == k.eggs
            else {"quantity": "1", "unit": "l" if product == k.milk else "kg"}
        )
        first_batch(k.stock(product, **unit))

    def names(**params: Any) -> list[str]:
        return sorted(
            r["product"]["name"] for r in k.api.get(f"{k.base}/inventory", **params).json()["items"]
        )

    assert names(category_id=[dairy]) == ["Milk"]
    assert names(category_id=[dairy, baking]) == ["Flour", "Milk"]


def test_inventory_filters(k: Kitchen) -> None:
    first_batch(k.stock(expires_on="2026-12-24"))  # past (fake clock: 2026-12-26)
    first_batch(
        k.stock(k.eggs, quantity="6", unit="each", location_id=k.fridge, expires_on="2026-12-28")
    )
    first_batch(k.stock(k.milk, quantity="1", unit="l", location_id=k.fridge))

    def names(**params: Any) -> list[str]:
        return [
            r["product"]["name"] for r in k.api.get(f"{k.base}/inventory", **params).json()["items"]
        ]

    assert names() == ["Flour", "Eggs", "Milk"]  # most urgent first, unknown expiry last
    assert names(location_id=k.fridge) == ["Eggs", "Milk"]
    assert names(location_id=[k.fridge, k.pantry]) == ["Flour", "Eggs", "Milk"]  # any of
    assert names(expiry=["past", "today", "within_3_days"]) == ["Flour", "Eggs"]
    assert names(expiry=["unknown"]) == ["Milk"]
    assert names(search="mil") == ["Milk"]
    page = k.api.get(f"{k.base}/inventory", limit=2).json()
    assert len(page["items"]) == 2
    assert page["today"] == "2026-12-26"
    rest = k.api.get(f"{k.base}/inventory", limit=2, cursor=page["next_cursor"]).json()
    assert [r["product"]["name"] for r in rest["items"]] == ["Milk"]
    assert rest["next_cursor"] is None


# ---- A05: consume -------------------------------------------------------------------


def test_consume_and_close(k: Kitchen) -> None:
    batch = first_batch(k.stock())
    used = k.act(batch["id"], "consume", quantity="250", unit="g", expected_version=1)
    assert used.status_code == 200, used.text
    assert used.json()["batch"]["quantity_remaining"] == "1250.000000"
    assert used.json()["batch"]["version"] == 2
    consume_events = k.events(batch_id=batch["id"], event_type=["consume"])
    assert len(consume_events) == 1
    assert consume_events[0]["delta"] == "-250.000000"

    over = k.act(batch["id"], "consume", quantity="2", unit="kg", expected_version=2)
    assert over.status_code == 409
    assert over.json()["error"]["code"] == "INSUFFICIENT_STOCK"
    assert over.json()["error"]["details"]["available"] == "1250.000000"

    rest = k.act(batch["id"], "consume", all_remaining=True, expected_version=2)
    assert rest.json()["batch"]["status"] == "depleted"
    assert rest.json()["batch"]["quantity_remaining"] == "0.000000"
    assert k.api.get(f"{k.base}/inventory").json()["items"] == []  # zero stock is history
    again = k.act(batch["id"], "consume", quantity="1", unit="g", expected_version=3)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "BATCH_NOT_ACTIVE"


def test_stale_version_rejected(k: Kitchen) -> None:
    batch = first_batch(k.stock())
    k.act(batch["id"], "consume", quantity="1", unit="g", expected_version=1)
    stale = k.act(batch["id"], "consume", quantity="1", unit="g", expected_version=1)
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "STALE_BATCH_VERSION"
    assert stale.json()["error"]["details"] == {"current_version": 2}


@pytest.mark.parametrize(
    "body",
    [
        {"expected_version": 1},
        {"expected_version": 1, "quantity": "1", "unit": "g", "all_remaining": True},
        {"expected_version": 1, "quantity": "1"},
        {"expected_version": 0, "all_remaining": True},
    ],
)
def test_consume_validation(k: Kitchen, body: dict[str, Any]) -> None:
    batch = first_batch(k.stock())
    assert k.act(batch["id"], "consume", **body).status_code == 422


def test_idempotency_key_required(k: Kitchen) -> None:
    batch = first_batch(k.stock())
    missing = k.api.post(
        f"{k.base}/batches/{batch['id']}/consume", {"expected_version": 1, "all_remaining": True}
    )
    assert missing.status_code == 422
    bad = k.api.post(
        f"{k.base}/batches/{batch['id']}/consume",
        {"expected_version": 1, "all_remaining": True},
        headers={"Idempotency-Key": "not-a-uuid"},
    )
    assert bad.status_code == 422


# ---- A07: idempotent retries ----------------------------------------------------------


def test_retry_returns_original_response(k: Kitchen, db: Session) -> None:
    idem = str(uuid.uuid4())
    body = {"product_id": k.flour, "location_id": k.pantry, "quantity": "1", "unit": "kg"}
    first = k.api.post(f"{k.base}/batches", body, headers=key(idem))
    second = k.api.post(f"{k.base}/batches", body, headers=key(idem))
    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert second.headers.get("idempotent-replayed") == "true"
    assert db.scalar(select(func.count()).select_from(InventoryBatch)) == 1

    batch_id = first.json()["batches"][0]["id"]
    c1 = k.act(batch_id, "consume", idem=idem, quantity="100", unit="g", expected_version=1)
    c2 = k.act(batch_id, "consume", idem=idem, quantity="100", unit="g", expected_version=1)
    assert c1.json() == c2.json()  # same key, different operation: independent scopes
    assert k.batch(batch_id)["quantity_remaining"] == "900.000000"


def test_same_key_different_body_conflicts(k: Kitchen) -> None:
    idem = str(uuid.uuid4())
    assert k.stock(**{}).status_code == 201
    first = k.api.post(
        f"{k.base}/batches",
        {"product_id": k.flour, "location_id": k.pantry, "quantity": "1", "unit": "kg"},
        headers=key(idem),
    )
    assert first.status_code == 201
    other = k.api.post(
        f"{k.base}/batches",
        {"product_id": k.flour, "location_id": k.pantry, "quantity": "2", "unit": "kg"},
        headers=key(idem),
    )
    assert other.status_code == 409
    assert other.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


def test_failed_request_does_not_consume_key(k: Kitchen) -> None:
    batch = first_batch(k.stock())
    idem = str(uuid.uuid4())
    stale = k.act(batch["id"], "consume", idem=idem, quantity="1", unit="g", expected_version=9)
    assert stale.status_code == 409
    # The claim rolled back with the failure, so the same key works for the corrected retry.
    ok = k.act(batch["id"], "consume", idem=idem, quantity="1", unit="g", expected_version=1)
    assert ok.status_code == 200


def test_keys_are_scoped_per_user(k: Kitchen, db: Session, api: Api) -> None:
    """Another member reusing the same key is a different request, not a replay."""
    from app.models import Household
    from tests.helpers import Api as ApiCls

    household = db.scalar(select(Household))
    assert household is not None
    member = make_account(db, email="member2@example.test", role="member", household=household)
    other = ApiCls(api.client.__class__(api.client.app, base_url="http://localhost"))
    other.login(member.email)
    idem = str(uuid.uuid4())
    body = {"product_id": k.flour, "location_id": k.pantry, "quantity": "1", "unit": "kg"}
    assert k.api.post(f"{k.base}/batches", body, headers=key(idem)).status_code == 201
    assert other.post(f"{k.base}/batches", body, headers=key(idem)).status_code == 201
    assert db.scalar(select(func.count()).select_from(InventoryBatch)) == 2


# ---- A08: move ----------------------------------------------------------------------


def test_partial_move_keeps_total_and_provenance(k: Kitchen, db: Session) -> None:
    source = first_batch(
        k.stock(expires_on="2027-02-01", purchase_total="4.00", opened_at="2026-12-20T10:00:00Z")
    )
    moved = k.act(
        source["id"],
        "move",
        quantity="500",
        unit="g",
        destination_location_id=k.fridge,
        expected_version=1,
    )
    assert moved.status_code == 200, moved.text
    src, dst = moved.json()["source"], moved.json()["destination"]
    assert src["quantity_remaining"] == "1000.000000"
    assert src["status"] == "active"
    assert dst["quantity_remaining"] == "500.000000"
    assert dst["location_id"] == k.fridge
    for field in ("expires_on", "purchased_at", "opened_at", "quantity_mode", "quantity_estimated"):
        assert dst[field] == src[field]
    assert dst["origin_batch_id"] == source["id"]
    row = k.api.get(f"{k.base}/inventory").json()["items"][0]
    assert row["measured_total"] == "1500.000000"  # total unchanged
    move_events = k.events(event_type=["move_out", "move_in"])
    assert {e["event_type"] for e in move_events} == {"move_out", "move_in"}
    assert len({e["related_event_group"] for e in move_events}) == 1
    assert sum(Decimal(e["delta"]) for e in move_events) == 0
    # No duplicate spend: still exactly one purchase line, on the original package.
    lines = db.scalars(select(PurchaseLine)).all()
    assert len(lines) == 1
    assert str(lines[0].batch_id) == source["id"]


def test_full_move_closes_source(k: Kitchen) -> None:
    source = first_batch(k.stock())
    moved = k.act(
        source["id"],
        "move",
        all_remaining=True,
        destination_location_id=k.fridge,
        expected_version=1,
    ).json()
    assert moved["source"]["status"] == "closed"
    assert moved["source"]["quantity_remaining"] == "0.000000"
    assert moved["destination"]["quantity_remaining"] == "1500.000000"
    same = k.act(
        moved["destination"]["id"],
        "move",
        all_remaining=True,
        destination_location_id=k.fridge,
        expected_version=1,
    )
    assert same.status_code == 422


# ---- A09: unknown quantity ----------------------------------------------------------


def test_unknown_quantity_lifecycle(k: Kitchen) -> None:
    batch = first_batch(k.stock(quantity_mode="unknown"))
    assert batch["quantity_remaining"] is None
    assert batch["quantity_estimated"] is False
    row = k.api.get(f"{k.base}/inventory").json()["items"][0]
    assert row["measured_total"] is None  # no fake quantity
    assert row["unknown_package_count"] == 1
    assert row["approx_packages"] is None

    partial = k.act(batch["id"], "consume", quantity="100", unit="g", expected_version=1)
    assert partial.status_code == 422
    split = k.act(
        batch["id"],
        "move",
        quantity="1",
        unit="g",
        destination_location_id=k.fridge,
        expected_version=1,
    )
    assert split.status_code == 422
    assert (
        k.act(
            batch["id"], "correct", target_quantity="5", unit="g", reason="x", expected_version=1
        ).status_code
        == 422
    )

    moved = k.act(
        batch["id"],
        "move",
        all_remaining=True,
        destination_location_id=k.fridge,
        expected_version=1,
    ).json()
    assert moved["source"]["status"] == "closed"
    assert moved["destination"]["quantity_mode"] == "unknown"
    events = k.events(event_type=["move_out", "move_in"])
    assert all(e["delta"] is None for e in events)

    discarded = k.act(
        moved["destination"]["id"],
        "discard",
        close_unknown=True,
        reason="spoiled",
        expected_version=1,
    ).json()
    assert discarded["batch"]["status"] == "discarded"
    [close] = k.events(event_type=["unknown_close"])
    assert close["reason"] == "discarded: spoiled"
    assert close["delta"] is None


def test_close_unknown_rejected_for_measured(k: Kitchen) -> None:
    batch = first_batch(k.stock())
    assert k.act(batch["id"], "consume", close_unknown=True, expected_version=1).status_code == 422


# ---- A10: corrections ---------------------------------------------------------------


def test_correction_with_reason(k: Kitchen, db: Session) -> None:
    batch = first_batch(k.stock())
    no_reason = k.api.post(
        f"{k.base}/batches/{batch['id']}/correct",
        {"expected_version": 1, "target_quantity": "1", "unit": "kg"},
        headers=key(),
    )
    assert no_reason.status_code == 422
    fixed = k.act(
        batch["id"],
        "correct",
        target_quantity="1.8",
        unit="kg",
        reason="weighed it",
        quantity_estimated=False,
        expected_version=1,
    )
    assert fixed.status_code == 200, fixed.text
    assert fixed.json()["batch"]["quantity_remaining"] == "1800.000000"
    assert fixed.json()["batch"]["quantity_estimated"] is False
    [event] = k.events(event_type=["correct"])
    assert event["previous_quantity"] == "1500.000000"  # history keeps the prior state
    assert event["resulting_quantity"] == "1800.000000"
    assert event["delta"] == "300.000000"
    assert event["reason"] == "weighed it"
    # A correction is neither a purchase nor waste.
    assert db.scalar(select(func.count()).select_from(PurchaseLine)) == 1
    assert k.events(event_type=["waste"]) == []


def test_correct_to_zero_closes(k: Kitchen) -> None:
    batch = first_batch(k.stock())
    closed = k.act(
        batch["id"], "correct", target_quantity="0", unit="g", reason="miscount", expected_version=1
    ).json()
    assert closed["batch"]["status"] == "closed"


# ---- A27 (inventory parts): estimates and quick updates ------------------------------


def test_quick_estimate_update(k: Kitchen) -> None:
    batch = first_batch(k.stock(quantity="1", unit="kg"))
    half = k.act(
        batch["id"],
        "correct",
        remaining_fraction="0.5",
        reason="estimate_update",
        expected_version=1,
    ).json()
    assert half["batch"]["quantity_remaining"] == "500.000000"
    assert half["batch"]["quantity_estimated"] is True
    quarter = k.act(
        batch["id"],
        "correct",
        remaining_fraction="0.25",
        reason="estimate_update",
        expected_version=2,
    ).json()
    assert quarter["batch"]["quantity_remaining"] == "125.000000"  # fraction of current, under lock
    used = k.act(batch["id"], "consume", all_remaining=True, expected_version=3).json()
    assert used["batch"]["status"] == "depleted"
    types = [e["event_type"] for e in k.events(batch_id=batch["id"])]
    assert "waste" not in types  # quick updates never count as waste
    assert types.count("correct") == 2


@pytest.mark.parametrize("fraction", ["1", "0", "1.5", "0.1234567", "-0.5"])
def test_fraction_validation(k: Kitchen, fraction: str) -> None:
    batch = first_batch(k.stock())
    response = k.act(
        batch["id"],
        "correct",
        remaining_fraction=fraction,
        reason="estimate_update",
        expected_version=1,
    )
    assert response.status_code == 422


def test_exact_entry(k: Kitchen) -> None:
    batch = first_batch(k.stock(quantity_estimated=False))
    assert batch["quantity_estimated"] is False


# ---- discard (waste) ------------------------------------------------------------------


def test_partial_and_full_discard(k: Kitchen) -> None:
    batch = first_batch(k.stock(k.milk, quantity="1", unit="l"))
    part = k.act(
        batch["id"], "discard", quantity="200", unit="ml", reason="spilled", expected_version=1
    ).json()
    assert part["batch"]["status"] == "active"
    rest = k.act(
        batch["id"], "discard", all_remaining=True, reason="expired", expected_version=2
    ).json()
    assert rest["batch"]["status"] == "discarded"
    waste = k.events(event_type=["waste"])
    assert sorted(e["delta"] for e in waste) == ["-200.000000", "-800.000000"]
    assert k.events(event_type=["consume"]) == []


# ---- metadata ---------------------------------------------------------------------


def test_metadata_patch_with_version(k: Kitchen) -> None:
    batch = first_batch(k.stock())
    patched = k.api.patch(
        f"{k.base}/batches/{batch['id']}",
        {"expected_version": 1, "expires_on": "2027-03-01", "notes": "top shelf"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["expires_on"] == "2027-03-01"
    assert patched.json()["version"] == 2
    stale = k.api.patch(f"{k.base}/batches/{batch['id']}", {"expected_version": 1, "notes": "x"})
    assert stale.status_code == 409
    cleared = k.api.patch(
        f"{k.base}/batches/{batch['id']}", {"expected_version": 2, "expires_on": None}
    )
    assert cleared.json()["expires_on"] is None
    assert cleared.json()["expiry_bucket"] == "unknown"
    forbidden = k.api.patch(
        f"{k.base}/batches/{batch['id']}", {"expected_version": 3, "quantity_remaining": "1"}
    )
    assert forbidden.status_code == 422


# ---- ledger integrity ---------------------------------------------------------------


def test_events_are_append_only(k: Kitchen, db: Session) -> None:
    first_batch(k.stock())
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("UPDATE stock_events SET reason = 'tampered'"))
    db.rollback()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("DELETE FROM stock_events"))
    db.rollback()


def test_balances_match_event_ledger(k: Kitchen, db: Session) -> None:
    """Cross-row invariant: each measured batch's balance equals the sum of its deltas."""
    a = first_batch(k.stock())
    b = first_batch(k.stock(k.eggs, quantity="12", unit="each"))
    k.act(a["id"], "consume", quantity="300", unit="g", expected_version=1)
    k.act(
        a["id"],
        "move",
        quantity="200",
        unit="g",
        destination_location_id=k.fridge,
        expected_version=2,
    )
    k.act(a["id"], "correct", target_quantity="900", unit="g", reason="recount", expected_version=3)
    k.act(b["id"], "discard", quantity="2", unit="each", expected_version=1)
    sums = dict(
        db.execute(
            select(StockEvent.batch_id, func.sum(StockEvent.delta)).group_by(StockEvent.batch_id)
        ).all()
    )
    for batch in db.scalars(
        select(InventoryBatch).where(InventoryBatch.quantity_mode == "measured")
    ):
        assert sums[batch.id] == batch.quantity_remaining, batch.id


def test_database_rejects_invalid_batch_state(k: Kitchen, db: Session) -> None:
    batch = first_batch(k.stock())
    with pytest.raises(DBAPIError, match="quantity_matches_mode_and_status"):
        db.execute(
            text("UPDATE inventory_batches SET quantity_remaining = 0 WHERE id = :id"),
            {"id": batch["id"]},
        )
    db.rollback()


# ---- deferred catalog rules ---------------------------------------------------------


def test_base_unit_locked_after_history(k: Kitchen) -> None:
    assert k.api.patch(f"{k.base}/products/{k.milk}", {"base_unit": "g"}).status_code == 200
    first_batch(k.stock(k.eggs, quantity="1", unit="each"))
    locked = k.api.patch(f"{k.base}/products/{k.eggs}", {"base_unit": "g"})
    assert locked.status_code == 409
    assert locked.json()["error"]["code"] == "HAS_INVENTORY"


def test_unit_change_clears_package_size(k: Kitchen) -> None:
    changed = k.api.patch(f"{k.base}/products/{k.flour}", {"base_unit": "ml"}).json()
    assert changed["package_quantity"] is None


def test_archive_blocked_with_active_stock(k: Kitchen) -> None:
    batch = first_batch(k.stock())
    product = k.api.delete(f"{k.base}/products/{k.flour}")
    location = k.api.delete(f"{k.base}/locations/{k.pantry}")
    assert product.status_code == location.status_code == 409
    assert product.json()["error"]["code"] == "HAS_INVENTORY"
    k.act(batch["id"], "consume", all_remaining=True, expected_version=1)
    assert k.api.delete(f"{k.base}/products/{k.flour}").status_code == 204
    assert k.api.delete(f"{k.base}/locations/{k.pantry}").status_code == 204


def test_package_size_in_other_units(k: Kitchen) -> None:
    created = k.api.post(
        f"{k.base}/products",
        {"name": "Oil", "base_unit": "ml", "package_quantity": "2", "package_unit": "cup"},
    )
    assert created.json()["package_quantity"] == "473.176473"
    bad = k.api.post(
        f"{k.base}/products",
        {"name": "Oil 2", "base_unit": "ml", "package_quantity": "1", "package_unit": "kg"},
    )
    assert bad.status_code == 422


# ---- cross-household ----------------------------------------------------------------


def test_foreign_batches_not_found(k: Kitchen, db: Session, api: Api) -> None:
    batch = first_batch(k.stock())
    api.post("/auth/logout")
    other = make_account(db, email="intruder@example.test")
    api.login(other.email)
    own = f"/households/{other.household.id}"
    assert api.get(f"{own}/batches/{batch['id']}").status_code == 404
    for action, body in (
        ("consume", {"all_remaining": True, "expected_version": 1}),
        ("discard", {"all_remaining": True, "expected_version": 1}),
        (
            "move",
            {"all_remaining": True, "expected_version": 1, "destination_location_id": k.fridge},
        ),
        ("correct", {"target_quantity": "1", "unit": "g", "reason": "x", "expected_version": 1}),
    ):
        response = api.post(f"{own}/batches/{batch['id']}/{action}", body, headers=key())
        assert response.status_code == 404, action
    assert (
        api.patch(f"{own}/batches/{batch['id']}", {"expected_version": 1, "notes": "x"}).status_code
        == 404
    )
    assert api.get(f"{k.base}/inventory").status_code == 404
    # Stocking a foreign product into your own household is rejected too.
    loc = api.post(f"{own}/locations", {"name": "Mine", "kind": "other"}).json()["id"]
    foreign_product = api.post(
        f"{own}/batches",
        {"product_id": k.flour, "location_id": loc, "quantity": "1", "unit": "kg"},
        headers=key(),
    )
    assert foreign_product.status_code == 404
    assert api.get(f"{own}/events").json()["items"] == []

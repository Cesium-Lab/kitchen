"""Shopping acceptance tests A13 (thresholds and suggestions) and A14 (checkout)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

import pytest
from httpx2 import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import InventoryBatch, PurchaseLine, PurchaseReceipt, StockEvent
from tests.helpers import Api, make_account


def key(value: str | None = None) -> dict[str, str]:
    return {"Idempotency-Key": value or str(uuid.uuid4())}


@dataclass
class Shop:
    api: Api
    base: str
    list_id: str
    fridge: str
    pantry: str
    flour: str  # g, package 1000 g "bag"
    eggs: str  # each, package 12 "carton"
    milk: str  # ml, no package size

    @property
    def lbase(self) -> str:
        return f"{self.base}/shopping-lists/{self.list_id}"

    def add(self, expect: int = 201, **body: Any) -> dict[str, Any]:
        response = self.api.post(f"{self.lbase}/items", body)
        assert response.status_code == expect, response.text
        result: dict[str, Any] = response.json()
        return result

    def patch(self, item: dict[str, Any], **body: Any) -> Response:
        return self.api.patch(
            f"{self.lbase}/items/{item['id']}", {"expected_version": item["version"]} | body
        )

    def detail(self) -> dict[str, Any]:
        result: dict[str, Any] = self.api.get(self.lbase).json()
        return result

    def threshold(self, product: str, quantity: str, unit: str, **extra: Any) -> Response:
        return self.api.put(
            f"{self.base}/products/{product}/threshold",
            {"min_quantity": quantity, "unit": unit} | extra,
        )

    def stock(self, product: str, quantity: str | None, unit: str | None, **extra: Any) -> None:
        body: dict[str, Any] = {"product_id": product, "location_id": self.pantry} | extra
        if quantity is None:
            body["quantity_mode"] = "unknown"
        else:
            body |= {"quantity": quantity, "unit": unit}
        response = self.api.post(f"{self.base}/batches", body, headers=key())
        assert response.status_code == 201, response.text

    def suggestions(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = self.api.get(f"{self.lbase}/suggestions").json()["items"]
        return items

    def checkout(
        self, lines: list[dict[str, Any]], idem: str | None = None, **body: Any
    ) -> Response:
        return self.api.post(f"{self.lbase}/checkout", {"lines": lines} | body, headers=key(idem))

    def line(self, item: dict[str, Any], **body: Any) -> dict[str, Any]:
        return {
            "shopping_item_id": item["id"],
            "expected_version": item["version"],
            "location_id": self.fridge,
        } | body


@pytest.fixture
def s(api: Api, db: Session) -> Shop:
    account = make_account(db, email="shopper@example.test")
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
    eggs = make(
        "/products",
        {"name": "Eggs", "base_unit": "each", "package_quantity": "12", "package_label": "carton"},
    )
    milk = make("/products", {"name": "Milk", "base_unit": "ml", "default_location_id": fridge})
    lists = api.get(f"{base}/shopping-lists").json()["items"]
    assert len(lists) == 1, "every household starts with one default list"
    return Shop(api, base, lists[0]["id"], fridge, pantry, flour, eggs, milk)


def count(db: Session, model: type[Any]) -> int:
    db.expire_all()
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


# ---- A13: thresholds and suggestions ------------------------------------------------------


def test_no_thresholds_by_default(s: Shop) -> None:
    s.stock(s.flour, "100", "g")
    assert s.suggestions() == []
    dashboard = s.api.get(f"{s.base}/dashboard").json()
    assert dashboard["low_stock"] == []
    assert dashboard["low_stock_count"] == 0
    state = s.api.get(f"{s.base}/products/{s.flour}/threshold").json()
    assert state["threshold"] is None
    assert state["low"] is False
    assert state["stock"]["measured_total"] == "100.000000"


def test_threshold_in_packages_and_suggestion_rounds_up(s: Shop) -> None:
    response = s.threshold(s.flour, "2", "package")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["threshold"]["min"] == {
        "quantity": "2000.000000",
        "unit": "g",
        "display_quantity": "2",
        "display_unit": "package",
    }
    assert body["low"] is True  # nothing in stock
    s.stock(s.flour, "500", "g")
    [suggestion] = s.suggestions()
    assert suggestion["product_id"] == s.flour
    assert suggestion["stock"]["measured_total"] == "500.000000"
    assert suggestion["confidence"] == "complete"
    assert suggestion["on_list"] is False
    # Short 1500 g: round up to whole bags.
    assert suggestion["suggested"]["quantity"] == "2000.000000"
    assert suggestion["suggested"]["display_quantity"] == "2"


def test_pending_list_amounts_reduce_suggestions(s: Shop) -> None:
    s.threshold(s.milk, "2", "l")
    s.stock(s.milk, "500", "ml")
    [before] = s.suggestions()
    assert before["suggested"]["quantity"] == "1500.000000"
    assert before["suggested"]["display_quantity"] == "1.5"
    assert before["suggested"]["display_unit"] == "l"

    item = s.add(product_id=s.milk, quantity="1", unit="l")
    [after] = s.suggestions()
    assert after["pending"] == "1000.000000"
    assert after["on_list"] is True
    assert after["suggested"]["quantity"] == "500.000000"

    s.patch(item, quantity="1.5", unit="l")
    assert s.suggestions() == []  # fully covered by the list
    # Still low on the dashboard (stock hasn't changed), flagged as on the list.
    [low] = s.api.get(f"{s.base}/dashboard").json()["low_stock"]
    assert low["on_list"] is True
    assert low["suggested"] is None


def test_item_without_amount_counts_as_covered(s: Shop) -> None:
    s.threshold(s.eggs, "6", "each")
    s.add(product_id=s.eggs)
    assert s.suggestions() == []


def test_archived_lists_do_not_count_as_pending(s: Shop) -> None:
    s.threshold(s.eggs, "6", "each")
    s.add(product_id=s.eggs, quantity="6", unit="each")
    assert s.suggestions() == []
    other = s.api.post(f"{s.base}/shopping-lists", {"name": "Party"}).json()
    assert s.api.delete(f"{s.base}/shopping-lists/{s.list_id}").status_code == 204
    s.list_id = other["id"]
    [suggestion] = s.suggestions()
    assert suggestion["suggested"]["quantity"] == "6.000000"


def test_unknown_stock_marks_confidence_incomplete(s: Shop) -> None:
    s.threshold(s.eggs, "12", "each")
    s.stock(s.eggs, "4", "each")
    s.stock(s.eggs, None, None)
    [suggestion] = s.suggestions()
    assert suggestion["confidence"] == "incomplete"
    assert suggestion["stock"]["unknown_package_count"] == 1
    assert suggestion["stock"]["measured_total"] == "4.000000"


def test_disabled_threshold_is_not_low(s: Shop) -> None:
    body = s.threshold(s.eggs, "12", "each", enabled=False).json()
    assert body["threshold"]["enabled"] is False
    assert body["low"] is False
    assert s.suggestions() == []


def test_threshold_unit_rules(s: Shop) -> None:
    incompatible = s.threshold(s.eggs, "100", "g")
    assert incompatible.status_code == 422
    no_size = s.threshold(s.milk, "1", "package")
    assert no_size.status_code == 422
    assert no_size.json()["error"]["details"] == {"field": "min_quantity"}
    assert s.threshold(s.eggs, "0", "each").status_code == 422


def test_threshold_upsert_list_and_delete(s: Shop) -> None:
    s.threshold(s.eggs, "6", "each")
    s.threshold(s.eggs, "1", "package")
    s.threshold(s.flour, "1", "package")
    items = s.api.get(f"{s.base}/thresholds").json()["items"]
    assert [i["product_name"] for i in items] == ["Eggs", "Flour"]
    assert items[0]["threshold"]["min"]["quantity"] == "12.000000"
    assert s.api.delete(f"{s.base}/products/{s.eggs}/threshold").status_code == 204
    assert [i["product_name"] for i in s.api.get(f"{s.base}/thresholds").json()["items"]] == [
        "Flour"
    ]
    assert s.api.get(f"{s.base}/products/{uuid.uuid4()}/threshold").status_code == 404


def test_base_unit_change_blocked_by_threshold(s: Shop) -> None:
    s.threshold(s.milk, "1", "l")
    response = s.api.patch(f"{s.base}/products/{s.milk}", {"base_unit": "g"})
    assert response.status_code == 409
    s.api.delete(f"{s.base}/products/{s.milk}/threshold")
    assert s.api.patch(f"{s.base}/products/{s.milk}", {"base_unit": "g"}).status_code == 200


# ---- list items ----------------------------------------------------------------------------


def test_add_items_free_text_and_product(s: Shop) -> None:
    towels = s.add(label="Paper towels", quantity="2", unit="each")
    assert towels["product_id"] is None
    assert towels["target"]["display_quantity"] == "2"
    eggs = s.add(product_id=s.eggs, quantity="2", unit="package")
    assert eggs["label"] == "Eggs"
    assert eggs["product_name"] == "Eggs"
    assert eggs["target"]["quantity"] == "24.000000"
    assert eggs["target"]["display_unit"] == "package"
    assert [i["id"] for i in s.detail()["items"]] == [towels["id"], eggs["id"]]


def test_same_product_twice_conflicts(s: Shop) -> None:
    first = s.add(product_id=s.eggs)
    again = s.api.post(f"{s.lbase}/items", {"product_id": s.eggs})
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "ALREADY_EXISTS"
    assert again.json()["error"]["details"] == {"item_id": first["id"]}


def test_item_validation(s: Shop) -> None:
    assert s.api.post(f"{s.lbase}/items", {}).status_code == 422
    assert s.api.post(f"{s.lbase}/items", {"label": "x", "quantity": "1"}).status_code == 422
    package = s.api.post(f"{s.lbase}/items", {"label": "x", "quantity": "1", "unit": "package"})
    assert package.status_code == 422
    incompatible = s.api.post(
        f"{s.lbase}/items", {"product_id": s.eggs, "quantity": "1", "unit": "lb"}
    )
    assert incompatible.status_code == 422


def test_checking_does_not_touch_stock(s: Shop, db: Session) -> None:
    item = s.add(product_id=s.eggs, quantity="12", unit="each")
    batches, events = count(db, InventoryBatch), count(db, StockEvent)
    ticked = s.patch(item, checked=True)
    assert ticked.status_code == 200
    assert ticked.json()["status"] == "checked"
    assert ticked.json()["version"] == 2
    assert count(db, InventoryBatch) == batches
    assert count(db, StockEvent) == events
    unticked = s.patch(ticked.json(), checked=False).json()
    assert unticked["status"] == "open"


def test_stale_item_version(s: Shop) -> None:
    item = s.add(label="Bread")
    assert s.patch(item, checked=True).status_code == 200
    stale = s.patch(item, checked=False)
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "STALE_ITEM_VERSION"
    assert stale.json()["error"]["details"]["current_version"] == 2


def test_link_free_text_to_product(s: Shop) -> None:
    item = s.add(label="some milk", quantity="1", unit="l")
    linked = s.patch(item, product_id=s.milk)
    assert linked.status_code == 200, linked.text
    assert linked.json()["product_id"] == s.milk
    assert linked.json()["label"] == "Milk"
    # A kept amount must fit the product's unit.
    weight = s.add(label="potatoes", quantity="2", unit="lb")
    mismatch = s.patch(weight, product_id=s.eggs)
    assert mismatch.status_code == 422
    fixed = s.patch(weight, product_id=s.eggs, quantity="6", unit="each")
    assert fixed.status_code == 200
    assert fixed.json()["target"]["quantity"] == "6.000000"


def test_remove_item(s: Shop) -> None:
    item = s.add(label="Foil")
    assert s.api.delete(f"{s.lbase}/items/{item['id']}").status_code == 204
    assert s.detail()["items"] == []
    assert s.api.delete(f"{s.lbase}/items/{item['id']}").status_code == 404


def test_lists_crud(s: Shop) -> None:
    created = s.api.post(f"{s.base}/shopping-lists", {"name": "  Party  "})
    assert created.status_code == 201
    assert created.json()["name"] == "Party"
    lid = created.json()["id"]
    renamed = s.api.patch(f"{s.base}/shopping-lists/{lid}", {"name": "BBQ"}).json()
    assert renamed["name"] == "BBQ"
    listing = s.api.get(f"{s.base}/shopping-lists").json()["items"]
    assert [x["name"] for x in listing] == ["Shopping list", "BBQ"]
    assert s.api.delete(f"{s.base}/shopping-lists/{lid}").status_code == 204
    assert len(s.api.get(f"{s.base}/shopping-lists").json()["items"]) == 1
    archived = s.api.get(f"{s.base}/shopping-lists", include_archived=True).json()["items"]
    assert len(archived) == 2
    adding = s.api.post(f"{s.base}/shopping-lists/{lid}/items", {"label": "x"})
    assert adding.status_code == 409


# ---- A14: checkout -------------------------------------------------------------------------


def test_checkout_stocks_and_records_history(s: Shop, db: Session) -> None:
    eggs = s.add(product_id=s.eggs, quantity="1", unit="package")
    eggs = s.patch(eggs, checked=True).json()
    response = s.checkout(
        [
            s.line(
                eggs,
                quantity="12",
                unit="each",
                expires_on="2027-01-20",
                purchase_total="4.99",
            )
        ],
        merchant="Example grocer",
        purchased_at="2026-12-26T12:00:00Z",
    )
    assert response.status_code == 200, response.text
    body = response.json()
    [batch] = body["batches"]
    assert batch["quantity_remaining"] == "12.000000"
    assert batch["location_id"] == s.fridge
    assert batch["expires_on"] == "2027-01-20"
    assert batch["quantity_estimated"] is False
    [item] = body["items"]
    assert item["status"] == "purchased"
    assert item["purchased"]["quantity"] == "12.000000"
    assert item["remaining"] is None

    line = db.scalars(select(PurchaseLine)).one()
    assert str(line.receipt_id) == body["receipt_id"]
    assert str(line.shopping_item_id) == eggs["id"]
    assert str(line.batch_id) == batch["id"]

    detail = s.detail()
    assert detail["items"] == []
    assert [i["id"] for i in detail["recently_purchased"]] == [eggs["id"]]

    [trip] = s.api.get(f"{s.base}/purchases").json()["items"]
    assert trip["merchant"] == "Example grocer"
    assert trip["recorded_total"] == "4.99"
    assert trip["currency"] == "USD"
    assert (trip["line_count"], trip["priced_line_count"]) == (1, 1)
    assert trip["lines"][0]["label"] == "Eggs"
    assert trip["lines"][0]["stocked"] is True


def test_partial_purchase_leaves_remainder_and_caps_target(s: Shop) -> None:
    item = s.add(product_id=s.eggs, quantity="12", unit="each")
    first = s.checkout([s.line(item, quantity="6", unit="each")])
    assert first.status_code == 200, first.text
    [progress] = first.json()["items"]
    assert progress["status"] == "open"
    assert progress["purchased"]["quantity"] == "6.000000"
    assert progress["remaining"]["quantity"] == "6.000000"
    # Still pending for suggestions: only the remainder.
    s.threshold(s.eggs, "24", "each")
    [suggestion] = s.suggestions()
    assert suggestion["pending"] == "6.000000"
    assert suggestion["suggested"]["quantity"] == "12.000000"

    # Over-buying stocks everything but caps progress at the target.
    second = s.checkout([s.line(progress, quantity="10", unit="each")])
    assert second.status_code == 200, second.text
    [done] = second.json()["items"]
    assert done["status"] == "purchased"
    assert done["purchased"]["quantity"] == "12.000000"
    state = s.api.get(f"{s.base}/products/{s.eggs}/threshold").json()
    assert state["stock"]["measured_total"] == "16.000000"


def test_mark_complete_closes_partial_purchase(s: Shop) -> None:
    item = s.add(product_id=s.milk, quantity="2", unit="l")
    response = s.checkout([s.line(item, quantity="1", unit="l", mark_complete=True)])
    [done] = response.json()["items"]
    assert done["status"] == "purchased"
    assert done["purchased"]["quantity"] == "1000.000000"


def test_multiple_packages_in_one_line(s: Shop, db: Session) -> None:
    item = s.add(product_id=s.eggs, quantity="2", unit="package")
    response = s.checkout(
        [s.line(item, quantity="12", unit="each", package_count=2, purchase_total="9.00")]
    )
    body = response.json()
    assert len(body["batches"]) == 2
    assert body["items"][0]["status"] == "purchased"
    totals = sorted(str(x) for x in db.scalars(select(PurchaseLine.recorded_total)))
    assert totals == ["4.50", "4.50"]
    [trip] = s.api.get(f"{s.base}/purchases").json()["items"]
    assert trip["recorded_total"] == "9.00"


def test_failed_line_rolls_back_entire_checkout(s: Shop, db: Session) -> None:
    eggs = s.add(product_id=s.eggs, quantity="12", unit="each")
    milk = s.add(product_id=s.milk, quantity="1", unit="l")
    milk_now = s.patch(milk, checked=True).json()
    stale = s.checkout(
        [s.line(eggs, quantity="12", unit="each"), s.line(milk, quantity="1", unit="l")]
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "STALE_ITEM_VERSION"
    bad_unit = s.checkout(
        [s.line(eggs, quantity="12", unit="each"), s.line(milk_now, quantity="1", unit="kg")]
    )
    assert bad_unit.status_code == 422
    for model in (InventoryBatch, StockEvent, PurchaseLine, PurchaseReceipt):
        assert count(db, model) == 0, model
    statuses = {i["id"]: (i["status"], i["version"]) for i in s.detail()["items"]}
    assert statuses == {eggs["id"]: ("open", 1), milk["id"]: ("checked", 2)}


def test_checkout_replay_is_idempotent(s: Shop, db: Session) -> None:
    item = s.add(product_id=s.eggs, quantity="12", unit="each")
    idem = str(uuid.uuid4())
    lines = [s.line(item, quantity="12", unit="each")]
    first = s.checkout(lines, idem)
    replay = s.checkout(lines, idem)
    assert first.status_code == replay.status_code == 200
    assert replay.headers.get("Idempotent-Replayed") == "true"
    assert replay.json() == first.json()
    assert count(db, InventoryBatch) == 1
    assert count(db, PurchaseReceipt) == 1
    conflict = s.checkout([s.line(item, quantity="6", unit="each")], idem)
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


def test_free_text_item_resolved_at_checkout(s: Shop) -> None:
    item = s.add(label="oat milk", quantity="1", unit="l")
    missing = s.checkout([s.line(item, quantity="1", unit="l")])
    assert missing.status_code == 422
    assert missing.json()["error"]["details"] == {"field": "lines[0].product_id"}
    response = s.checkout([s.line(item, product_id=s.milk, quantity="1", unit="l")])
    assert response.status_code == 200, response.text
    [done] = response.json()["items"]
    assert done["product_id"] == s.milk
    assert done["status"] == "purchased"


def test_item_amount_incompatible_with_product_must_be_resolved(s: Shop) -> None:
    item = s.add(label="potatoes", quantity="2", unit="lb")
    response = s.checkout([s.line(item, product_id=s.eggs, quantity="6", unit="each")])
    assert response.status_code == 422
    assert "Edit the item's amount" in response.json()["error"]["message"]


def test_incompatible_free_text_amount_resolved_by_marking_done(s: Shop) -> None:
    item = s.add(label="paper", quantity="5", unit="kg")
    response = s.checkout(
        [s.line(item, product_id=s.milk, quantity_mode="unknown", mark_complete=True)],
        merchant=None,
    )
    assert response.status_code == 200, response.text
    [done] = response.json()["items"]
    assert done["status"] == "purchased"
    assert done["product_id"] == s.milk
    assert done["target"] is None


@pytest.mark.parametrize("merchant", [None, "", "   "])
def test_checkout_without_a_store(s: Shop, merchant: str | None) -> None:
    item = s.add(product_id=s.eggs)
    response = s.checkout([s.line(item, quantity="12", unit="each")], merchant=merchant)
    assert response.status_code == 200, response.text
    [trip] = s.api.get(f"{s.base}/purchases").json()["items"]
    assert trip["merchant"] is None


def test_resolving_free_text_never_duplicates_a_listed_product(s: Shop, db: Session) -> None:
    listed = s.add(product_id=s.milk, quantity="1", unit="l")
    note = s.add(label="more milk", quantity="2", unit="l")
    partial = s.checkout([s.line(note, product_id=s.milk, quantity="1", unit="l")])
    assert partial.status_code == 409, partial.text
    assert partial.json()["error"]["code"] == "ALREADY_EXISTS"
    assert partial.json()["error"]["details"]["item_id"] == listed["id"]
    assert count(db, InventoryBatch) == 0  # rolled back
    # Buying all of it (or marking it done) leaves no duplicate behind, so it's fine.
    full = s.checkout([s.line(note, product_id=s.milk, quantity="2", unit="l")])
    assert full.status_code == 200, full.text
    open_items = [i for i in s.detail()["items"] if i["product_id"] == s.milk]
    assert [i["id"] for i in open_items] == [listed["id"]]


def test_linked_item_cannot_switch_product_at_checkout(s: Shop) -> None:
    item = s.add(product_id=s.eggs)
    response = s.checkout([s.line(item, product_id=s.milk, quantity="1", unit="l")])
    assert response.status_code == 422


def test_bought_but_not_stocked(s: Shop, db: Session) -> None:
    towels = s.add(label="Paper towels", quantity="2", unit="each")
    response = s.checkout(
        [
            {
                "shopping_item_id": towels["id"],
                "expected_version": 1,
                "stock": False,
                "purchase_total": "6.49",
            }
        ]
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["batches"] == []
    assert body["items"][0]["status"] == "purchased"
    assert count(db, InventoryBatch) == 0
    line = db.scalars(select(PurchaseLine)).one()
    assert line.batch_id is None
    assert line.label == "Paper towels"
    [trip] = s.api.get(f"{s.base}/purchases").json()["items"]
    assert trip["lines"][0]["stocked"] is False
    assert trip["recorded_total"] == "6.49"


def test_product_items_must_be_stocked(s: Shop) -> None:
    item = s.add(product_id=s.eggs)
    response = s.checkout([{"shopping_item_id": item["id"], "expected_version": 1, "stock": False}])
    assert response.status_code == 422


def test_unknown_amount_checkout_completes_item(s: Shop) -> None:
    item = s.add(product_id=s.eggs, quantity="12", unit="each")
    response = s.checkout([s.line(item, quantity_mode="unknown")])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["batches"][0]["quantity_mode"] == "unknown"
    assert body["items"][0]["status"] == "purchased"


def test_checkout_validation(s: Shop) -> None:
    item = s.add(product_id=s.eggs)
    dup = s.checkout([s.line(item, quantity="1", unit="each")] * 2)
    assert dup.status_code == 422
    assert s.checkout([]).status_code == 422
    no_location = s.checkout(
        [{"shopping_item_id": item["id"], "expected_version": 1, "quantity": "1", "unit": "each"}]
    )
    assert no_location.status_code == 422
    unknown_item = s.checkout(
        [s.line({"id": str(uuid.uuid4()), "version": 1}, quantity="1", unit="each")]
    )
    assert unknown_item.status_code == 404
    wrong_currency = s.checkout(
        [s.line(item, quantity="1", unit="each", purchase_total="1.00", currency="EUR")]
    )
    assert wrong_currency.status_code == 422


def test_purchased_item_is_locked(s: Shop) -> None:
    item = s.add(product_id=s.eggs)
    done = s.checkout([s.line(item, quantity="12", unit="each")]).json()["items"][0]
    edit = s.patch(done, label="x")
    assert edit.status_code == 409
    again = s.checkout([s.line(done, quantity="12", unit="each")])
    assert again.status_code == 409
    assert s.api.delete(f"{s.lbase}/items/{item['id']}").status_code == 409
    # The product can go on the list again.
    s.add(product_id=s.eggs)


def test_partially_bought_item_removed_keeps_history(s: Shop, db: Session) -> None:
    item = s.add(product_id=s.eggs, quantity="12", unit="each")
    progress = s.checkout([s.line(item, quantity="6", unit="each")]).json()["items"][0]
    shrink = s.patch(progress, quantity="3", unit="each")
    assert shrink.status_code == 422
    assert s.api.delete(f"{s.lbase}/items/{item['id']}").status_code == 204
    assert s.detail()["items"] == []
    assert count(db, PurchaseLine) == 1


def test_checkout_on_archived_list(s: Shop) -> None:
    item = s.add(product_id=s.eggs)
    s.api.delete(s.lbase)
    response = s.checkout([s.line(item, quantity="12", unit="each")])
    assert response.status_code == 409

"""Recipe acceptance tests A15, A16, A27 (recipe parts), A30, plus starters (D42)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

import pytest
from httpx2 import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import InventoryBatch, RecipeCook, ShoppingItem, StockEvent
from tests.helpers import Api, make_account


def key(value: str | None = None) -> dict[str, str]:
    return {"Idempotency-Key": value or str(uuid.uuid4())}


def count(db: Session, model: type[Any]) -> int:
    db.expire_all()
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


@dataclass
class Kitchen:
    api: Api
    base: str
    pantry: str
    fridge: str
    flour: str  # g
    eggs: str  # each
    milk: str  # ml
    cheese: str  # g, no stock

    def product(self, name: str, unit: str = "g") -> str:
        response = self.api.post(f"{self.base}/products", {"name": name, "base_unit": unit})
        assert response.status_code == 201, response.text
        result: str = response.json()["id"]
        return result

    def stock(
        self,
        product: str,
        quantity: str | None,
        unit: str | None = None,
        **extra: Any,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"product_id": product, "location_id": self.pantry} | extra
        if quantity is None:
            body["quantity_mode"] = "unknown"
        else:
            body |= {"quantity": quantity, "unit": unit}
        response = self.api.post(f"{self.base}/batches", body, headers=key())
        assert response.status_code == 201, response.text
        batch: dict[str, Any] = response.json()["batches"][0]
        return batch

    def recipe(self, title: str, ingredients: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
        body = {"title": title, "base_servings": "4", "ingredients": ingredients} | extra
        response = self.api.post(f"{self.base}/recipes", body)
        assert response.status_code == 201, response.text
        result: dict[str, Any] = response.json()
        return result

    def preview(self, recipe: dict[str, Any], servings: str = "4", **extra: Any) -> dict[str, Any]:
        response = self.api.post(
            f"{self.base}/recipes/{recipe['id']}/preview", {"servings": servings} | extra
        )
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()
        return result

    def cook(
        self,
        recipe: dict[str, Any],
        preview: dict[str, Any],
        mode: str = "complete",
        idem: str | None = None,
        **extra: Any,
    ) -> Response:
        allocations = [
            {
                "ingredient_id": ing["ingredient_id"],
                "batch_id": a["batch_id"],
                "quantity": a["quantity"],
                "expected_version": a["expected_version"],
            }
            for ing in preview["ingredients"]
            for a in ing["allocations"]
        ]
        body = {
            "recipe_version": preview["recipe_version"],
            "servings": preview["servings"],
            "mode": mode,
            "allocations": allocations,
        } | extra
        if mode == "partial":
            body.setdefault("acknowledge_partial", True)
        return self.api.post(f"{self.base}/recipes/{recipe['id']}/cook", body, headers=key(idem))

    def batch(self, batch_id: str) -> dict[str, Any]:
        result: dict[str, Any] = self.api.get(f"{self.base}/batches/{batch_id}").json()
        return result

    def suggestions(self, **params: Any) -> dict[str, Any]:
        response = self.api.get(f"{self.base}/recipe-suggestions", **params)
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()
        return result


@pytest.fixture
def k(api: Api, db: Session) -> Kitchen:
    account = make_account(db, email="chef@example.test")
    api.login(account.email)
    base = f"/households/{account.household.id}"

    def make(path: str, body: dict[str, Any]) -> str:
        response = api.post(f"{base}{path}", body)
        assert response.status_code == 201, response.text
        result: str = response.json()["id"]
        return result

    pantry = make("/locations", {"name": "Pantry", "kind": "pantry"})
    fridge = make("/locations", {"name": "Fridge", "kind": "fridge"})
    flour = make("/products", {"name": "Flour", "base_unit": "g"})
    eggs = make("/products", {"name": "Eggs", "base_unit": "each"})
    milk = make("/products", {"name": "Milk", "base_unit": "ml"})
    cheese = make("/products", {"name": "Cheese", "base_unit": "g"})
    return Kitchen(api, base, pantry, fridge, flour, eggs, milk, cheese)


def by_label(preview: dict[str, Any], label: str) -> dict[str, Any]:
    found: dict[str, Any] = next(i for i in preview["ingredients"] if i["label"] == label)
    return found


# ---- A15: scaling, aggregation, FEFO, unknown/missing reporting --------------------------


def test_scales_servings_and_converts_units(k: Kitchen) -> None:
    k.stock(k.flour, "1", "kg", quantity_estimated=False)
    k.stock(k.eggs, "6", "each", quantity_estimated=False)
    k.stock(k.milk, "1", "l", quantity_estimated=False)
    recipe = k.recipe(
        "Pancakes",
        [
            {"label": "flour", "product_id": k.flour, "quantity": "500", "unit": "g"},
            {"label": "eggs", "product_id": k.eggs, "quantity": "2", "unit": "each"},
            {"label": "milk", "product_id": k.milk, "quantity": "1", "unit": "cup"},
            {"label": "salt", "quantity": "1", "unit": "tsp"},
            {"label": "butter", "note": "for the pan"},
        ],
    )
    preview = k.preview(recipe, servings="2")
    assert preview["scale"] == "0.5"
    assert by_label(preview, "flour")["required"] == "250.000000"
    assert by_label(preview, "eggs")["required"] == "1.000000"
    assert by_label(preview, "milk")["required"] == "118.294118"
    assert by_label(preview, "milk")["amount_text"] == "0.5 cup"
    assert by_label(preview, "salt")["status"] == "unmapped"
    assert by_label(preview, "butter")["status"] == "unmapped"
    assert all(by_label(preview, x)["status"] == "covered" for x in ("flour", "eggs", "milk"))
    assert preview["complete_possible"] is True
    assert preview["tier"] == "can_make_now"


def test_repeated_product_allocates_fefo_without_double_spending(k: Kitchen) -> None:
    later = k.stock(k.flour, "400", "g", expires_on="2027-03-01")
    sooner = k.stock(k.flour, "400", "g", expires_on="2027-01-05")
    recipe = k.recipe(
        "Two flours",
        [
            {"label": "flour for dough", "product_id": k.flour, "quantity": "300", "unit": "g"},
            {"label": "flour for dusting", "product_id": k.flour, "quantity": "300", "unit": "g"},
        ],
    )
    preview = k.preview(recipe)
    first = by_label(preview, "flour for dough")["allocations"]
    second = by_label(preview, "flour for dusting")["allocations"]
    assert [(a["batch_id"], a["quantity"]) for a in first] == [(sooner["id"], "300.000000")]
    assert [(a["batch_id"], a["quantity"]) for a in second] == [
        (sooner["id"], "100.000000"),
        (later["id"], "200.000000"),
    ]


def test_aggregated_shortage_and_unknown_reporting(k: Kitchen) -> None:
    k.stock(k.flour, "200", "g")
    k.stock(k.eggs, None)
    recipe = k.recipe(
        "Short",
        [
            {"label": "flour", "product_id": k.flour, "quantity": "300", "unit": "g"},
            {"label": "eggs", "product_id": k.eggs, "quantity": "3", "unit": "each"},
            {"label": "eggs in grams", "product_id": k.eggs, "quantity": "50", "unit": "g"},
            {"label": "cheese", "product_id": k.cheese},
        ],
    )
    preview = k.preview(recipe)
    flour = by_label(preview, "flour")
    assert (flour["status"], flour["shortage"]) == ("short", "100.000000")
    eggs = by_label(preview, "eggs")
    assert eggs["status"] == "probably"  # unknown-amount package may cover it
    assert len(eggs["unknown_packages"]) == 1
    assert eggs["allocations"] == []
    assert by_label(preview, "eggs in grams")["status"] == "incompatible"
    assert by_label(preview, "cheese")["status"] == "unmeasured"
    assert preview["complete_possible"] is False


def test_past_date_packages_need_acknowledgement(k: Kitchen) -> None:
    old = k.stock(k.milk, "500", "ml", expires_on="2026-12-20")
    recipe = k.recipe(
        "Sauce", [{"label": "milk", "product_id": k.milk, "quantity": "200", "unit": "ml"}]
    )
    preview = k.preview(recipe)
    milk = by_label(preview, "milk")
    assert milk["status"] == "short"
    assert milk["allocations"] == []
    assert [p["batch_id"] for p in milk["past_date_packages"]] == [old["id"]]
    acknowledged = k.preview(recipe, acknowledged_past_batch_ids=[old["id"]])
    assert by_label(acknowledged, "milk")["allocations"][0]["batch_id"] == old["id"]
    # Cooking with it without acknowledging is refused.
    refused = k.cook(recipe, acknowledged)
    assert refused.status_code == 422
    done = k.cook(recipe, acknowledged, acknowledged_past_batch_ids=[old["id"]])
    assert done.status_code == 200, done.text


def test_optional_ingredients(k: Kitchen) -> None:
    k.stock(k.flour, "1", "kg")
    recipe = k.recipe(
        "Bread",
        [
            {"label": "flour", "product_id": k.flour, "quantity": "500", "unit": "g"},
            {
                "label": "cheese",
                "product_id": k.cheese,
                "quantity": "50",
                "unit": "g",
                "optional": True,
            },
        ],
    )
    preview = k.preview(recipe)
    assert by_label(preview, "cheese")["status"] == "skipped"
    assert preview["complete_possible"] is True
    with_optional = k.preview(recipe, include_optional=True)
    assert by_label(with_optional, "cheese")["status"] == "short"
    assert recipe["availability"]["tier"] == "can_make_now"  # optional never blocks


def test_partial_cook_must_be_acknowledged_and_is_recorded(k: Kitchen, db: Session) -> None:
    batch = k.stock(k.flour, "200", "g")
    recipe = k.recipe(
        "Short bake",
        [
            {"label": "flour", "product_id": k.flour, "quantity": "300", "unit": "g"},
            {"label": "salt", "quantity": "1", "unit": "tsp"},
        ],
    )
    preview = k.preview(recipe)
    complete = k.cook(recipe, preview)
    assert complete.status_code == 409
    assert complete.json()["error"]["code"] == "INSUFFICIENT_STOCK"
    unacknowledged = k.cook(recipe, preview, mode="partial", acknowledge_partial=False)
    assert unacknowledged.status_code == 422
    assert count(db, RecipeCook) == 0
    partial = k.cook(recipe, preview, mode="partial")
    assert partial.status_code == 200, partial.text
    cooked = partial.json()["cook"]
    assert cooked["mode"] == "partial"
    assert {n["label"]: n["reason"] for n in cooked["not_deducted"]} == {
        "flour": "Deducted 200 of 300 g",
        "salt": "Not linked to stock",
    }
    assert k.batch(batch["id"])["status"] == "depleted"


# ---- A16: cook transactions ---------------------------------------------------------------


def test_complete_cook_records_once_and_replays(k: Kitchen, db: Session) -> None:
    flour = k.stock(k.flour, "1", "kg")
    eggs = k.stock(k.eggs, "6", "each")
    recipe = k.recipe(
        "Pancakes",
        [
            {"label": "flour", "product_id": k.flour, "quantity": "500", "unit": "g"},
            {"label": "eggs", "product_id": k.eggs, "quantity": "2", "unit": "each"},
        ],
    )
    preview = k.preview(recipe, servings="2")
    idem = str(uuid.uuid4())
    first = k.cook(recipe, preview, idem=idem)
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["cook"]["mode"] == "complete"
    assert body["cook"]["not_deducted"] == []
    assert sorted((d["product_name"], d["quantity"]) for d in body["cook"]["deducted"]) == [
        ("Eggs", "1.000000"),
        ("Flour", "250.000000"),
    ]
    assert set(body["affected_product_ids"]) == {k.flour, k.eggs}
    assert k.batch(flour["id"])["quantity_remaining"] == "750.000000"
    assert k.batch(eggs["id"])["quantity_remaining"] == "5.000000"
    db.expire_all()
    events = db.scalars(select(StockEvent).where(StockEvent.recipe_cook_id.is_not(None))).all()
    assert len(events) == 2
    assert {str(e.recipe_cook_id) for e in events} == {body["cook"]["id"]}
    assert all(e.event_type == "consume" for e in events)

    replay = k.cook(recipe, preview, idem=idem)
    assert replay.status_code == 200
    assert replay.headers.get("Idempotent-Replayed") == "true"
    assert replay.json() == body
    assert count(db, RecipeCook) == 1
    conflict = k.cook(recipe, preview, idem=idem, servings="4")
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

    history = k.api.get(f"{k.base}/recipe-cooks", recipe_id=recipe["id"]).json()["items"]
    assert [h["id"] for h in history] == [body["cook"]["id"]]


def test_stale_recipe_version_deducts_nothing(k: Kitchen, db: Session) -> None:
    flour = k.stock(k.flour, "1", "kg")
    recipe = k.recipe(
        "Bread", [{"label": "flour", "product_id": k.flour, "quantity": "500", "unit": "g"}]
    )
    preview = k.preview(recipe)
    edit = k.api.patch(
        f"{k.base}/recipes/{recipe['id']}", {"expected_version": 1, "title": "Better bread"}
    )
    assert edit.status_code == 200
    stale = k.cook(recipe, preview)
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "STALE_RECIPE_VERSION"
    assert k.batch(flour["id"])["quantity_remaining"] == "1000.000000"
    assert count(db, RecipeCook) == 0


def test_stale_batch_version_deducts_nothing(k: Kitchen, db: Session) -> None:
    flour = k.stock(k.flour, "1", "kg")
    eggs = k.stock(k.eggs, "6", "each")
    recipe = k.recipe(
        "Pancakes",
        [
            {"label": "flour", "product_id": k.flour, "quantity": "500", "unit": "g"},
            {"label": "eggs", "product_id": k.eggs, "quantity": "2", "unit": "each"},
        ],
    )
    preview = k.preview(recipe)
    used = k.api.post(
        f"{k.base}/batches/{eggs['id']}/consume",
        {"quantity": "1", "unit": "each", "expected_version": 1},
        headers=key(),
    )
    assert used.status_code == 200
    stale = k.cook(recipe, preview)
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "STALE_BATCH_VERSION"
    assert k.batch(flour["id"])["quantity_remaining"] == "1000.000000"
    assert k.batch(eggs["id"])["quantity_remaining"] == "5.000000"
    assert count(db, RecipeCook) == 0


def test_cook_validation(k: Kitchen) -> None:
    flour = k.stock(k.flour, "1", "kg")
    eggs = k.stock(k.eggs, "6", "each")
    recipe = k.recipe(
        "Bread",
        [
            {"label": "flour", "product_id": k.flour, "quantity": "500", "unit": "g"},
            {"label": "salt", "quantity": "1", "unit": "tsp"},
        ],
    )
    preview = k.preview(recipe)
    flour_id = by_label(preview, "flour")["ingredient_id"]
    salt_id = by_label(preview, "salt")["ingredient_id"]
    base = {
        "recipe_version": recipe["version"],
        "servings": "4",
        "mode": "partial",
        "acknowledge_partial": True,
    }

    def cook(allocations: list[dict[str, Any]]) -> Response:
        return k.api.post(
            f"{k.base}/recipes/{recipe['id']}/cook",
            base | {"allocations": allocations},
            headers=key(),
        )

    too_much = cook(
        [
            {
                "ingredient_id": flour_id,
                "batch_id": flour["id"],
                "quantity": "600",
                "expected_version": 1,
            }
        ]
    )
    assert too_much.status_code == 422
    wrong_product = cook(
        [
            {
                "ingredient_id": flour_id,
                "batch_id": eggs["id"],
                "quantity": "1",
                "expected_version": 1,
            }
        ]
    )
    assert wrong_product.status_code == 422
    free_text = cook(
        [
            {
                "ingredient_id": salt_id,
                "batch_id": flour["id"],
                "quantity": "1",
                "expected_version": 1,
            }
        ]
    )
    assert free_text.status_code == 422
    unknown_batch = cook(
        [
            {
                "ingredient_id": flour_id,
                "batch_id": str(uuid.uuid4()),
                "quantity": "1",
                "expected_version": 1,
            }
        ]
    )
    assert unknown_batch.status_code == 404
    assert k.batch(flour["id"])["quantity_remaining"] == "1000.000000"


def test_insufficient_stock_after_preview(k: Kitchen, db: Session) -> None:
    flour = k.stock(k.flour, "600", "g")
    recipe = k.recipe(
        "Bread", [{"label": "flour", "product_id": k.flour, "quantity": "500", "unit": "g"}]
    )
    preview = k.preview(recipe)
    # Someone uses part of it; even with the new version, the lock-time amount check fails.
    k.api.post(
        f"{k.base}/batches/{flour['id']}/consume",
        {"quantity": "300", "unit": "g", "expected_version": 1},
        headers=key(),
    )
    for ing in preview["ingredients"]:
        for alloc in ing["allocations"]:
            alloc["expected_version"] = 2
    short = k.cook(recipe, preview)
    assert short.status_code == 409
    assert short.json()["error"]["code"] == "INSUFFICIENT_STOCK"
    assert k.batch(flour["id"])["quantity_remaining"] == "300.000000"


# ---- A27 (recipe part): check the amounts that matter --------------------------------------


def test_only_estimated_amounts_close_to_the_requirement_are_flagged(k: Kitchen) -> None:
    k.stock(k.flour, "260", "g", quantity_estimated=True)  # just enough, rough
    k.stock(k.eggs, "12", "each", quantity_estimated=True)  # plenty
    k.stock(k.milk, "300", "ml", quantity_estimated=False)  # exact, close
    recipe = k.recipe(
        "Batter",
        [
            {"label": "flour", "product_id": k.flour, "quantity": "250", "unit": "g"},
            {"label": "eggs", "product_id": k.eggs, "quantity": "2", "unit": "each"},
            {"label": "milk", "product_id": k.milk, "quantity": "280", "unit": "ml"},
        ],
    )
    preview = k.preview(recipe)
    assert by_label(preview, "flour")["needs_check"] is True
    assert by_label(preview, "eggs")["needs_check"] is False
    assert by_label(preview, "milk")["needs_check"] is False


# ---- CRUD ----------------------------------------------------------------------------------


def test_recipe_crud_and_versioned_ingredients(k: Kitchen) -> None:
    recipe = k.recipe(
        "Toast",
        [{"label": "bread", "quantity": "2", "unit": "each"}],
        tags=["Snack", "breakfast"],
        total_minutes=5,
        instructions="1. Toast it.",
    )
    assert recipe["tags"] == ["breakfast", "snack"]
    assert recipe["version"] == 1
    assert recipe["availability"]["mapped_count"] == 0
    updated = k.api.patch(
        f"{k.base}/recipes/{recipe['id']}",
        {
            "expected_version": 1,
            "base_servings": "2",
            "ingredients": [
                {"label": "eggs", "product_id": k.eggs, "quantity": "2", "unit": "each"},
                {"label": "butter"},
            ],
        },
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["version"] == 2
    assert body["base_servings"] == "2"
    assert [i["label"] for i in body["ingredients"]] == ["eggs", "butter"]
    assert body["ingredients"][0]["product_name"] == "Eggs"
    stale = k.api.patch(f"{k.base}/recipes/{recipe['id']}", {"expected_version": 1, "title": "x"})
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "STALE_RECIPE_VERSION"
    listing = k.api.get(f"{k.base}/recipes", search="toa").json()["items"]
    assert [r["title"] for r in listing] == ["Toast"]
    assert k.api.get(f"{k.base}/recipes", tag="snack").json()["items"][0]["id"] == recipe["id"]
    assert k.api.delete(f"{k.base}/recipes/{recipe['id']}").status_code == 204
    assert k.api.get(f"{k.base}/recipes").json()["items"] == []
    assert len(k.api.get(f"{k.base}/recipes", include_archived=True).json()["items"]) == 1


def test_recipe_validation(k: Kitchen) -> None:
    bad = [
        {"title": "", "ingredients": []},
        {"title": "x", "base_servings": "0"},
        {"title": "x", "ingredients": [{"label": "a", "quantity": "1"}]},
        {"title": "x", "ingredients": [{"label": "a", "quantity": "1", "unit": "pinch"}]},
        {"title": "x", "tags": ["no spaces"]},
    ]
    for body in bad:
        assert k.api.post(f"{k.base}/recipes", body).status_code == 422, body
    missing_product = k.api.post(
        f"{k.base}/recipes",
        {"title": "x", "ingredients": [{"label": "a", "product_id": str(uuid.uuid4())}]},
    )
    assert missing_product.status_code == 404
    sauce = k.recipe("Sauce", [])
    self_link = k.api.patch(
        f"{k.base}/recipes/{sauce['id']}",
        {
            "expected_version": 1,
            "ingredients": [{"label": "sauce", "linked_recipe_id": sauce["id"]}],
        },
    )
    assert self_link.status_code == 422
    dish = k.recipe("Dish", [{"label": "sauce", "linked_recipe_id": sauce["id"]}])
    assert dish["ingredients"][0]["linked_recipe_title"] == "Sauce"


def test_leftover_links_to_cook(k: Kitchen) -> None:
    k.stock(k.flour, "1", "kg")
    recipe = k.recipe(
        "Bread", [{"label": "flour", "product_id": k.flour, "quantity": "500", "unit": "g"}]
    )
    cooked = k.cook(recipe, k.preview(recipe)).json()["cook"]
    leftover = k.api.post(
        f"{k.base}/leftovers",
        {"name": "Bread", "location_id": k.fridge, "recipe_cook_id": cooked["id"]},
        headers=key(),
    )
    assert leftover.status_code == 201, leftover.text
    foreign = k.api.post(
        f"{k.base}/leftovers",
        {"name": "Bread", "location_id": k.fridge, "recipe_cook_id": str(uuid.uuid4())},
        headers=key(),
    )
    assert foreign.status_code == 404


# ---- A30: discovery ------------------------------------------------------------------------


def test_make_now_tiers_snacks_first_and_unlocks(k: Kitchen, db: Session) -> None:
    k.stock(k.flour, "1", "kg")
    k.stock(k.eggs, "6", "each")
    bread = k.product("Bread", "each")
    k.stock(bread, "4", "each")
    k.recipe(
        "Pancakes",
        [
            {"label": "flour", "product_id": k.flour, "quantity": "200", "unit": "g"},
            {"label": "eggs", "product_id": k.eggs, "quantity": "2", "unit": "each"},
            {"label": "a pinch of salt"},  # unmapped never blocks
        ],
    )
    k.recipe(
        "Toast",
        [{"label": "bread", "product_id": bread, "quantity": "2", "unit": "each"}],
        tags=["snack"],
    )
    k.recipe(
        "Cheese omelette",
        [
            {"label": "eggs", "product_id": k.eggs, "quantity": "3", "unit": "each"},
            {"label": "cheese", "product_id": k.cheese, "quantity": "50", "unit": "g"},
        ],
    )
    k.recipe(
        "Cheese toast",
        [
            {"label": "bread", "product_id": bread, "quantity": "2", "unit": "each"},
            {"label": "cheese", "product_id": k.cheese, "quantity": "40", "unit": "g"},
        ],
        tags=["snack"],
    )
    k.recipe(
        "Big bake",
        [
            {"label": "cheese", "product_id": k.cheese, "quantity": "40", "unit": "g"},
            {"label": "milk", "product_id": k.milk, "quantity": "1", "unit": "l"},
        ],
    )
    result = k.suggestions(mode="make_now")

    def mine(items: list[dict[str, Any]]) -> list[str]:
        return [r["title"] for r in items if r["source"] == "household"]

    assert mine(result["can_make_now"]) == ["Toast", "Pancakes"]  # snacks first
    assert mine(result["almost"]) == ["Cheese toast", "Cheese omelette"]
    assert next(r for r in result["almost"] if r["title"] == "Cheese toast")["missing"] == [
        "cheese"
    ]
    cheese = next(u for u in result["unlocks"] if u["product_id"] == k.cheese)
    assert cheese["unlocks"] == 2
    assert cheese["label"] == "Cheese"
    assert count(db, ShoppingItem) == 0  # never edits the list


def test_use_up_ranks_by_picked_items_then_tier_then_expiry(k: Kitchen) -> None:
    k.stock(k.eggs, "6", "each", expires_on="2027-01-10")
    k.stock(k.milk, "1", "l", expires_on="2026-12-28")
    k.stock(k.flour, "1", "kg")
    leftover = k.api.post(
        f"{k.base}/leftovers", {"name": "Rice", "location_id": k.fridge}, headers=key()
    ).json()["product"]["id"]
    k.recipe(
        "Custard",
        [
            {"label": "eggs", "product_id": k.eggs, "quantity": "2", "unit": "each"},
            {"label": "milk", "product_id": k.milk, "quantity": "500", "unit": "ml"},
        ],
    )
    k.recipe(
        "Milk only", [{"label": "milk", "product_id": k.milk, "quantity": "200", "unit": "ml"}]
    )
    k.recipe(
        "Eggs only", [{"label": "eggs", "product_id": k.eggs, "quantity": "2", "unit": "each"}]
    )
    k.recipe(
        "Eggs and cheese",
        [
            {"label": "eggs", "product_id": k.eggs, "quantity": "2", "unit": "each"},
            {"label": "cheese", "product_id": k.cheese, "quantity": "10", "unit": "g"},
        ],
    )
    k.recipe("Fried rice", [{"label": "rice", "product_id": leftover}])
    result = k.suggestions(mode="use_up", product_ids=[k.eggs, k.milk, leftover])
    titles = [r["title"] for r in result["ranked"] if r["source"] == "household"]
    # Two picked items first; then one-item recipes by tier, then earliest expiry.
    assert titles[0] == "Custard"
    assert titles.index("Milk only") < titles.index("Eggs only")  # milk expires sooner
    assert titles.index("Eggs only") < titles.index("Eggs and cheese")  # tier
    assert "Fried rice" in titles  # leftovers count
    assert "Pancakes" not in titles


# ---- starters ------------------------------------------------------------------------------


def test_starters_list_and_search(k: Kitchen, client: Any) -> None:
    items = k.api.get("/starter-recipes").json()["items"]
    assert len(items) == 42
    snacks = k.api.get("/starter-recipes", tag="snack").json()["items"]
    assert any(s["slug"] == "peanut-butter-banana-and-cinnamon-toast" for s in snacks)
    found = k.api.get("/starter-recipes", search="tinga").json()["items"]
    assert [s["slug"] for s in found] == ["chicken-tinga-quesadillas"]


def test_starter_matches_copy_and_links(k: Kitchen) -> None:
    garlic = k.product("Garlic", "each")
    k.product("Soy sauce", "ml")
    k.stock(garlic, "5", "each")
    detail = k.api.get(f"{k.base}/starter-recipes/cumin-beef-with-onions").json()
    labels = [i["label"] for i in detail["starter"]["ingredients"]]
    matches = {labels[m["index"]]: (m["product_name"], m["kind"]) for m in detail["matches"]}
    assert matches["garlic cloves"] == ("Garlic", "partial")
    assert matches["light soy sauce"] == ("Soy sauce", "partial")
    assert matches["salt"] == (None, "staple")
    assert matches["flank steak"] == (None, "none")
    assert detail["availability"]["tier"] == "needs_more"
    assert detail["copied_recipe_id"] is None

    sauce = k.api.post(f"{k.base}/starter-recipes/tomato-free-habanero-hot-sauce/copy", {})
    assert sauce.status_code == 201, sauce.text
    tacos = k.api.post(f"{k.base}/starter-recipes/carne-asada-tacos-with-habanero-sauce/copy", {})
    assert tacos.status_code == 201, tacos.text
    body = tacos.json()
    assert body["source"] == "starter"
    assert body["source_ref"] == "carne-asada-tacos-with-habanero-sauce"
    garlic_line = next(i for i in body["ingredients"] if i["label"] == "minced garlic cloves")
    assert garlic_line["product_id"] == garlic
    habanero = next(i for i in body["ingredients"] if i["label"] == "habanero sauce")
    assert habanero["linked_recipe_id"] == sauce.json()["id"]
    assert "References:" in (body["description"] or "")
    again = k.api.post(f"{k.base}/starter-recipes/carne-asada-tacos-with-habanero-sauce/copy", {})
    assert again.status_code == 409
    assert again.json()["error"]["details"] == {"recipe_id": body["id"]}


def test_copy_with_explicit_mapping(k: Kitchen) -> None:
    detail = k.api.get(f"{k.base}/starter-recipes/peanut-butter-banana-and-cinnamon-toast").json()
    n = len(detail["starter"]["ingredients"])
    wrong = k.api.post(
        f"{k.base}/starter-recipes/peanut-butter-banana-and-cinnamon-toast/copy",
        {"products": [None]},
    )
    assert wrong.status_code == 422
    bread = k.product("Sandwich loaf", "each")
    products: list[str | None] = [bread] + [None] * (n - 1)
    copied = k.api.post(
        f"{k.base}/starter-recipes/peanut-butter-banana-and-cinnamon-toast/copy",
        {"products": products},
    )
    assert copied.status_code == 201
    assert copied.json()["ingredients"][0]["product_name"] == "Sandwich loaf"
    assert k.api.get(f"{k.base}/starter-recipes/nope").status_code == 404


def test_matching_starters_appear_in_make_now(k: Kitchen) -> None:
    for name, unit, qty in (
        ("Bread", "each", "4"),
        ("Peanut butter", "ml", "300"),
        ("Bananas", "each", "3"),
        ("Cinnamon", "ml", "50"),
    ):
        k.stock(k.product(name, unit), qty, unit)
    result = k.suggestions(mode="make_now")
    starter = next(
        r for r in result["can_make_now"] if r["id"] == "peanut-butter-banana-and-cinnamon-toast"
    )
    assert starter["source"] == "starter"
    assert starter["quick"] is True
    # Once copied, the starter no longer appears separately.
    k.api.post(f"{k.base}/starter-recipes/peanut-butter-banana-and-cinnamon-toast/copy", {})
    again = k.suggestions(mode="make_now")
    assert not any(
        r["id"] == "peanut-butter-banana-and-cinnamon-toast" for r in again["can_make_now"]
    )
    assert any(
        r["title"] == "Peanut butter, banana, and cinnamon toast" for r in again["can_make_now"]
    )


def test_viewing_and_previewing_never_change_stock(k: Kitchen, db: Session) -> None:
    k.stock(k.flour, "1", "kg")
    recipe = k.recipe(
        "Bread", [{"label": "flour", "product_id": k.flour, "quantity": "500", "unit": "g"}]
    )
    events = count(db, StockEvent)
    k.api.get(f"{k.base}/recipes/{recipe['id']}")
    k.preview(recipe)
    k.suggestions(mode="make_now")
    assert count(db, StockEvent) == events
    assert count(db, InventoryBatch) == 1


# ---- flavor map data (D45) -----------------------------------------------------------------


def test_cuisine_and_flavors_round_trip(k: Kitchen) -> None:
    recipe = k.recipe("Tacos", [], cuisine=" Mexican ", flavors=["Charred", "citrusy", "charred"])
    assert recipe["cuisine"] == "Mexican"
    assert recipe["flavors"] == ["charred", "citrusy"]
    updated = k.api.patch(
        f"{k.base}/recipes/{recipe['id']}",
        {"expected_version": 1, "cuisine": None, "flavors": ["smoky"]},
    ).json()
    assert (updated["cuisine"], updated["flavors"]) == (None, ["smoky"])
    listed = k.api.get(f"{k.base}/recipes").json()["items"][0]
    assert listed["flavors"] == ["smoky"]
    bad = k.api.post(f"{k.base}/recipes", {"title": "x", "flavors": ["not ok"]})
    assert bad.status_code == 422


def test_copied_starter_keeps_cuisine_and_flavors(k: Kitchen) -> None:
    copied = k.api.post(f"{k.base}/starter-recipes/mapo-tofu-with-ground-pork/copy", {}).json()
    assert copied["cuisine"] == "Chinese"
    assert copied["flavors"] == ["numbing", "saucy", "spicy"]


def test_craving_and_flavor_filters_rank_by_tier(k: Kitchen) -> None:
    k.stock(k.eggs, "6", "each")
    k.recipe(
        "Spicy eggs",
        [{"label": "eggs", "product_id": k.eggs, "quantity": "2", "unit": "each"}],
        flavors=["spicy"],
        cuisine="Korean BBQ",
    )
    k.recipe(
        "Spicy cheese bake",
        [{"label": "cheese", "product_id": k.cheese, "quantity": "100", "unit": "g"}],
        flavors=["spicy"],
    )
    by_flavor = k.suggestions(flavor="spicy")
    mine = [r["title"] for r in by_flavor["ranked"] if r["source"] == "household"]
    assert mine == ["Spicy eggs", "Spicy cheese bake"]  # can make now before almost
    assert all("spicy" in r["flavors"] for r in by_flavor["ranked"])
    assert any(r["id"] == "mapo-tofu-with-ground-pork" for r in by_flavor["ranked"])
    craving = k.suggestions(q="spicy eggs")
    assert [r["title"] for r in craving["ranked"]] == ["Spicy eggs"]
    by_cuisine = k.suggestions(q="korean bbq")
    assert "Spicy eggs" in [r["title"] for r in by_cuisine["ranked"]]
    assert k.suggestions(q="zzzz")["ranked"] == []

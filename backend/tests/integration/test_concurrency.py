"""Acceptance A06 and A07 (concurrent parts): row locks and idempotency under real
concurrency against PostgreSQL.

Two styles: racing threads (repeated so the requests genuinely overlap), and forced
overlap, where the test holds a lock or an in-flight claim open in a raw session and
proves the second request waits instead of slipping through.
"""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from functools import partial
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.models import InventoryBatch, StockEvent
from app.schemas.inventory import StockInRequest
from app.services.idempotency import IdempotencyScope, claim, request_hash, store
from tests.helpers import Account, Api, FakeClock, make_account

ROUNDS = 5


def run_parallel(*calls: Callable[[], Response]) -> list[Response]:
    barrier = threading.Barrier(len(calls))
    results: list[Response | BaseException | None] = [None] * len(calls)

    def worker(i: int, call: Callable[[], Response]) -> None:
        try:
            barrier.wait(timeout=10)
            results[i] = call()
        except BaseException as exc:  # surfaced below
            results[i] = exc

    threads = [threading.Thread(target=worker, args=(i, c)) for i, c in enumerate(calls)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    out: list[Response] = []
    for r in results:
        if not isinstance(r, Response):
            raise AssertionError(f"worker failed: {r!r}")
        out.append(r)
    return out


class Setup:
    def __init__(self, app: FastAPI, db: Session) -> None:
        self.account: Account = make_account(db, email="race@example.test")
        self.clients = [TestClient(app, base_url="http://localhost") for _ in range(2)]
        self.apis = [Api(c) for c in self.clients]
        for api in self.apis:
            api.login(self.account.email)
        self.base = f"/households/{self.account.household.id}"
        a = self.apis[0]
        self.location = a.post(
            f"{self.base}/locations", {"name": "Pantry", "kind": "pantry"}
        ).json()["id"]
        self.product = a.post(f"{self.base}/products", {"name": "Rice", "base_unit": "g"}).json()[
            "id"
        ]

    def stock_body(self, grams: str = "1000") -> dict[str, Any]:
        return {
            "product_id": self.product,
            "location_id": self.location,
            "quantity": grams,
            "unit": "g",
        }

    def stock(self, grams: str = "1000") -> str:
        response = self.apis[0].post(
            f"{self.base}/batches",
            self.stock_body(grams),
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        assert response.status_code == 201, response.text
        batch_id: str = response.json()["batches"][0]["id"]
        return batch_id

    def consume(self, api: Api, batch_id: str, grams: str, version: int = 1) -> Response:
        return api.post(
            f"{self.base}/batches/{batch_id}/consume",
            {"quantity": grams, "unit": "g", "expected_version": version},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )

    def close(self) -> None:
        for c in self.clients:
            c.close()


@pytest.fixture
def setup(app: FastAPI, db: Session) -> Any:
    s = Setup(app, db)
    yield s
    s.close()


def test_parallel_consumers_at_most_one_wins(setup: Setup, db: Session) -> None:
    """A06: two consumers each take 800 g of 1000 g at the same moment."""
    for _ in range(ROUNDS):
        batch_id = setup.stock()
        a, b = setup.apis
        results = run_parallel(
            partial(setup.consume, a, batch_id, "800"), partial(setup.consume, b, batch_id, "800")
        )
        assert sorted(r.status_code for r in results) == [200, 409]
        loser = next(r for r in results if r.status_code == 409)
        assert loser.json()["error"]["code"] in {"STALE_BATCH_VERSION", "INSUFFICIENT_STOCK"}
        db.expire_all()
        batch = db.get(InventoryBatch, uuid.UUID(batch_id))
        assert batch is not None
        assert str(batch.quantity_remaining) == "200.000000"
        consumes = db.scalar(
            select(func.count())
            .select_from(StockEvent)
            .where(StockEvent.batch_id == batch.id, StockEvent.event_type == "consume")
        )
        assert consumes == 1  # no extra event, never negative


def test_row_lock_blocks_second_writer(setup: Setup, engine: Engine) -> None:
    """A writer holding FOR UPDATE makes a concurrent consume wait, then it proceeds."""
    batch_id = setup.stock()
    holder = Session(engine)
    holder.execute(
        select(InventoryBatch).where(InventoryBatch.id == uuid.UUID(batch_id)).with_for_update()
    )
    result: list[Response] = []
    thread = threading.Thread(
        target=lambda: result.append(setup.consume(setup.apis[1], batch_id, "100"))
    )
    thread.start()
    time.sleep(0.5)
    assert thread.is_alive(), "consume should be blocked on the row lock"
    holder.rollback()  # release without changing anything
    holder.close()
    thread.join(timeout=10)
    assert result[0].status_code == 200
    assert result[0].json()["batch"]["quantity_remaining"] == "900.000000"


def test_concurrent_identical_stock_in_applies_once(setup: Setup, db: Session) -> None:
    """A07: two identical requests with one key, at the same moment, apply once."""
    for _ in range(ROUNDS):
        idem = {"Idempotency-Key": str(uuid.uuid4())}
        body = setup.stock_body()
        before = db.scalar(select(func.count()).select_from(InventoryBatch))
        a, b = setup.apis
        url = f"{setup.base}/batches"
        results = run_parallel(
            partial(a.post, url, body, headers=idem), partial(b.post, url, body, headers=idem)
        )
        assert [r.status_code for r in results] == [201, 201]
        assert results[0].json() == results[1].json()
        assert sum(r.headers.get("idempotent-replayed") == "true" for r in results) == 1
        assert db.scalar(select(func.count()).select_from(InventoryBatch)) == (before or 0) + 1


def test_duplicate_waits_for_in_flight_claim(
    setup: Setup, engine: Engine, clock: FakeClock
) -> None:
    """While the first request's claim is uncommitted, a duplicate blocks; once the
    first commits, the duplicate replays its stored response without re-running."""
    key = uuid.uuid4()
    body = setup.stock_body()
    payload = {"body": StockInRequest.model_validate(body).model_dump(mode="json")}
    scope = IdempotencyScope(setup.account.household.id, setup.account.user.id, "stock_in", key)

    first = Session(engine)
    assert claim(first, scope, request_hash(payload), clock()) is None  # we own the key
    result: list[Response] = []
    thread = threading.Thread(
        target=lambda: result.append(
            setup.apis[1].post(f"{setup.base}/batches", body, headers={"Idempotency-Key": str(key)})
        )
    )
    thread.start()
    time.sleep(0.5)
    assert thread.is_alive(), "duplicate should wait for the in-flight claim"
    store(first, scope, 201, {"marker": "first request's response"})
    first.commit()
    first.close()
    thread.join(timeout=10)
    assert result[0].status_code == 201
    assert result[0].json() == {"marker": "first request's response"}
    assert result[0].headers["idempotent-replayed"] == "true"


def test_rolled_back_claim_lets_duplicate_run(
    setup: Setup, engine: Engine, clock: FakeClock, db: Session
) -> None:
    """If the first request fails and rolls back, the waiting duplicate does the work."""
    key = uuid.uuid4()
    body = setup.stock_body()
    payload = {"body": StockInRequest.model_validate(body).model_dump(mode="json")}
    scope = IdempotencyScope(setup.account.household.id, setup.account.user.id, "stock_in", key)
    first = Session(engine)
    assert claim(first, scope, request_hash(payload), clock()) is None
    result: list[Response] = []
    thread = threading.Thread(
        target=lambda: result.append(
            setup.apis[1].post(f"{setup.base}/batches", body, headers={"Idempotency-Key": str(key)})
        )
    )
    thread.start()
    time.sleep(0.5)
    assert thread.is_alive()
    first.rollback()
    first.close()
    thread.join(timeout=10)
    assert result[0].status_code == 201
    assert "idempotent-replayed" not in result[0].headers
    assert db.scalar(select(func.count()).select_from(InventoryBatch)) == 1


def test_concurrent_moves_never_duplicate_stock(setup: Setup, db: Session) -> None:
    batch_id = setup.stock()
    a, b = setup.apis
    other = a.post(f"{setup.base}/locations", {"name": "Fridge", "kind": "fridge"}).json()["id"]

    def move(api: Api) -> Response:
        return api.post(
            f"{setup.base}/batches/{batch_id}/move",
            {"all_remaining": True, "destination_location_id": other, "expected_version": 1},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )

    results = run_parallel(lambda: move(a), lambda: move(b))
    assert sorted(r.status_code for r in results) == [200, 409]
    active = db.scalars(select(InventoryBatch).where(InventoryBatch.status == "active")).all()
    assert len(active) == 1
    assert str(active[0].quantity_remaining) == "1000.000000"


def test_parallel_checkouts_of_one_item_stock_once(setup: Setup, db: Session) -> None:
    """A14: two people check out the same shopping item at once (different keys)."""
    from app.models import PurchaseReceipt

    a, b = setup.apis
    list_id = a.get(f"{setup.base}/shopping-lists").json()["items"][0]["id"]
    lbase = f"{setup.base}/shopping-lists/{list_id}"
    for _ in range(ROUNDS):
        item = a.post(f"{lbase}/items", {"product_id": setup.product}).json()
        body = {
            "lines": [
                {
                    "shopping_item_id": item["id"],
                    "expected_version": item["version"],
                    "location_id": setup.location,
                    "quantity": "500",
                    "unit": "g",
                }
            ]
        }

        def go(api: Api, body: dict[str, Any] = body) -> Response:
            return api.post(
                f"{lbase}/checkout", body, headers={"Idempotency-Key": str(uuid.uuid4())}
            )

        results = run_parallel(partial(go, a), partial(go, b))
        assert sorted(r.status_code for r in results) == [200, 409]
        loser = next(r for r in results if r.status_code == 409)
        assert loser.json()["error"]["code"] in {"STALE_ITEM_VERSION", "CONFLICT"}
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(PurchaseReceipt)) == ROUNDS
    assert (
        db.scalar(
            select(func.count())
            .select_from(InventoryBatch)
            .where(InventoryBatch.product_id == uuid.UUID(setup.product))
        )
        == ROUNDS
    )


def test_parallel_cooks_never_overdraw(setup: Setup, db: Session) -> None:
    """A16: two people cook the same recipe from one package at once."""
    from app.models import RecipeCook

    a, b = setup.apis
    recipe = a.post(
        f"{setup.base}/recipes",
        {
            "title": "Rice bowl",
            "ingredients": [
                {"label": "rice", "product_id": setup.product, "quantity": "800", "unit": "g"}
            ],
        },
    ).json()
    for _ in range(ROUNDS):
        setup.stock("1000")
        preview = a.post(f"{setup.base}/recipes/{recipe['id']}/preview", {"servings": "4"}).json()
        allocations = [
            {
                "ingredient_id": ing["ingredient_id"],
                "batch_id": al["batch_id"],
                "quantity": al["quantity"],
                "expected_version": al["expected_version"],
            }
            for ing in preview["ingredients"]
            for al in ing["allocations"]
        ]
        body = {
            "recipe_version": recipe["version"],
            "servings": "4",
            "mode": "complete",
            "allocations": allocations,
        }

        def go(api: Api, body: dict[str, Any] = body) -> Response:
            return api.post(
                f"{setup.base}/recipes/{recipe['id']}/cook",
                body,
                headers={"Idempotency-Key": str(uuid.uuid4())},
            )

        results = run_parallel(partial(go, a), partial(go, b))
        assert sorted(r.status_code for r in results) == [200, 409]
        # Use up the rest so the next round starts clean.
        batch_id = allocations[0]["batch_id"]
        a.post(
            f"{setup.base}/batches/{batch_id}/consume",
            {"all_remaining": True, "expected_version": 2},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(RecipeCook)) == ROUNDS

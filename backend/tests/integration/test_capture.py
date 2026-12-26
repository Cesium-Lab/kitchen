"""Checkpoint 3 acceptance: A11 (barcode lookup), A28 (batch scanning), A29 (unknown
barcode, name fallback, match saved), A31 (leftovers and reminders), A32 (food finds)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.integrations.product_lookup import LookupResult, ProductCandidate
from app.main import create_app
from app.models import FoodFind, InventoryBatch, Product
from tests.conftest import make_settings
from tests.helpers import Account, Api, FakeClock, make_account

UPCA = "036000291452"  # synthetic valid UPC-A
UPCA_GTIN = "00036000291452"
EAN13 = "4006381333931"


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


class FakeLookup:
    source = "fake"

    def __init__(self, result: LookupResult) -> None:
        self.result = result
        self.calls: list[str] = []

    def lookup(self, gtin14: str) -> LookupResult:
        self.calls.append(gtin14)
        return self.result


FOUND = LookupResult(
    "found",
    ProductCandidate(
        name="Rolled oats", brand="Acme", quantity_text="500 g", source="fake", source_ref=UPCA_GTIN
    ),
)


class Home:
    def __init__(self, api: Api, account: Account) -> None:
        self.api = api
        self.account = account
        self.base = f"/households/{account.household.id}"
        self.fridge = self.make("/locations", {"name": "Fridge", "kind": "fridge"})
        self.pantry = self.make("/locations", {"name": "Pantry", "kind": "pantry"})

    def make(self, path: str, body: dict[str, Any]) -> str:
        response = self.api.post(f"{self.base}{path}", body)
        assert response.status_code == 201, response.text
        result: str = response.json()["id"]
        return result

    def product(self, name: str, **extra: Any) -> str:
        return self.make("/products", {"name": name, "base_unit": "g", **extra})


@pytest.fixture
def home(api: Api, db: Session) -> Home:
    account = make_account(db, email="home@example.test")
    api.login(account.email)
    return Home(api, account)


def lookup_client(
    engine: Engine, url: str, clock: FakeClock, fake: FakeLookup
) -> Iterator[tuple[FastAPI, TestClient]]:
    settings = make_settings(
        database_url=url, product_lookup_enabled=True, product_lookup_contact="t@example.test"
    )
    app = create_app(settings, engine=engine, clock=clock, product_lookup=fake)
    with TestClient(app, base_url="http://localhost") as client:
        yield app, client


# ---- A11: barcode lookup ---------------------------------------------------------------


def test_lookup_is_disabled_by_default(home: Home) -> None:
    body = home.api.get(f"{home.base}/barcodes/{UPCA}").json()
    assert body == {
        "normalized_barcode": UPCA_GTIN,
        "status": "disabled",
        "product": None,
        "candidate": None,
    }


def test_local_match_bypasses_provider(
    engine: Engine, migrated_database_url: str, clock: FakeClock, db: Session
) -> None:
    fake = FakeLookup(FOUND)
    for _, client in lookup_client(engine, migrated_database_url, clock, fake):
        account = make_account(db, email="local@example.test")
        api = Api(client)
        api.login(account.email)
        base = f"/households/{account.household.id}"
        api.post(f"{base}/products", {"name": "My oats", "base_unit": "g", "barcode": UPCA})
        body = api.get(f"{base}/barcodes/0{UPCA}").json()  # EAN-13 form of the same item
        assert body["status"] == "local"
        assert body["product"]["name"] == "My oats"
        assert fake.calls == []  # no network for known products


def test_provider_suggestion_is_cached(
    engine: Engine, migrated_database_url: str, clock: FakeClock, db: Session
) -> None:
    fake = FakeLookup(FOUND)
    for _, client in lookup_client(engine, migrated_database_url, clock, fake):
        account = make_account(db, email="cache@example.test")
        api = Api(client)
        api.login(account.email)
        base = f"/households/{account.household.id}"
        first = api.get(f"{base}/barcodes/{UPCA}").json()
        assert first["status"] == "provider"
        assert first["candidate"]["name"] == "Rolled oats"
        assert first["product"] is None  # a suggestion, not a saved product
        second = api.get(f"{base}/barcodes/{UPCA}").json()
        assert second["status"] == "cached"
        assert fake.calls == [UPCA_GTIN]
        clock.advance(timedelta(days=31))  # past the 30-day cache TTL (and the session)
        api.login(account.email)
        assert api.get(f"{base}/barcodes/{UPCA}").json()["status"] == "provider"
        assert len(fake.calls) == 2


@pytest.mark.parametrize(
    ("result", "status", "cached_calls"),
    [(LookupResult("not_found"), "not_found", 1), (LookupResult("unavailable"), "unavailable", 2)],
)
def test_not_found_cached_but_errors_retried(
    engine: Engine,
    migrated_database_url: str,
    clock: FakeClock,
    db: Session,
    result: LookupResult,
    status: str,
    cached_calls: int,
) -> None:
    fake = FakeLookup(result)
    for _, client in lookup_client(engine, migrated_database_url, clock, fake):
        account = make_account(db, email=f"{status}@example.test")
        api = Api(client)
        api.login(account.email)
        base = f"/households/{account.household.id}"
        assert api.get(f"{base}/barcodes/{UPCA}").json()["status"] == status
        assert api.get(f"{base}/barcodes/{UPCA}").json()["status"] == status
        assert len(fake.calls) == cached_calls


@pytest.mark.parametrize(
    ("code", "fragment"), [("036000291453", "check digit"), ("12345", "8, 12, 13 or 14")]
)
def test_bad_barcodes_rejected(home: Home, code: str, fragment: str) -> None:
    response = home.api.get(f"{home.base}/barcodes/{code}")
    assert response.status_code == 422
    assert fragment in response.text


def test_upce_format_hint(home: Home) -> None:
    home.product("Soda", barcode="042100005264")
    body = home.api.get(f"{home.base}/barcodes/04252614", format="upc_e").json()
    assert body["status"] == "local"
    assert body["product"]["name"] == "Soda"


# ---- A28 / A29: batch scanning ----------------------------------------------------------


def open_session(home: Home) -> str:
    response = home.api.post(f"{home.base}/scan-sessions")
    assert response.status_code == 201
    session_id: str = response.json()["id"]
    return session_id


def scan(home: Home, session_id: str, code: str, fmt: str | None = None) -> Response:
    body: dict[str, Any] = {"code": code} | ({"format": fmt} if fmt else {})
    return home.api.post(f"{home.base}/scan-sessions/{session_id}/items", body)


def test_batch_scan_review_and_commit(home: Home, db: Session) -> None:
    oats = home.product(
        "Oats", barcode=UPCA, package_quantity="500", default_location_id=home.pantry
    )
    sid = open_session(home)
    known = scan(home, sid, UPCA).json()
    assert known["product"]["id"] == oats
    assert known["quantity"] == "500.000000"  # prefilled from package size
    assert known["location_id"] == home.pantry
    assert known["ready"] is True
    again = scan(home, sid, "0" + UPCA).json()  # same item again (EAN-13 form)
    assert again["id"] == known["id"]
    assert again["count"] == 2
    unknown = scan(home, sid, EAN13).json()
    assert unknown["product"] is None
    assert unknown["lookup_status"] == "disabled"
    assert unknown["ready"] is False

    # The tray survives a reload; nothing is stocked yet.
    tray = home.api.get(f"{home.base}/scan-sessions/{sid}").json()
    assert [i["count"] for i in tray["items"]] == [2, 1]
    assert db.scalar(select(func.count()).select_from(InventoryBatch)) == 0

    blocked = home.api.post(f"{home.base}/scan-sessions/{sid}/commit", headers=key())
    assert blocked.status_code == 422
    assert blocked.json()["error"]["details"]["item_ids"] == [unknown["id"]]
    assert db.scalar(select(func.count()).select_from(InventoryBatch)) == 0

    # A29: unknown barcode -> user names it (new product without barcode) -> linked.
    named = home.product("Rye flour")
    patched = home.api.patch(
        f"{home.base}/scan-sessions/{sid}/items/{unknown['id']}",
        {
            "product_id": named,
            "quantity": "1",
            "unit": "kg",
            "location_id": home.pantry,
            "expires_on": "2027-06-01",
        },
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["ready"] is True

    idem = key()
    committed = home.api.post(f"{home.base}/scan-sessions/{sid}/commit", headers=idem)
    assert committed.status_code == 200, committed.text
    body = committed.json()
    assert body["session"]["status"] == "committed"
    assert len(body["batches"]) == 3  # 2 oats packages + 1 rye flour
    replay = home.api.post(f"{home.base}/scan-sessions/{sid}/commit", headers=idem)
    assert replay.json() == body
    assert db.scalar(select(func.count()).select_from(InventoryBatch)) == 3

    # The confirmed match was saved: the next scan resolves locally.
    db.expire_all()
    assert db.get(Product, uuid.UUID(named)).barcode == "0" + EAN13  # type: ignore[union-attr]
    later = scan(home, open_session(home), EAN13).json()
    assert later["product"]["name"] == "Rye flour"
    assert later["lookup_status"] == "local"
    # No package size or usual location: prefilled from the last stock-in instead.
    assert later["quantity"] == "1000.000000"
    assert later["location_id"] == home.pantry
    assert later["ready"] is True

    # A committed session accepts no more scans.
    assert scan(home, sid, UPCA).status_code == 409


def test_failed_commit_stocks_nothing(home: Home, db: Session) -> None:
    oats = home.product(
        "Oats", barcode=UPCA, default_location_id=home.pantry, package_quantity="500"
    )
    sid = open_session(home)
    scan(home, sid, UPCA)
    flour = home.product("Flour")
    item = scan(home, sid, EAN13).json()
    home.api.patch(
        f"{home.base}/scan-sessions/{sid}/items/{item['id']}",
        {"product_id": flour, "quantity": "1", "unit": "kg", "location_id": home.fridge},
    )
    home.api.delete(f"{home.base}/locations/{home.fridge}")  # becomes unusable before commit
    response = home.api.post(f"{home.base}/scan-sessions/{sid}/commit", headers=key())
    assert response.status_code == 422
    assert db.scalar(select(func.count()).select_from(InventoryBatch)) == 0  # oats rolled back too
    assert home.api.get(f"{home.base}/scan-sessions/{sid}").json()["status"] == "open"
    assert oats


def test_unknown_amount_items_and_removal(home: Home) -> None:
    spice = home.product("Spice")
    sid = open_session(home)
    item = scan(home, sid, EAN13).json()
    updated = home.api.patch(
        f"{home.base}/scan-sessions/{sid}/items/{item['id']}",
        {"product_id": spice, "quantity_mode": "unknown", "location_id": home.pantry},
    ).json()
    assert updated["ready"] is True
    assert updated["quantity"] is None
    assert home.api.delete(f"{home.base}/scan-sessions/{sid}/items/{item['id']}").status_code == 204
    assert home.api.get(f"{home.base}/scan-sessions/{sid}").json()["items"] == []
    empty = home.api.post(f"{home.base}/scan-sessions/{sid}/commit", headers=key())
    assert empty.status_code == 422


def test_linking_product_with_other_barcode_conflicts(home: Home) -> None:
    other = home.product("Other", barcode=UPCA)
    sid = open_session(home)
    item = scan(home, sid, EAN13).json()
    response = home.api.patch(
        f"{home.base}/scan-sessions/{sid}/items/{item['id']}", {"product_id": other}
    )
    assert response.status_code == 409


def test_abandon_session(home: Home) -> None:
    sid = open_session(home)
    assert home.api.delete(f"{home.base}/scan-sessions/{sid}").status_code == 204
    assert home.api.get(f"{home.base}/scan-sessions/{sid}").json()["status"] == "abandoned"
    assert scan(home, sid, UPCA).status_code == 409


def test_scan_sessions_are_household_scoped(home: Home, api: Api, db: Session) -> None:
    sid = open_session(home)
    api.post("/auth/logout")
    other = make_account(db, email="snoop@example.test")
    api.login(other.email)
    own = f"/households/{other.household.id}"
    assert api.get(f"{own}/scan-sessions/{sid}").status_code == 404
    assert api.post(f"{own}/scan-sessions/{sid}/items", {"code": UPCA}).status_code == 404
    assert api.post(f"{own}/scan-sessions/{sid}/commit", headers=key()).status_code == 404


# ---- A31: leftovers and reminders ---------------------------------------------------------


def leftover(home: Home, **body: Any) -> Response:
    payload = {"name": "Chili", "location_id": home.fridge} | body
    return home.api.post(f"{home.base}/leftovers", payload, headers=key())


def test_leftover_quick_add_and_reminders(home: Home, clock: FakeClock) -> None:
    # Fake clock 2026-12-26 12:00 UTC = 04:00 on the 26th in Los Angeles.
    created = leftover(home, remind_on="2026-12-27")
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["product"]["kind"] == "leftover"
    assert body["batch"]["quantity_mode"] == "unknown"
    assert body["batch"]["remind_on"] == "2026-12-27"
    reminders = home.api.get(f"{home.base}/reminders").json()
    assert reminders["due_count"] == 0
    assert [r["product_name"] for r in reminders["upcoming"]] == ["Chili"]

    clock.advance(timedelta(days=1))  # now the 27th locally
    reminders = home.api.get(f"{home.base}/reminders").json()
    assert reminders["due_count"] == 1
    assert reminders["due"][0]["location_name"] == "Fridge"
    assert home.api.get(f"{home.base}/dashboard").json()["reminders_due_count"] == 1

    # Snooze, then using it up clears the reminder.
    batch = body["batch"]
    snoozed = home.api.patch(
        f"{home.base}/batches/{batch['id']}", {"expected_version": 1, "remind_on": "2026-12-29"}
    )
    assert snoozed.status_code == 200
    assert home.api.get(f"{home.base}/reminders").json()["due_count"] == 0
    clock.advance(timedelta(days=3))
    assert home.api.get(f"{home.base}/reminders").json()["due_count"] == 1
    home.api.post(
        f"{home.base}/batches/{batch['id']}/consume",
        {"close_unknown": True, "expected_version": 2},
        headers=key(),
    )
    assert home.api.get(f"{home.base}/reminders").json()["due_count"] == 0


def test_reminder_uses_household_local_date(home: Home, clock: FakeClock) -> None:
    clock.now = clock.now.replace(hour=7, minute=30)  # 23:30 on the 25th in Los Angeles
    leftover(home, remind_on="2026-12-26")
    assert home.api.get(f"{home.base}/reminders").json()["due_count"] == 0
    clock.advance(timedelta(minutes=31))  # 00:01 on the 26th locally
    assert home.api.get(f"{home.base}/reminders").json()["due_count"] == 1


def test_leftover_reuses_product_by_name(home: Home, db: Session) -> None:
    leftover(home, name="Fried rice", quantity_mode="measured", quantity="300", unit="g")
    second = leftover(home, name="fried RICE", quantity_mode="measured", quantity="200", unit="g")
    assert second.status_code == 201
    assert (
        db.scalar(select(func.count()).select_from(Product).where(Product.kind == "leftover")) == 1
    )
    rows = home.api.get(f"{home.base}/inventory").json()["items"]
    assert rows[0]["package_count"] == 2
    mismatch = leftover(home, name="Fried rice", quantity_mode="measured", quantity="1", unit="cup")
    assert mismatch.status_code == 422


def test_leftover_validation_and_scope(home: Home, db: Session) -> None:
    assert leftover(home, quantity_mode="measured").status_code == 422
    assert leftover(home, quantity="1", unit="g").status_code == 422  # unknown mode with amount
    other = make_account(db, email="neighbour@example.test")
    from sqlalchemy import text

    foreign = db.execute(
        text(
            "INSERT INTO locations (household_id, name, kind) "
            "VALUES (:h, 'X', 'other') RETURNING id"
        ),
        {"h": other.household.id},
    ).scalar_one()
    db.commit()
    assert leftover(home, location_id=str(foreign)).status_code == 404


# ---- A32: food finds -------------------------------------------------------------------


def find(home: Home, **body: Any) -> Response:
    payload = {
        "title": "Pizza at the CS lounge",
        "location_text": "Gates 1st floor",
        "starts_at": "2026-12-26T20:00:00Z",
    } | body
    return home.api.post(f"{home.base}/food-finds", payload)


def test_food_find_capture_and_lists(home: Home, clock: FakeClock, db: Session) -> None:
    # Clock: 12:00 UTC on 26 Dec (04:00 local). 20:00 UTC = 12:00 local today.
    today = find(home)
    assert today.status_code == 201, today.text
    assert today.json()["happening_now"] is False
    tomorrow = find(home, title="Bagels", starts_at="2026-12-27T17:00:00Z")
    upcoming = home.api.get(f"{home.base}/food-finds").json()["items"]
    assert [f["title"] for f in upcoming] == ["Pizza at the CS lounge", "Bagels"]
    dash = home.api.get(f"{home.base}/dashboard").json()
    assert [f["title"] for f in dash["food_finds_today"]] == ["Pizza at the CS lounge"]

    clock.advance(timedelta(hours=8, minutes=30))  # 20:30 UTC: pizza is on
    assert home.api.get(f"{home.base}/food-finds").json()["items"][0]["happening_now"] is True
    clock.advance(timedelta(hours=4))  # past the default 3 h window
    titles = [f["title"] for f in home.api.get(f"{home.base}/food-finds").json()["items"]]
    assert titles == ["Bagels"]
    recent = [
        f["title"] for f in home.api.get(f"{home.base}/food-finds", scope="recent").json()["items"]
    ]
    assert "Pizza at the CS lounge" in recent

    attended = home.api.patch(
        f"{home.base}/food-finds/{tomorrow.json()['id']}", {"status": "attended"}
    )
    assert attended.json()["status"] == "attended"
    assert home.api.get(f"{home.base}/food-finds").json()["items"] == []
    assert home.api.delete(f"{home.base}/food-finds/{tomorrow.json()['id']}").status_code == 204
    assert db.scalar(select(func.count()).select_from(InventoryBatch)) == 0  # never creates stock
    assert (
        db.scalar(select(func.count()).select_from(FoodFind).where(FoodFind.archived_at.is_(None)))
        == 1
    )


@pytest.mark.parametrize(
    "body",
    [
        {"title": ""},
        {"ends_at": "2026-12-26T19:00:00Z"},
        {"starts_at": "not a time"},
        {"location_text": ""},
    ],
)
def test_food_find_validation(home: Home, body: dict[str, Any]) -> None:
    assert find(home, **body).status_code == 422


def test_food_finds_household_scoped(home: Home, api: Api, db: Session) -> None:
    fid = find(home).json()["id"]
    api.post("/auth/logout")
    other = make_account(db, email="lurker@example.test")
    api.login(other.email)
    own = f"/households/{other.household.id}"
    assert api.get(f"{own}/food-finds").json()["items"] == []
    assert api.patch(f"{own}/food-finds/{fid}", {"status": "dismissed"}).status_code == 404
    assert api.delete(f"{own}/food-finds/{fid}").status_code == 404


# ---- dashboard -----------------------------------------------------------------------------


def test_dashboard_summary(home: Home) -> None:
    oats = home.product("Oats")
    home.api.post(
        f"{home.base}/batches",
        {
            "product_id": oats,
            "location_id": home.pantry,
            "quantity": "1",
            "unit": "kg",
            "expires_on": "2026-12-24",
        },
        headers=key(),
    )
    home.api.post(
        f"{home.base}/batches",
        {"product_id": oats, "location_id": home.pantry, "quantity_mode": "unknown"},
        headers=key(),
    )
    dash = home.api.get(f"{home.base}/dashboard").json()
    assert dash["products_in_stock"] == 1
    assert dash["active_packages"] == 2
    assert dash["unknown_amount_packages"] == 1
    assert dash["expiry_counts"]["past"] == 1
    assert dash["expiry_counts"]["unknown"] == 1
    assert [e["product_name"] for e in dash["expiring_soon"]] == ["Oats"]


# ---- food find photos (D37) --------------------------------------------------------------

import io as _io  # noqa: E402

from PIL import Image as _Image  # noqa: E402

from app.models import FoodFindImage  # noqa: E402


def photo_bytes(fmt: str = "PNG", size: tuple[int, int] = (120, 90)) -> bytes:
    out = _io.BytesIO()
    _Image.new("RGB", size, (30, 160, 90)).save(out, format=fmt)
    return out.getvalue()


def upload(
    home: Home, find_id: str, data: bytes, name: str = "pizza.png", ctype: str = "image/png"
) -> Response:
    return home.api.client.post(
        f"/api/v1{home.base}/food-finds/{find_id}/images",
        files={"file": (name, data, ctype)},
        headers={"Origin": "http://localhost:8080", "X-CSRF-Token": home.api.csrf or ""},
    )


def test_food_find_photo_lifecycle(home: Home, api: Api, db: Session) -> None:
    fid = find(home).json()["id"]
    uploaded = upload(home, fid, photo_bytes())
    assert uploaded.status_code == 201, uploaded.text
    image = uploaded.json()
    assert image["url"] == f"/api/v1/food-find-images/{image['id']}"
    assert (image["width"], image["height"]) == (120, 90)
    listed = home.api.get(f"{home.base}/food-finds").json()["items"][0]
    assert [i["id"] for i in listed["images"]] == [image["id"]]

    got = home.api.client.get(image["url"])
    assert got.status_code == 200
    assert got.headers["content-type"] == "image/jpeg"
    assert got.headers["x-content-type-options"] == "nosniff"
    assert got.content[:3] == b"\xff\xd8\xff"  # re-encoded JPEG, not what was sent

    # Any signed-in user can view it, even from another household...
    api.post("/auth/logout")
    other = make_account(db, email="classmate@example.test")
    api.login(other.email)
    assert api.client.get(image["url"]).status_code == 200
    # ...but cannot add or delete photos on a find that isn't theirs.
    own = f"/households/{other.household.id}"
    assert (
        api.client.post(
            f"/api/v1{own}/food-finds/{fid}/images",
            files={"file": ("x.png", photo_bytes(), "image/png")},
            headers={"Origin": "http://localhost:8080", "X-CSRF-Token": api.csrf or ""},
        ).status_code
        == 404
    )
    assert api.delete(f"{own}/food-finds/{fid}/images/{image['id']}").status_code == 404

    # Signed out: no access.
    api.post("/auth/logout")
    assert api.client.get(image["url"]).status_code == 401

    # The owning household can delete it.
    home.api.login(home.account.email)
    assert home.api.delete(f"{home.base}/food-finds/{fid}/images/{image['id']}").status_code == 204
    assert home.api.client.get(image["url"]).status_code == 404
    assert db.scalar(select(func.count()).select_from(FoodFindImage)) == 0


def test_photo_validation_and_limits(home: Home) -> None:
    fid = find(home).json()["id"]
    svg = b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>"
    rejected = upload(home, fid, svg, "evil.svg", "image/svg+xml")
    assert rejected.status_code == 422
    assert rejected.json()["error"]["details"] == {"field": "file"}
    assert upload(home, fid, b"x" * (8 * 1024 * 1024 + 10)).status_code == 413
    for _ in range(4):
        assert upload(home, fid, photo_bytes("JPEG")).status_code == 201
    fifth = upload(home, fid, photo_bytes())
    assert fifth.status_code == 409
    assert "at most 4" in fifth.json()["error"]["message"]


def test_photo_upload_requires_csrf(home: Home) -> None:
    fid = find(home).json()["id"]
    response = home.api.client.post(
        f"/api/v1{home.base}/food-finds/{fid}/images",
        files={"file": ("p.png", photo_bytes(), "image/png")},
        headers={"Origin": "http://localhost:8080"},
    )
    assert response.status_code == 403


def test_photo_upload_to_unknown_find(home: Home) -> None:
    assert upload(home, str(uuid.uuid4()), photo_bytes()).status_code == 404

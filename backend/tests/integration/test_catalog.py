"""Households, locations, categories and products (Checkpoint 1)."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from tests.helpers import Account, Api, make_account

UPC_A = "036000291452"  # valid check digit (synthetic test value)
EAN_13 = "4006381333931"


@pytest.fixture
def owner(api: Api, db: Session) -> Account:
    account = make_account(db, email="owner@example.test")
    assert api.login(account.email).status_code == 200
    return account


def h(account: Account, path: str = "") -> str:
    return f"/households/{account.household.id}{path}"


# ---- households ----------------------------------------------------------------------


def test_list_and_read_household(api: Api, owner: Account) -> None:
    listing = api.get("/households").json()
    assert listing == {
        "items": [{"id": str(owner.household.id), "name": "Test Household", "role": "owner"}],
        "next_cursor": None,
    }
    detail = api.get(h(owner)).json()
    assert detail["timezone"] == "America/Los_Angeles"
    assert detail["currency"] == "USD"
    assert detail["expiry_warning_days"] == 7


def test_owner_updates_settings(api: Api, owner: Account) -> None:
    response = api.patch(
        h(owner), {"name": "  Flat 3 ", "timezone": "Europe/Berlin", "expiry_warning_days": 3}
    )
    assert response.status_code == 200
    assert response.json()["name"] == "Flat 3"
    assert response.json()["timezone"] == "Europe/Berlin"
    assert api.get(h(owner)).json()["expiry_warning_days"] == 3


@pytest.mark.parametrize(
    "body",
    [
        {"timezone": "Mars/Olympus_Mons"},
        {"currency": "usd"},
        {"expiry_warning_days": 61},
        {"name": ""},
        {"unknown_field": 1},
    ],
)
def test_household_update_validation(api: Api, owner: Account, body: dict[str, object]) -> None:
    response = api.patch(h(owner), body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_member_cannot_edit_household_settings(api: Api, db: Session) -> None:
    owner = make_account(db, email="o@example.test")
    member = make_account(db, email="m@example.test", role="member", household=owner.household)
    api.login(member.email)
    assert api.get(h(member)).json()["role"] == "member"
    response = api.patch(h(member), {"name": "Mine now"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    # Members still manage the catalog.
    created = api.post(h(member, "/locations"), {"name": "Pantry", "kind": "pantry"})
    assert created.status_code == 201


# ---- locations & categories ------------------------------------------------------------


def test_location_lifecycle(api: Api, owner: Account) -> None:
    created = api.post(h(owner, "/locations"), {"name": " Fridge ", "kind": "fridge"})
    assert created.status_code == 201
    location = created.json()
    assert location["name"] == "Fridge"
    assert location["archived_at"] is None

    renamed = api.patch(h(owner, f"/locations/{location['id']}"), {"name": "Main fridge"})
    assert renamed.json()["name"] == "Main fridge"
    assert renamed.json()["kind"] == "fridge"

    assert api.delete(h(owner, f"/locations/{location['id']}")).status_code == 204
    assert api.delete(h(owner, f"/locations/{location['id']}")).status_code == 204  # idempotent
    assert api.get(h(owner, "/locations")).json()["items"] == []
    archived = api.get(h(owner, "/locations"), include_archived=True).json()["items"]
    assert [loc["name"] for loc in archived] == ["Main fridge"]
    assert archived[0]["archived_at"] is not None


def test_names_unique_case_insensitively(api: Api, owner: Account) -> None:
    assert api.post(h(owner, "/categories"), {"name": "Dairy"}).status_code == 201
    duplicate = api.post(h(owner, "/categories"), {"name": "dAIRY"})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "ALREADY_EXISTS"
    other = api.post(h(owner, "/categories"), {"name": "Produce"}).json()
    clash = api.patch(h(owner, f"/categories/{other['id']}"), {"name": "DAIRY"})
    assert clash.status_code == 409


def test_same_name_allowed_in_other_household(api: Api, owner: Account, db: Session) -> None:
    api.post(h(owner, "/categories"), {"name": "Dairy"})
    other = make_account(db, email="other@example.test")
    api.login(other.email)
    assert api.post(h(other, "/categories"), {"name": "Dairy"}).status_code == 201


@pytest.mark.parametrize(
    "body",
    [
        {"name": "Garage", "kind": "garage"},
        {"name": "", "kind": "other"},
        {"name": "x" * 81, "kind": "other"},
        {"kind": "other"},
    ],
)
def test_location_validation(api: Api, owner: Account, body: dict[str, object]) -> None:
    assert api.post(h(owner, "/locations"), body).status_code == 422


def test_cursor_pagination_is_stable_and_complete(api: Api, owner: Account) -> None:
    names = [f"Shelf {i:02d}" for i in range(7)] + ["épicerie", "Épices", "apple"]
    for name in names:
        assert api.post(h(owner, "/categories"), {"name": name}).status_code == 201
    seen: list[str] = []
    cursor = None
    pages = 0
    while True:
        params = {"limit": 3} | ({"cursor": cursor} if cursor else {})
        page = api.get(h(owner, "/categories"), **params).json()
        seen.extend(item["name"] for item in page["items"])
        pages += 1
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert sorted(seen) == sorted(names)
    assert len(seen) == len(set(seen)) == len(names)
    assert pages == 4


def test_bad_cursor_and_limits(api: Api, owner: Account) -> None:
    assert api.get(h(owner, "/locations"), cursor="not-a-cursor").status_code == 422
    assert api.get(h(owner, "/locations"), limit=101).status_code == 422
    assert api.get(h(owner, "/locations"), limit=0).status_code == 422


# ---- products ----------------------------------------------------------------------------


def make_refs(api: Api, owner: Account) -> tuple[str, str]:
    category = api.post(h(owner, "/categories"), {"name": "Dairy"}).json()["id"]
    location = api.post(h(owner, "/locations"), {"name": "Fridge", "kind": "fridge"}).json()["id"]
    return category, location


def test_product_create_and_read(api: Api, owner: Account) -> None:
    category, location = make_refs(api, owner)
    response = api.post(
        h(owner, "/products"),
        {
            "name": "Whole milk",
            "brand": "  ",
            "barcode": UPC_A,
            "category_id": category,
            "base_unit": "ml",
            "default_location_id": location,
            "notes": "Synthetic",
        },
    )
    assert response.status_code == 201, response.text
    product = response.json()
    assert product["barcode"] == "00" + UPC_A  # canonical GTIN-14, leading zeros kept
    assert product["brand"] is None
    assert product["source"] == "manual"
    assert api.get(h(owner, f"/products/{product['id']}")).json() == product


@pytest.mark.parametrize(
    ("barcode", "reason"),
    [
        ("036000291453", "check digit"),
        ("12345", "8, 12, 13 or 14 digits"),
        ("03600029145A", "only digits"),
    ],
)
def test_product_barcode_validation(api: Api, owner: Account, barcode: str, reason: str) -> None:
    response = api.post(
        h(owner, "/products"), {"name": "X", "base_unit": "each", "barcode": barcode}
    )
    assert response.status_code == 422
    assert reason in response.text


def test_barcode_unique_across_formats_and_archive(api: Api, owner: Account) -> None:
    first = api.post(h(owner, "/products"), {"name": "Milk", "base_unit": "ml", "barcode": UPC_A})
    assert first.status_code == 201
    pid = first.json()["id"]
    # Same item written as EAN-13 (leading 0) collides with the UPC-A record.
    same = api.post(
        h(owner, "/products"), {"name": "Milk 2", "base_unit": "ml", "barcode": "0" + UPC_A}
    )
    assert same.status_code == 409
    assert same.json()["error"]["details"] == {"field": "barcode"}
    api.delete(h(owner, f"/products/{pid}"))
    archived_clash = api.post(
        h(owner, "/products"), {"name": "Milk 3", "base_unit": "ml", "barcode": UPC_A}
    )
    assert archived_clash.status_code == 409


def test_product_filters_and_search(api: Api, owner: Account) -> None:
    category, _ = make_refs(api, owner)
    api.post(
        h(owner, "/products"), {"name": "Whole milk", "base_unit": "ml", "category_id": category}
    )
    api.post(h(owner, "/products"), {"name": "Oat drink", "brand": "MILKY Co", "base_unit": "ml"})
    api.post(h(owner, "/products"), {"name": "100% rye flour", "base_unit": "g", "barcode": EAN_13})
    api.post(h(owner, "/products"), {"name": "Eggs", "base_unit": "each"})

    def names(**params: object) -> list[str]:
        return [p["name"] for p in api.get(h(owner, "/products"), **params).json()["items"]]

    assert names(search="milk") == ["Oat drink", "Whole milk"]  # name or brand, case-insensitive
    assert names(search="%") == ["100% rye flour"]  # LIKE wildcards are literal
    assert names(barcode=EAN_13) == ["100% rye flour"]
    assert names(category_id=category) == ["Whole milk"]
    assert api.get(h(owner, "/products"), barcode="999").status_code == 422


def test_product_update_patch_semantics(api: Api, owner: Account) -> None:
    category, location = make_refs(api, owner)
    pid = api.post(
        h(owner, "/products"),
        {
            "name": "Yogurt",
            "base_unit": "g",
            "category_id": category,
            "default_location_id": location,
        },
    ).json()["id"]
    partial = api.patch(h(owner, f"/products/{pid}"), {"brand": "Acme"}).json()
    assert partial["category_id"] == category  # untouched when omitted
    cleared = api.patch(h(owner, f"/products/{pid}"), {"category_id": None}).json()
    assert cleared["category_id"] is None
    assert cleared["brand"] == "Acme"
    assert api.patch(h(owner, f"/products/{pid}"), {"name": None}).status_code == 422
    assert api.patch(h(owner, f"/products/{pid}"), {"base_unit": "kg"}).status_code == 422


def test_archived_references_rejected_for_new_links(api: Api, owner: Account) -> None:
    category, _ = make_refs(api, owner)
    api.delete(h(owner, f"/categories/{category}"))
    response = api.post(
        h(owner, "/products"), {"name": "X", "base_unit": "g", "category_id": category}
    )
    assert response.status_code == 422
    assert "archived" in response.json()["error"]["message"]


def test_archiving_category_preserves_product_reference(api: Api, owner: Account) -> None:
    category, _ = make_refs(api, owner)
    pid = api.post(
        h(owner, "/products"), {"name": "X", "base_unit": "g", "category_id": category}
    ).json()["id"]
    api.delete(h(owner, f"/categories/{category}"))
    assert api.get(h(owner, f"/products/{pid}")).json()["category_id"] == category


def test_product_archive_and_restore(api: Api, owner: Account) -> None:
    pid = api.post(h(owner, "/products"), {"name": "Flour", "base_unit": "g"}).json()["id"]
    assert api.delete(h(owner, f"/products/{pid}")).status_code == 204
    assert api.get(h(owner, "/products")).json()["items"] == []
    assert api.get(h(owner, f"/products/{pid}")).json()["archived_at"] is not None
    restored = api.post(h(owner, f"/products/{pid}/restore"))
    assert restored.status_code == 200
    assert restored.json()["archived_at"] is None
    assert [p["id"] for p in api.get(h(owner, "/products")).json()["items"]] == [pid]

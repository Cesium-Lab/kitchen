"""Acceptance A02: unauthenticated access and cross-household isolation.

Shopping/checkout and recipe/cook cross-tenant cases are at the end.
"""

from __future__ import annotations

import re
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.helpers import ORIGIN, Api, make_account

ANY = "00000000-0000-4000-8000-000000000000"

BUSINESS_ENDPOINTS: list[tuple[str, str]] = [
    ("GET", "/api/v1/auth/me"),
    ("POST", "/api/v1/auth/logout"),
    ("GET", "/api/v1/households"),
    ("GET", f"/api/v1/households/{ANY}"),
    ("PATCH", f"/api/v1/households/{ANY}"),
    ("GET", f"/api/v1/households/{ANY}/locations"),
    ("POST", f"/api/v1/households/{ANY}/locations"),
    ("PATCH", f"/api/v1/households/{ANY}/locations/{ANY}"),
    ("DELETE", f"/api/v1/households/{ANY}/locations/{ANY}"),
    ("GET", f"/api/v1/households/{ANY}/categories"),
    ("POST", f"/api/v1/households/{ANY}/categories"),
    ("PATCH", f"/api/v1/households/{ANY}/categories/{ANY}"),
    ("DELETE", f"/api/v1/households/{ANY}/categories/{ANY}"),
    ("GET", f"/api/v1/households/{ANY}/products"),
    ("POST", f"/api/v1/households/{ANY}/products"),
    ("GET", f"/api/v1/households/{ANY}/products/{ANY}"),
    ("PATCH", f"/api/v1/households/{ANY}/products/{ANY}"),
    ("DELETE", f"/api/v1/households/{ANY}/products/{ANY}"),
    ("POST", f"/api/v1/households/{ANY}/products/{ANY}/restore"),
    ("GET", f"/api/v1/households/{ANY}/inventory"),
    ("GET", f"/api/v1/households/{ANY}/batches"),
    ("POST", f"/api/v1/households/{ANY}/batches"),
    ("GET", f"/api/v1/households/{ANY}/batches/{ANY}"),
    ("PATCH", f"/api/v1/households/{ANY}/batches/{ANY}"),
    ("POST", f"/api/v1/households/{ANY}/batches/{ANY}/consume"),
    ("POST", f"/api/v1/households/{ANY}/batches/{ANY}/discard"),
    ("POST", f"/api/v1/households/{ANY}/batches/{ANY}/move"),
    ("POST", f"/api/v1/households/{ANY}/batches/{ANY}/correct"),
    ("GET", f"/api/v1/households/{ANY}/events"),
    ("GET", f"/api/v1/households/{ANY}/barcodes/{ANY}"),
    ("POST", f"/api/v1/households/{ANY}/scan-sessions"),
    ("GET", f"/api/v1/households/{ANY}/scan-sessions/{ANY}"),
    ("DELETE", f"/api/v1/households/{ANY}/scan-sessions/{ANY}"),
    ("POST", f"/api/v1/households/{ANY}/scan-sessions/{ANY}/items"),
    ("PATCH", f"/api/v1/households/{ANY}/scan-sessions/{ANY}/items/{ANY}"),
    ("DELETE", f"/api/v1/households/{ANY}/scan-sessions/{ANY}/items/{ANY}"),
    ("POST", f"/api/v1/households/{ANY}/scan-sessions/{ANY}/commit"),
    ("POST", f"/api/v1/households/{ANY}/leftovers"),
    ("GET", f"/api/v1/households/{ANY}/reminders"),
    ("GET", f"/api/v1/households/{ANY}/food-finds"),
    ("POST", f"/api/v1/households/{ANY}/food-finds"),
    ("PATCH", f"/api/v1/households/{ANY}/food-finds/{ANY}"),
    ("DELETE", f"/api/v1/households/{ANY}/food-finds/{ANY}"),
    ("GET", f"/api/v1/households/{ANY}/dashboard"),
    ("POST", f"/api/v1/households/{ANY}/food-finds/{ANY}/images"),
    ("DELETE", f"/api/v1/households/{ANY}/food-finds/{ANY}/images/{ANY}"),
    ("GET", f"/api/v1/food-find-images/{ANY}"),
    ("GET", f"/api/v1/households/{ANY}/products/{ANY}/threshold"),
    ("PUT", f"/api/v1/households/{ANY}/products/{ANY}/threshold"),
    ("DELETE", f"/api/v1/households/{ANY}/products/{ANY}/threshold"),
    ("GET", f"/api/v1/households/{ANY}/thresholds"),
    ("GET", f"/api/v1/households/{ANY}/shopping-lists"),
    ("POST", f"/api/v1/households/{ANY}/shopping-lists"),
    ("GET", f"/api/v1/households/{ANY}/shopping-lists/{ANY}"),
    ("PATCH", f"/api/v1/households/{ANY}/shopping-lists/{ANY}"),
    ("DELETE", f"/api/v1/households/{ANY}/shopping-lists/{ANY}"),
    ("POST", f"/api/v1/households/{ANY}/shopping-lists/{ANY}/items"),
    ("PATCH", f"/api/v1/households/{ANY}/shopping-lists/{ANY}/items/{ANY}"),
    ("DELETE", f"/api/v1/households/{ANY}/shopping-lists/{ANY}/items/{ANY}"),
    ("GET", f"/api/v1/households/{ANY}/shopping-lists/{ANY}/suggestions"),
    ("POST", f"/api/v1/households/{ANY}/shopping-lists/{ANY}/checkout"),
    ("GET", f"/api/v1/households/{ANY}/purchases"),
    ("GET", f"/api/v1/households/{ANY}/purchases/{ANY}"),
    ("PATCH", f"/api/v1/households/{ANY}/purchases/{ANY}"),
    ("POST", f"/api/v1/households/{ANY}/purchases/{ANY}/images"),
    ("DELETE", f"/api/v1/households/{ANY}/purchases/{ANY}/images/{ANY}"),
    ("GET", f"/api/v1/households/{ANY}/purchase-images/{ANY}"),
    ("GET", f"/api/v1/households/{ANY}/recipes"),
    ("POST", f"/api/v1/households/{ANY}/recipes"),
    ("GET", f"/api/v1/households/{ANY}/recipes/{ANY}"),
    ("PATCH", f"/api/v1/households/{ANY}/recipes/{ANY}"),
    ("DELETE", f"/api/v1/households/{ANY}/recipes/{ANY}"),
    ("POST", f"/api/v1/households/{ANY}/recipes/{ANY}/preview"),
    ("POST", f"/api/v1/households/{ANY}/recipes/{ANY}/cook"),
    ("GET", f"/api/v1/households/{ANY}/recipe-cooks"),
    ("GET", f"/api/v1/households/{ANY}/recipe-suggestions"),
    ("GET", "/api/v1/starter-recipes"),
    ("GET", f"/api/v1/households/{ANY}/starter-recipes/{ANY}"),
    ("POST", f"/api/v1/households/{ANY}/starter-recipes/{ANY}/copy"),
]


def test_endpoint_inventory_is_covered(client: TestClient) -> None:
    """Every non-public API operation appears in BUSINESS_ENDPOINTS, and vice versa.

    Enumerated from the OpenAPI document: FastAPI 0.168 nests included routers, so
    ``app.routes`` does not list endpoints directly.
    """
    public = {
        ("POST", "/api/v1/auth/login"),
        ("GET", "/api/v1/health/live"),
        ("GET", "/api/v1/health/ready"),
    }
    documented: set[tuple[str, str]] = set()
    for path, operations in client.app.openapi()["paths"].items():  # type: ignore[attr-defined]
        template = re.sub(r"\{[a-z_]+\}", "{}", path)
        for method in operations:
            if (method.upper(), path) not in public:
                documented.add((method.upper(), template))
    covered = {(m, p.replace(ANY, "{}")) for m, p in BUSINESS_ENDPOINTS}
    assert len(documented) >= 79
    assert documented == covered


@pytest.mark.parametrize(("method", "path"), BUSINESS_ENDPOINTS)
def test_unauthenticated_requests_get_401(client: TestClient, method: str, path: str) -> None:
    response = client.request(method, path, json={}, headers={"Origin": ORIGIN})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"


def test_garbage_session_cookie_gets_401(client: TestClient) -> None:
    client.cookies.set("kitchen_session", "forged")
    assert client.get("/api/v1/households").status_code == 401


class TwoHouseholds:
    def __init__(self, api: Api, db: Session) -> None:
        self.api = api
        victim = make_account(db, email="victim@example.test")
        self.victim_household = victim.household.id
        # Arrange victim data as the victim.
        api.login(victim.email)
        base = f"/households/{self.victim_household}"
        self.location = api.post(
            f"{base}/locations", {"name": "V fridge", "kind": "fridge"}
        ).json()["id"]
        self.category = api.post(f"{base}/categories", {"name": "V dairy"}).json()["id"]
        self.product = api.post(f"{base}/products", {"name": "V milk", "base_unit": "ml"}).json()[
            "id"
        ]
        self.list = api.get(f"{base}/shopping-lists").json()["items"][0]["id"]
        self.item = api.post(
            f"{base}/shopping-lists/{self.list}/items", {"product_id": self.product}
        ).json()["id"]
        self.batch = api.post(
            f"{base}/batches",
            {
                "product_id": self.product,
                "location_id": self.location,
                "quantity": "1",
                "unit": "l",
            },
            headers={"Idempotency-Key": str(uuid.uuid4())},
        ).json()["batches"][0]["id"]
        self.recipe = api.post(
            f"{base}/recipes",
            {
                "title": "V shake",
                "ingredients": [
                    {"label": "milk", "product_id": self.product, "quantity": "1", "unit": "cup"}
                ],
            },
        ).json()
        self.cook = api.post(
            f"{base}/recipes/{self.recipe['id']}/cook",
            {
                "recipe_version": 1,
                "servings": "4",
                "mode": "partial",
                "acknowledge_partial": True,
            },
            headers={"Idempotency-Key": str(uuid.uuid4())},
        ).json()["cook"]["id"]
        api.post("/auth/logout")
        attacker = make_account(db, email="attacker@example.test")
        self.own_household = attacker.household.id
        api.login(attacker.email)


@pytest.fixture
def setup(api: Api, db: Session) -> TwoHouseholds:
    return TwoHouseholds(api, db)


def test_foreign_household_is_not_found(setup: TwoHouseholds) -> None:
    api, victim = setup.api, f"/households/{setup.victim_household}"
    probes = [
        api.get(victim),
        api.patch(victim, {"name": "pwned"}),
        api.get(f"{victim}/locations"),
        api.post(f"{victim}/locations", {"name": "x", "kind": "other"}),
        api.get(f"{victim}/categories"),
        api.get(f"{victim}/products"),
        api.get(f"{victim}/products/{setup.product}"),
        api.patch(f"{victim}/products/{setup.product}", {"name": "pwned"}),
        api.delete(f"{victim}/products/{setup.product}"),
        api.post(f"{victim}/products/{setup.product}/restore"),
        api.patch(f"{victim}/locations/{setup.location}", {"name": "pwned"}),
        api.delete(f"{victim}/categories/{setup.category}"),
    ]
    for response in probes:
        assert response.status_code == 404, response.request.url
        assert response.json()["error"]["code"] == "NOT_FOUND"


def test_unknown_household_looks_identical_to_foreign(setup: TwoHouseholds) -> None:
    foreign = setup.api.get(f"/households/{setup.victim_household}")
    unknown = setup.api.get(f"/households/{uuid.uuid4()}")
    assert foreign.status_code == unknown.status_code == 404
    assert foreign.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_foreign_ids_through_own_household_path(setup: TwoHouseholds) -> None:
    """Substituting another household's entity IDs under your own household path."""
    api, own = setup.api, f"/households/{setup.own_household}"
    assert api.get(f"{own}/products/{setup.product}").status_code == 404
    assert api.patch(f"{own}/products/{setup.product}", {"name": "x"}).status_code == 404
    assert api.delete(f"{own}/products/{setup.product}").status_code == 404
    assert api.post(f"{own}/products/{setup.product}/restore").status_code == 404
    assert api.patch(f"{own}/locations/{setup.location}", {"name": "x"}).status_code == 404
    assert api.delete(f"{own}/locations/{setup.location}").status_code == 404
    assert api.patch(f"{own}/categories/{setup.category}", {"name": "x"}).status_code == 404
    assert api.delete(f"{own}/categories/{setup.category}").status_code == 404


def test_nested_foreign_references_rejected(setup: TwoHouseholds) -> None:
    api, own = setup.api, f"/households/{setup.own_household}"
    create = api.post(
        f"{own}/products", {"name": "Sneaky", "base_unit": "g", "category_id": setup.category}
    )
    assert create.status_code == 404
    assert create.json()["error"]["details"] == {"field": "category_id"}
    mine = api.post(f"{own}/products", {"name": "Mine", "base_unit": "g"}).json()["id"]
    relink = api.patch(f"{own}/products/{mine}", {"default_location_id": setup.location})
    assert relink.status_code == 404
    assert relink.json()["error"]["details"] == {"field": "default_location_id"}


def test_listings_never_include_foreign_rows(setup: TwoHouseholds) -> None:
    api, own = setup.api, f"/households/{setup.own_household}"
    assert api.get("/households").json()["items"][0]["id"] == str(setup.own_household)
    assert len(api.get("/households").json()["items"]) == 1
    for path in ("/locations", "/categories", "/products"):
        assert api.get(f"{own}{path}", include_archived=True).json()["items"] == []


def test_database_rejects_cross_household_reference(setup: TwoHouseholds, db: Session) -> None:
    """Defence in depth: the composite FK blocks what the service layer already blocks."""
    from sqlalchemy.exc import IntegrityError

    from app.models import Product

    db.add(
        Product(
            household_id=setup.own_household,
            name="Bypass",
            base_unit="g",
            category_id=uuid.UUID(setup.category),
            source="manual",
        )
    )
    with pytest.raises(IntegrityError, match="fk_products_household_id_category_id_categories"):
        db.commit()
    db.rollback()


def test_shopping_cross_tenant(setup: TwoHouseholds) -> None:
    api = setup.api
    victim = f"/households/{setup.victim_household}"
    own = f"/households/{setup.own_household}"
    vlist = f"{victim}/shopping-lists/{setup.list}"
    line = {
        "shopping_item_id": setup.item,
        "expected_version": 1,
        "location_id": setup.location,
        "quantity": "1",
        "unit": "ml",
    }
    idem = {"Idempotency-Key": str(uuid.uuid4())}
    probes = [
        api.get(vlist),
        api.get(f"{vlist}/suggestions"),
        api.post(f"{vlist}/items", {"label": "x"}),
        api.patch(f"{vlist}/items/{setup.item}", {"expected_version": 1, "checked": True}),
        api.delete(f"{vlist}/items/{setup.item}"),
        api.post(f"{vlist}/checkout", {"lines": [line]}, headers=idem),
        api.get(f"{victim}/products/{setup.product}/threshold"),
        api.get(f"{victim}/purchases"),
        api.get(f"{victim}/thresholds"),
    ]
    for response in probes:
        assert response.status_code == 404, response.request.url

    # Victim IDs under the attacker's own household path.
    own_list = api.get(f"{own}/shopping-lists").json()["items"][0]["id"]
    olist = f"{own}/shopping-lists/{own_list}"
    assert api.get(f"{own}/shopping-lists/{setup.list}").status_code == 404
    put = api.put(f"{own}/products/{setup.product}/threshold", {"min_quantity": "1", "unit": "ml"})
    assert put.status_code == 404
    assert api.post(f"{olist}/items", {"product_id": setup.product}).status_code == 404
    checkout_foreign_item = api.post(
        f"{olist}/checkout", {"lines": [line]}, headers={"Idempotency-Key": str(uuid.uuid4())}
    )
    assert checkout_foreign_item.status_code == 404
    mine = api.post(f"{olist}/items", {"label": "milk"}).json()
    own_loc = api.post(f"{own}/locations", {"name": "Mine", "kind": "fridge"}).json()["id"]
    foreign_product = api.post(
        f"{olist}/checkout",
        {
            "lines": [
                line
                | {
                    "shopping_item_id": mine["id"],
                    "product_id": setup.product,
                    "location_id": own_loc,
                }
            ]
        },
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert foreign_product.status_code == 404
    own_product = api.post(f"{own}/products", {"name": "M", "base_unit": "ml"}).json()["id"]
    foreign_location = api.post(
        f"{olist}/checkout",
        {"lines": [line | {"shopping_item_id": mine["id"], "product_id": own_product}]},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert foreign_location.status_code == 404


def test_recipes_cross_tenant(setup: TwoHouseholds) -> None:
    api = setup.api
    victim = f"/households/{setup.victim_household}"
    own = f"/households/{setup.own_household}"
    rid = setup.recipe["id"]
    ing = setup.recipe["ingredients"][0]["id"]
    idem = {"Idempotency-Key": str(uuid.uuid4())}
    cook_body = {
        "recipe_version": 1,
        "servings": "4",
        "mode": "complete",
        "allocations": [
            {"ingredient_id": ing, "batch_id": setup.batch, "quantity": "1", "expected_version": 1}
        ],
    }
    for path in (victim, own):
        probes = [
            api.get(f"{path}/recipes/{rid}"),
            api.patch(f"{path}/recipes/{rid}", {"expected_version": 1, "title": "x"}),
            api.delete(f"{path}/recipes/{rid}"),
            api.post(f"{path}/recipes/{rid}/preview", {"servings": "1"}),
            api.post(f"{path}/recipes/{rid}/cook", cook_body, headers=idem),
        ]
        for response in probes:
            assert response.status_code == 404, response.request.url
    assert api.get(f"{victim}/recipes").status_code == 404
    assert api.get(f"{victim}/recipe-cooks").status_code == 404
    assert api.get(f"{victim}/recipe-suggestions").status_code == 404
    assert api.post(f"{victim}/starter-recipes/carnitas/copy", {}).status_code == 404
    assert api.get(f"{own}/recipe-cooks").json()["items"] == []
    # Victim products and recipes can't be referenced from your own recipes.
    sneaky = api.post(
        f"{own}/recipes",
        {"title": "x", "ingredients": [{"label": "milk", "product_id": setup.product}]},
    )
    assert sneaky.status_code == 404
    linked = api.post(
        f"{own}/recipes", {"title": "x", "ingredients": [{"label": "s", "linked_recipe_id": rid}]}
    )
    assert linked.status_code == 404
    copy = api.post(
        f"{own}/starter-recipes/carnitas/copy", {"products": [setup.product] + [None] * 10}
    )
    assert copy.status_code == 404
    # Your own recipe can't deduct the victim's package.
    mine = api.post(f"{own}/products", {"name": "Milk", "base_unit": "ml"}).json()["id"]
    recipe = api.post(
        f"{own}/recipes",
        {
            "title": "Mine",
            "ingredients": [{"label": "milk", "product_id": mine, "quantity": "1", "unit": "cup"}],
        },
    ).json()
    steal = api.post(
        f"{own}/recipes/{recipe['id']}/cook",
        {
            "recipe_version": 1,
            "servings": "4",
            "mode": "partial",
            "acknowledge_partial": True,
            "allocations": [
                {
                    "ingredient_id": recipe["ingredients"][0]["id"],
                    "batch_id": setup.batch,
                    "quantity": "1",
                    "expected_version": 1,
                }
            ],
        },
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert steal.status_code == 404
    leftover_location = api.post(f"{own}/locations", {"name": "F", "kind": "fridge"}).json()["id"]
    foreign_cook = api.post(
        f"{own}/leftovers",
        {"name": "x", "location_id": leftover_location, "recipe_cook_id": setup.cook},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert foreign_cook.status_code == 404

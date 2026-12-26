"""Acceptance A02: unauthenticated access and cross-household isolation.

Checkout and cook endpoints arrive in Checkpoints 4-5; their cross-tenant cases are
added there.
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
    assert len(documented) >= 47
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

"""Recipes: CRUD, availability tiers, preview (FEFO allocation), cook, discovery and
starter copies (spec §3.4, §3.5, §4.3, §5.2).

Rules (see DECISIONS D42, D43):

* Requirements scale by servings / base_servings and convert to the product's base
  unit only within one dimension. A unit from another dimension is "incompatible": never
  converted, never deducted, reported.
* Allocation per product is FEFO (``inventory.fefo_key``) across ingredients in recipe
  order, so repeated products can't double-spend a package. Past-date packages are only
  used when explicitly acknowledged; unknown-amount packages are shown, never deducted.
* Complete mode needs every mandatory, mapped, measurable ingredient fully deducted.
  Anything else must be cooked as an acknowledged partial. Both record what wasn't
  deducted. Free text never deducts.
* Viewing or previewing never changes stock.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import ApiError, ErrorCode, not_found
from app.models import InventoryBatch, Product, Recipe, RecipeCook, RecipeIngredient, StockEvent
from app.schemas.recipes import (
    AllocationOut,
    Availability,
    CookRequest,
    IngredientIn,
    IngredientPreview,
    PackageRef,
    PreviewOut,
    PreviewRequest,
    RecipeCreate,
    RecipeUpdate,
    StarterCopy,
    SuggestedRecipe,
    Tier,
    UnlockSuggestion,
)
from app.services import inventory, starters
from app.services.inventory import Actor, require_usable
from app.services.starters import StarterRecipe
from app.services.units import SCALE, UNITS, canonical

ZERO = Decimal(0)
CHECK_MARGIN = Decimal("1.25")  # "close to the requirement" (spec §3.4)
QUICK_MINUTES = 20
TIER_ORDER: dict[Tier, int] = {"can_make_now": 0, "almost": 1, "needs_more": 2}


def _validation(message: str, details: dict[str, Any] | None = None) -> ApiError:
    return ApiError(422, ErrorCode.VALIDATION_ERROR, message, details)


def _trim(value: Decimal) -> str:
    return format(value.normalize(), "f")


# ---- stock -------------------------------------------------------------------------------


@dataclass
class ProductStock:
    product: Product
    usable: list[InventoryBatch] = field(default_factory=list)  # measured, not past date
    past: list[InventoryBatch] = field(default_factory=list)  # measured, past date
    unknown: list[InventoryBatch] = field(default_factory=list)

    @property
    def measured_total(self) -> Decimal:
        return sum((b.quantity_remaining or ZERO for b in self.usable), ZERO)

    @property
    def has_any(self) -> bool:
        return bool(self.usable or self.unknown)

    @property
    def earliest_expiry(self) -> date | None:
        dates = [b.expires_on for b in (*self.usable, *self.past, *self.unknown) if b.expires_on]
        return min(dates) if dates else None


def load_stock(
    db: Session,
    household_id: uuid.UUID,
    today: date,
    product_ids: Iterable[uuid.UUID] | None = None,
    acknowledged: Iterable[uuid.UUID] = (),
) -> dict[uuid.UUID, ProductStock]:
    """Active packages per product, FEFO. Acknowledged past-date packages count as usable."""
    stmt = select(Product).where(Product.household_id == household_id)
    if product_ids is not None:
        ids = list(set(product_ids))
        if not ids:
            return {}
        stmt = stmt.where(Product.id.in_(ids))
    stocks = {p.id: ProductStock(p) for p in db.scalars(stmt)}
    ack = set(acknowledged)
    for batch in inventory.active_batches(db, household_id, list(stocks)):
        stock = stocks[batch.product_id]
        if batch.quantity_mode == "unknown":
            stock.unknown.append(batch)
        elif batch.expires_on is not None and batch.expires_on < today and batch.id not in ack:
            stock.past.append(batch)
        else:
            stock.usable.append(batch)
    return stocks


# ---- generic ingredient lines ------------------------------------------------------------


@dataclass(frozen=True)
class Line:
    key: str  # ingredient UUID, or "starter index"
    label: str
    product_id: uuid.UUID | None
    quantity: Decimal | None
    unit: str | None
    optional: bool
    from_starter: bool = False
    staple: bool = False


def requirement(line: Line, base_unit: str, scale: Decimal) -> Decimal | None:
    """Scaled requirement in the product's base unit; None if the units can't be compared
    (or the line has no amount)."""
    if line.quantity is None or line.unit is None:
        return None
    info = UNITS.get(line.unit)
    if info is None or info.base != base_unit:
        return None
    value = (line.quantity * info.factor * scale).quantize(SCALE, rounding=ROUND_HALF_EVEN)
    return max(value, SCALE)


@dataclass
class Feasibility:
    tier: Tier
    missing: list[tuple[str, uuid.UUID | None]]  # (label, product id if mapped)
    probably: bool
    mapped_count: int

    def out(self) -> Availability:
        return Availability(
            tier=self.tier,
            missing=[label for label, _ in self.missing],
            probably=self.probably,
            mapped_count=self.mapped_count,
        )


def feasibility(
    lines: Sequence[Line], stocks: dict[uuid.UUID, ProductStock], scale: Decimal
) -> Feasibility:
    """Tiers (spec §3.5): estimated amounts count; unknown amounts count as 'probably';
    free text never blocks (an unmatched starter ingredient does, except staples)."""
    missing: list[tuple[str, uuid.UUID | None]] = []
    probably = False
    mapped = 0
    needed: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    measured_lines: list[tuple[Line, ProductStock]] = []
    for line in lines:
        if line.optional:
            continue
        if line.product_id is None:
            if line.from_starter and not line.staple:
                missing.append((line.label, None))
            continue
        mapped += 1
        stock = stocks.get(line.product_id)
        if stock is None:
            missing.append((line.label, line.product_id))
            continue
        req = requirement(line, stock.product.base_unit, scale)
        if req is None:
            if not stock.has_any:
                missing.append((line.label, line.product_id))
            elif line.quantity is not None:
                probably = True  # incomparable units, but there's some
            continue
        needed[line.product_id] += req
        measured_lines.append((line, stock))
    reported: set[uuid.UUID] = set()
    for line, stock in measured_lines:
        pid = stock.product.id
        if stock.measured_total >= needed[pid]:
            continue
        if stock.unknown:
            probably = True
        elif pid not in reported:
            missing.append((line.label, pid))
            reported.add(pid)
    tier: Tier = "can_make_now" if not missing else "almost" if len(missing) == 1 else "needs_more"
    return Feasibility(tier, missing, probably, mapped)


def recipe_lines(recipe_ingredients: Sequence[RecipeIngredient]) -> list[Line]:
    return [
        Line(
            key=str(i.id),
            label=i.label,
            product_id=i.product_id,
            quantity=i.quantity,
            unit=i.unit,
            optional=i.optional,
        )
        for i in recipe_ingredients
    ]


def starter_lines(
    starter: StarterRecipe, products: Sequence[tuple[str, Product]]
) -> tuple[list[Line], list[tuple[Product | None, str]]]:
    """Lines with automatic name matches, plus (product, kind) per ingredient."""
    lines: list[Line] = []
    matches: list[tuple[Product | None, str]] = []
    for index, ing in enumerate(starter.ingredients):
        found = starters.match_product(ing.label, products)
        staple = starters.is_staple(ing.label)
        product = found[0] if found else None
        kind = found[1] if found else ("staple" if staple else "none")
        matches.append((product, kind))
        lines.append(
            Line(
                key=str(index),
                label=ing.label,
                product_id=product.id if product else None,
                quantity=Decimal(ing.quantity) if ing.quantity else None,
                unit=ing.unit,
                optional=ing.optional,
                from_starter=True,
                staple=staple,
            )
        )
    return lines, matches


def active_products(db: Session, household_id: uuid.UUID) -> list[tuple[str, Product]]:
    rows = db.scalars(
        select(Product)
        .where(Product.household_id == household_id, Product.archived_at.is_(None))
        .order_by(func.lower(Product.name), Product.id)
    )
    return [(p.name, p) for p in rows]


# ---- CRUD --------------------------------------------------------------------------------


def get_recipe(
    db: Session,
    household_id: uuid.UUID,
    recipe_id: uuid.UUID,
    *,
    lock: bool = False,
    share: bool = False,
) -> Recipe:
    stmt = select(Recipe).where(Recipe.household_id == household_id, Recipe.id == recipe_id)
    if lock:
        stmt = stmt.with_for_update(read=share).execution_options(populate_existing=True)
    recipe = db.scalar(stmt)
    if recipe is None:
        raise not_found("Recipe")
    return recipe


def ingredients_of(db: Session, recipe: Recipe) -> list[RecipeIngredient]:
    return list(
        db.scalars(
            select(RecipeIngredient)
            .where(
                RecipeIngredient.household_id == recipe.household_id,
                RecipeIngredient.recipe_id == recipe.id,
            )
            .order_by(RecipeIngredient.sort_order, RecipeIngredient.id)
        )
    )


def _check_version(recipe: Recipe, expected: int) -> None:
    if recipe.version != expected:
        raise ApiError(
            409,
            ErrorCode.STALE_RECIPE_VERSION,
            "This recipe changed. Refresh and review before retrying.",
            {"current_version": recipe.version},
        )


def _write_ingredients(db: Session, recipe: Recipe, items: Sequence[IngredientIn]) -> None:
    hid = recipe.household_id
    for index, item in enumerate(items):
        if item.product_id is not None:
            require_usable(db, Product, hid, item.product_id, f"ingredients[{index}].product_id")
        if item.linked_recipe_id is not None:
            if item.linked_recipe_id == recipe.id:
                raise _validation(
                    "A recipe can't link to itself.",
                    {"field": f"ingredients[{index}].linked_recipe_id"},
                )
            linked = db.scalar(
                select(Recipe.id).where(
                    Recipe.household_id == hid, Recipe.id == item.linked_recipe_id
                )
            )
            if linked is None:
                raise ApiError(
                    404,
                    ErrorCode.NOT_FOUND,
                    "Recipe not found.",
                    {"field": f"ingredients[{index}].linked_recipe_id"},
                )
        db.add(
            RecipeIngredient(
                household_id=hid,
                recipe_id=recipe.id,
                product_id=item.product_id,
                linked_recipe_id=item.linked_recipe_id,
                label=item.label,
                note=item.note,
                quantity=Decimal(item.quantity) if item.quantity else None,
                unit=item.unit,
                optional=item.optional,
                sort_order=index,
            )
        )


def create_recipe(
    db: Session,
    household_id: uuid.UUID,
    req: RecipeCreate,
    *,
    source: str = "manual",
    source_ref: str | None = None,
) -> Recipe:
    recipe = Recipe(
        id=uuid.uuid4(),
        household_id=household_id,
        title=req.title,
        description=req.description,
        base_servings=Decimal(req.base_servings),
        yield_text=req.yield_text,
        instructions=req.instructions,
        tags=sorted(set(req.tags)),
        cuisine=req.cuisine,
        flavors=sorted(set(req.flavors)),
        total_minutes=req.total_minutes,
        source=source,
        source_ref=source_ref,
        version=1,
    )
    db.add(recipe)
    db.flush()
    _write_ingredients(db, recipe, req.ingredients)
    db.flush()
    return recipe


def update_recipe(
    db: Session, household_id: uuid.UUID, recipe_id: uuid.UUID, req: RecipeUpdate
) -> Recipe:
    recipe = get_recipe(db, household_id, recipe_id, lock=True)
    _check_version(recipe, req.expected_version)
    fields = req.model_fields_set
    if "title" in fields:
        if req.title is None:
            raise _validation("A recipe needs a title.", {"field": "title"})
        recipe.title = req.title
    if "description" in fields:
        recipe.description = req.description
    if "base_servings" in fields:
        if req.base_servings is None:
            raise _validation("Servings are required.", {"field": "base_servings"})
        recipe.base_servings = Decimal(req.base_servings)
    if "yield_text" in fields:
        recipe.yield_text = req.yield_text
    if "instructions" in fields:
        recipe.instructions = req.instructions or ""
    if "tags" in fields:
        recipe.tags = sorted(set(req.tags or []))
    if "cuisine" in fields:
        recipe.cuisine = req.cuisine
    if "flavors" in fields:
        recipe.flavors = sorted(set(req.flavors or []))
    if "total_minutes" in fields:
        recipe.total_minutes = req.total_minutes
    if req.ingredients is not None:
        for old in ingredients_of(db, recipe):
            db.delete(old)
        db.flush()
        _write_ingredients(db, recipe, req.ingredients)
    recipe.version += 1
    db.flush()
    return recipe


def archive_recipe(
    db: Session, household_id: uuid.UUID, recipe_id: uuid.UUID, now: datetime
) -> None:
    recipe = get_recipe(db, household_id, recipe_id, lock=True)
    if recipe.archived_at is None:
        recipe.archived_at = now
        recipe.version += 1
    db.flush()


def list_recipes(
    db: Session,
    household_id: uuid.UUID,
    *,
    search: str | None,
    tag: str | None,
    include_archived: bool,
) -> list[Recipe]:
    stmt = select(Recipe).where(Recipe.household_id == household_id)
    if not include_archived:
        stmt = stmt.where(Recipe.archived_at.is_(None))
    if tag:
        stmt = stmt.where(Recipe.tags.contains([tag]))
    if search:
        from app.services.catalog import escape_like

        stmt = stmt.where(Recipe.title.ilike(f"%{escape_like(search.strip())}%", escape="\\"))
    return list(db.scalars(stmt.order_by(func.lower(Recipe.title), Recipe.id)))


def ingredients_by_recipe(
    db: Session, household_id: uuid.UUID, recipe_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[RecipeIngredient]]:
    result: dict[uuid.UUID, list[RecipeIngredient]] = {rid: [] for rid in recipe_ids}
    if not recipe_ids:
        return result
    for ing in db.scalars(
        select(RecipeIngredient)
        .where(
            RecipeIngredient.household_id == household_id,
            RecipeIngredient.recipe_id.in_(list(recipe_ids)),
        )
        .order_by(RecipeIngredient.recipe_id, RecipeIngredient.sort_order)
    ):
        result[ing.recipe_id].append(ing)
    return result


def availability_for(
    db: Session,
    household_id: uuid.UUID,
    today: date,
    recipes: Sequence[Recipe],
) -> dict[uuid.UUID, Feasibility]:
    by_recipe = ingredients_by_recipe(db, household_id, [r.id for r in recipes])
    product_ids = {i.product_id for ings in by_recipe.values() for i in ings if i.product_id}
    stocks = load_stock(db, household_id, today, product_ids)
    return {r.id: feasibility(recipe_lines(by_recipe[r.id]), stocks, Decimal(1)) for r in recipes}


# ---- preview -----------------------------------------------------------------------------


def _scale(recipe: Recipe, servings: str) -> Decimal:
    return Decimal(servings) / recipe.base_servings


def _package_ref(batch: InventoryBatch, unit: str) -> PackageRef:
    return PackageRef(
        batch_id=batch.id,
        quantity=canonical(batch.quantity_remaining)
        if batch.quantity_remaining is not None
        else None,
        unit=unit,
        expected_version=batch.version,
        expires_on=batch.expires_on,
        estimated=batch.quantity_estimated,
        quantity_mode=batch.quantity_mode,
    )


def _amount_text(ing: RecipeIngredient, scale: Decimal) -> str | None:
    if ing.quantity is None or ing.unit is None:
        return None
    value = (ing.quantity * scale).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
    unit = "" if ing.unit == "each" else f" {UNITS[ing.unit].label}"
    return f"{_trim(value)}{unit}"


@dataclass
class Plan:
    recipe: Recipe
    scale: Decimal
    ingredients: list[RecipeIngredient]
    previews: list[IngredientPreview]
    stocks: dict[uuid.UUID, ProductStock]
    requirements: dict[uuid.UUID, Decimal]  # ingredient id -> base amount (measurable only)
    complete_possible: bool
    tier: Tier


def plan(
    db: Session,
    household_id: uuid.UUID,
    recipe: Recipe,
    today: date,
    *,
    servings: str,
    include_optional: bool,
    acknowledged: Sequence[uuid.UUID],
) -> Plan:
    scale = _scale(recipe, servings)
    ings = ingredients_of(db, recipe)
    stocks = load_stock(
        db, household_id, today, [i.product_id for i in ings if i.product_id], acknowledged
    )
    remaining: dict[uuid.UUID, Decimal] = {}
    for entry in stocks.values():
        for b in entry.usable:
            remaining[b.id] = b.quantity_remaining or ZERO
    # Total requirement per product, for the "close to the requirement" check.
    totals: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    requirements: dict[uuid.UUID, Decimal] = {}
    for ing in ings:
        if ing.optional and not include_optional:
            continue
        if ing.product_id is None or ing.product_id not in stocks:
            continue
        line = recipe_lines([ing])[0]
        req = requirement(line, stocks[ing.product_id].product.base_unit, scale)
        if req is not None:
            requirements[ing.id] = req
            totals[ing.product_id] += req

    previews: list[IngredientPreview] = []
    complete = True
    for ing in ings:
        stock = stocks.get(ing.product_id) if ing.product_id else None
        base = stock.product.base_unit if stock else None
        common = {
            "ingredient_id": ing.id,
            "label": ing.label,
            "note": ing.note,
            "optional": ing.optional,
            "product_id": ing.product_id,
            "product_name": stock.product.name if stock else None,
            "linked_recipe_id": ing.linked_recipe_id,
            "amount_text": _amount_text(ing, scale),
            "unit": base,
            "past_date_packages": [_package_ref(b, base) for b in stock.past]
            if stock and base
            else [],
            "unknown_packages": [_package_ref(b, base) for b in stock.unknown]
            if stock and base
            else [],
        }
        empty: dict[str, Any] = {
            "required": None,
            "allocated": None,
            "shortage": None,
            "allocations": [],
        }
        if ing.optional and not include_optional:
            previews.append(
                IngredientPreview(status="skipped", needs_check=False, **common, **empty)
            )
            continue
        if stock is None or base is None:
            previews.append(
                IngredientPreview(status="unmapped", needs_check=False, **common, **empty)
            )
            continue
        req = requirements.get(ing.id)
        if req is None:
            status = "unmeasured" if ing.quantity is None else "incompatible"
            previews.append(IngredientPreview(status=status, needs_check=False, **common, **empty))
            continue
        need = req
        allocations: list[AllocationOut] = []
        for batch in stock.usable:
            if need <= 0:
                break
            available = remaining.get(batch.id, ZERO)
            if available <= 0:
                continue
            take = min(available, need)
            remaining[batch.id] = available - take
            need -= take
            allocations.append(
                AllocationOut(
                    batch_id=batch.id,
                    quantity=canonical(take),
                    unit=base,
                    expected_version=batch.version,
                    expires_on=batch.expires_on,
                    estimated=batch.quantity_estimated,
                    location_id=batch.location_id,
                )
            )
        allocated = req - need
        status = "covered" if need == 0 else ("probably" if stock.unknown else "short")
        rough = any(b.quantity_estimated for b in stock.usable) or bool(stock.unknown)
        close = stock.measured_total <= totals[stock.product.id] * CHECK_MARGIN
        if need > 0 and not ing.optional:
            complete = False
        previews.append(
            IngredientPreview(
                status=status,
                needs_check=rough and close,
                required=canonical(req),
                allocated=canonical(allocated),
                shortage=canonical(need) if need > 0 else None,
                allocations=allocations,
                **common,
            )
        )
    tier = feasibility(recipe_lines(ings), stocks, scale).tier
    return Plan(recipe, scale, ings, previews, stocks, requirements, complete, tier)


def preview(
    db: Session, household_id: uuid.UUID, recipe_id: uuid.UUID, today: date, req: PreviewRequest
) -> PreviewOut:
    recipe = get_recipe(db, household_id, recipe_id)
    p = plan(
        db,
        household_id,
        recipe,
        today,
        servings=req.servings,
        include_optional=req.include_optional,
        acknowledged=req.acknowledged_past_batch_ids,
    )
    return PreviewOut(
        recipe_id=recipe.id,
        recipe_version=recipe.version,
        servings=req.servings,
        scale=_trim(p.scale.quantize(SCALE, rounding=ROUND_HALF_EVEN)),
        include_optional=req.include_optional,
        ingredients=p.previews,
        complete_possible=p.complete_possible,
        tier=p.tier,
    )


# ---- cook --------------------------------------------------------------------------------


@dataclass
class CookResult:
    cook: RecipeCook
    batches: list[InventoryBatch]
    events: list[StockEvent]
    affected_product_ids: list[uuid.UUID]


NOT_DEDUCTED_REASONS = {
    "unmapped": "Not linked to stock",
    "unmeasured": "No amount in the recipe",
    "incompatible": "The recipe's unit can't be compared with how this is tracked",
}


def cook(
    db: Session, actor: Actor, recipe_id: uuid.UUID, today: date, req: CookRequest
) -> CookResult:
    hid = actor.household.id
    recipe = get_recipe(db, hid, recipe_id, lock=True, share=True)  # blocks edits meanwhile
    _check_version(recipe, req.recipe_version)
    if recipe.archived_at is not None:
        raise ApiError(409, ErrorCode.CONFLICT, "This recipe is archived.")
    p = plan(
        db,
        hid,
        recipe,
        today,
        servings=req.servings,
        include_optional=req.include_optional,
        acknowledged=req.acknowledged_past_batch_ids,
    )
    by_id = {i.id: i for i in p.ingredients}
    preview_by_id = {pv.ingredient_id: pv for pv in p.previews}

    # Validate the requested allocations against the server-side plan.
    per_ingredient: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    per_batch: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    versions: dict[uuid.UUID, int] = {}
    batch_product: dict[uuid.UUID, uuid.UUID] = {}
    for index, alloc in enumerate(req.allocations):
        field_name = f"allocations[{index}]"
        ing = by_id.get(alloc.ingredient_id)
        if ing is None:
            raise _validation("That ingredient isn't in this recipe.", {"field": field_name})
        if alloc.ingredient_id not in p.requirements:
            raise _validation(
                f"{ing.label} can't be deducted (not linked, no amount, or skipped).",
                {"field": field_name},
            )
        amount = Decimal(alloc.quantity)
        per_ingredient[ing.id] += amount
        per_batch[alloc.batch_id] += amount
        if versions.setdefault(alloc.batch_id, alloc.expected_version) != alloc.expected_version:
            raise _validation("Conflicting versions for one package.", {"field": field_name})
        assert ing.product_id is not None
        if batch_product.setdefault(alloc.batch_id, ing.product_id) != ing.product_id:
            raise _validation("A package can only serve one product.", {"field": field_name})
    for ing_id, total in per_ingredient.items():
        if total > p.requirements[ing_id]:
            raise _validation(
                f"That's more {by_id[ing_id].label} than the recipe needs. Edit the recipe "
                "first to use more.",
                {"ingredient_id": str(ing_id)},
            )

    # Lock packages in a stable order and recheck under the lock.
    locked: dict[uuid.UUID, InventoryBatch] = {
        b.id: b
        for b in db.scalars(
            select(InventoryBatch)
            .where(InventoryBatch.household_id == hid, InventoryBatch.id.in_(list(per_batch)))
            .order_by(InventoryBatch.id)
            .with_for_update()
            # The plan loaded these rows before the lock: refresh them from the locked read.
            .execution_options(populate_existing=True)
        )
    }
    ack = set(req.acknowledged_past_batch_ids)
    for batch_id, amount in per_batch.items():
        batch = locked.get(batch_id)
        if batch is None:
            raise not_found("Package")
        if batch.product_id != batch_product[batch_id]:
            raise _validation(
                "That package belongs to another product.", {"batch_id": str(batch_id)}
            )
        if batch.version != versions[batch_id]:
            raise ApiError(
                409,
                ErrorCode.STALE_BATCH_VERSION,
                "Inventory changed. Preview again before cooking.",
                {"batch_id": str(batch_id), "current_version": batch.version},
            )
        if batch.status != "active" or batch.quantity_mode != "measured":
            raise ApiError(
                409,
                ErrorCode.INSUFFICIENT_STOCK,
                "A package in the plan is no longer available. Preview again.",
                {"batch_id": str(batch_id)},
            )
        if batch.expires_on is not None and batch.expires_on < today and batch_id not in ack:
            raise _validation(
                "A past-date package needs to be acknowledged before it's used.",
                {"batch_id": str(batch_id)},
            )
        if amount > (batch.quantity_remaining or ZERO):
            raise ApiError(
                409,
                ErrorCode.INSUFFICIENT_STOCK,
                "Not enough left in a package. Preview again.",
                {
                    "batch_id": str(batch_id),
                    "available": canonical(batch.quantity_remaining or ZERO),
                },
            )

    # Complete mode: every mandatory measurable ingredient fully deducted.
    unmet = [
        str(ing_id)
        for ing_id, needed in p.requirements.items()
        if not by_id[ing_id].optional and per_ingredient.get(ing_id, ZERO) < needed
    ]
    if req.mode == "complete" and unmet:
        raise ApiError(
            409,
            ErrorCode.INSUFFICIENT_STOCK,
            "Not everything the recipe needs is covered. Cook it as a partial, or restock.",
            {"ingredient_ids": unmet},
        )

    not_deducted: list[dict[str, str]] = []
    lines_snapshot: list[dict[str, Any]] = []
    for ing in p.ingredients:
        pv = preview_by_id[ing.id]
        deducted = per_ingredient.get(ing.id, ZERO)
        required = p.requirements.get(ing.id)
        if pv.status in NOT_DEDUCTED_REASONS:
            not_deducted.append({"label": ing.label, "reason": NOT_DEDUCTED_REASONS[pv.status]})
        elif pv.status == "skipped":
            pass
        elif required is not None and deducted < required:
            not_deducted.append(
                {
                    "label": ing.label,
                    "reason": f"Deducted {_trim(deducted)} of {_trim(required)} {pv.unit}",
                }
            )
        lines_snapshot.append(
            {
                "ingredient_id": str(ing.id),
                "label": ing.label,
                "product_id": str(ing.product_id) if ing.product_id else None,
                "status": pv.status,
                "required": canonical(required) if required is not None else None,
                "deducted": canonical(deducted),
                "unit": pv.unit,
            }
        )

    record = RecipeCook(
        id=uuid.uuid4(),
        household_id=hid,
        recipe_id=recipe.id,
        recipe_version=recipe.version,
        servings=Decimal(req.servings),
        mode=req.mode,
        actor_user_id=actor.user_id,
        cooked_at=actor.now,
        snapshot={
            "title": recipe.title,
            "scale": _trim(p.scale.quantize(SCALE, rounding=ROUND_HALF_EVEN)),
            "include_optional": req.include_optional,
            "lines": lines_snapshot,
            "allocations": [a.model_dump(mode="json") for a in req.allocations],
            "acknowledged_past_batch_ids": [str(b) for b in req.acknowledged_past_batch_ids],
            "not_deducted": not_deducted,
        },
    )
    db.add(record)
    db.flush()

    events: list[StockEvent] = []
    for batch_id in sorted(per_batch):
        batch = locked[batch_id]
        base = p.stocks[batch.product_id].product.base_unit
        events.append(
            inventory.consume_locked(
                db, actor, batch, base, per_batch[batch_id], recipe_cook_id=record.id
            )
        )
    db.flush()
    affected = list(
        dict.fromkeys(
            i.product_id
            for i in p.ingredients
            if i.product_id and (include_line(i, req.include_optional))
        )
    )
    return CookResult(record, [locked[b] for b in sorted(per_batch)], events, affected)


def include_line(ing: RecipeIngredient, include_optional: bool) -> bool:
    return include_optional or not ing.optional


def deductions(
    db: Session, household_id: uuid.UUID, cook_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[tuple[uuid.UUID, str, Decimal, str]]]:
    """(product id, name, amount, unit) consumed per cook, from the event ledger."""
    result: dict[uuid.UUID, list[tuple[uuid.UUID, str, Decimal, str]]] = {c: [] for c in cook_ids}
    if not cook_ids:
        return result
    rows = db.execute(
        select(
            StockEvent.recipe_cook_id,
            StockEvent.product_id,
            Product.name,
            func.sum(StockEvent.delta),
            StockEvent.unit,
        )
        .join(
            Product,
            (Product.household_id == StockEvent.household_id)
            & (Product.id == StockEvent.product_id),
        )
        .where(
            StockEvent.household_id == household_id,
            StockEvent.recipe_cook_id.in_(list(cook_ids)),
            StockEvent.event_type == "consume",
        )
        .group_by(StockEvent.recipe_cook_id, StockEvent.product_id, Product.name, StockEvent.unit)
        .order_by(Product.name)
    ).all()
    for cook_id, product_id, name, delta, unit in rows:
        if cook_id is None or delta is None or unit is None:  # filtered by the query
            continue
        result[cook_id].append((product_id, name, -Decimal(delta), unit))
    return result


def list_cooks(
    db: Session, household_id: uuid.UUID, recipe_id: uuid.UUID | None, offset: int, limit: int
) -> tuple[list[RecipeCook], bool]:
    stmt = select(RecipeCook).where(RecipeCook.household_id == household_id)
    if recipe_id is not None:
        stmt = stmt.where(RecipeCook.recipe_id == recipe_id)
    rows = db.scalars(
        stmt.order_by(RecipeCook.cooked_at.desc(), RecipeCook.id).offset(offset).limit(limit + 1)
    ).all()
    return list(rows[:limit]), len(rows) > limit


def get_cook(db: Session, household_id: uuid.UUID, cook_id: uuid.UUID) -> RecipeCook:
    found = db.scalar(
        select(RecipeCook).where(RecipeCook.household_id == household_id, RecipeCook.id == cook_id)
    )
    if found is None:
        raise not_found("Recipe cook")
    return found


# ---- discovery ---------------------------------------------------------------------------


@dataclass
class Candidate:
    source: str
    id: str
    title: str
    tags: list[str]
    cuisine: str | None
    flavors: list[str]
    total_minutes: int | None
    lines: list[Line]
    feasibility: Feasibility

    @property
    def quick(self) -> bool:
        return (
            "snack" in self.tags
            or "quick" in self.tags
            or (self.total_minutes is not None and self.total_minutes <= QUICK_MINUTES)
        )


def candidates(
    db: Session, household_id: uuid.UUID, today: date
) -> tuple[list[Candidate], dict[uuid.UUID, ProductStock]]:
    """Household recipes plus starters not yet copied, with availability at base servings."""
    recipes = list_recipes(db, household_id, search=None, tag=None, include_archived=False)
    by_recipe = ingredients_by_recipe(db, household_id, [r.id for r in recipes])
    products = active_products(db, household_id)
    stocks = load_stock(db, household_id, today, [p.id for _, p in products])
    copied = {r.source_ref for r in recipes if r.source_ref}
    result: list[Candidate] = []
    for recipe in recipes:
        lines = recipe_lines(by_recipe[recipe.id])
        result.append(
            Candidate(
                "household",
                str(recipe.id),
                recipe.title,
                list(recipe.tags),
                recipe.cuisine,
                list(recipe.flavors),
                recipe.total_minutes,
                lines,
                feasibility(lines, stocks, Decimal(1)),
            )
        )
    for starter in starters.starters().values():
        if starter.slug in copied:
            continue
        lines, _ = starter_lines(starter, products)
        result.append(
            Candidate(
                "starter",
                starter.slug,
                starter.title,
                list(starter.tags),
                starter.cuisine,
                list(starter.flavors),
                starter.total_minutes,
                lines,
                feasibility(lines, stocks, Decimal(1)),
            )
        )
    return result, stocks


def _suggested(
    c: Candidate, picked: set[uuid.UUID], stocks: dict[uuid.UUID, ProductStock]
) -> SuggestedRecipe:
    used = list(dict.fromkeys(ln.product_id for ln in c.lines if ln.product_id in picked))
    expiries = [e for pid in used if pid and (e := stocks[pid].earliest_expiry) is not None]
    return SuggestedRecipe(
        source=c.source,
        id=c.id,
        title=c.title,
        tags=c.tags,
        cuisine=c.cuisine,
        flavors=c.flavors,
        total_minutes=c.total_minutes,
        quick=c.quick,
        tier=c.feasibility.tier,
        missing=[label for label, _ in c.feasibility.missing],
        probably=c.feasibility.probably,
        used_picked=[u for u in used if u is not None],
        earliest_expiry=min(expiries) if expiries else None,
    )


def matches_craving(c: Candidate, craving: str | None, flavors: Sequence[str]) -> bool:
    """A flavor filter matches any listed flavor; a free-text craving matches when every
    word appears in the title, cuisine, flavors, tags or an ingredient (plurals ignored)."""
    if flavors and not set(flavors) & set(c.flavors):
        return False
    if craving:
        haystack = set(
            starters.words(
                " ".join(
                    [c.title, c.cuisine or "", *c.flavors, *c.tags, *(ln.label for ln in c.lines)]
                )
            )
        )
        wanted = starters.words(craving)
        if not wanted or not all(w in haystack for w in wanted):
            return False
    return True


def suggestions(
    db: Session,
    household_id: uuid.UUID,
    today: date,
    *,
    mode: str,
    picked: Sequence[uuid.UUID],
    craving: str | None = None,
    flavors: Sequence[str] = (),
    limit: int = 12,
) -> tuple[
    list[SuggestedRecipe], list[SuggestedRecipe], list[SuggestedRecipe], list[UnlockSuggestion]
]:
    pool, stocks = candidates(db, household_id, today)
    picked_set = set(picked) & set(stocks)
    usable = [c for c in pool if c.feasibility.mapped_count > 0]
    now = sorted(
        (c for c in usable if c.feasibility.tier == "can_make_now"),
        key=lambda c: (not c.quick, c.source != "household", c.title.lower()),
    )
    almost = sorted(
        (c for c in usable if c.feasibility.tier == "almost"),
        key=lambda c: (not c.quick, c.source != "household", c.title.lower()),
    )
    ranked: list[SuggestedRecipe] = []
    if mode == "use_up" and picked_set:
        hits = [_suggested(c, picked_set, stocks) for c in usable]
        hits = [h for h in hits if h.used_picked]
        hits.sort(
            key=lambda h: (
                -len(h.used_picked),
                TIER_ORDER[h.tier],
                h.earliest_expiry or date.max,
                h.title.lower(),
            )
        )
        ranked = hits[: limit * 2]
    if craving or flavors:
        ranked = [
            _suggested(c, picked_set, stocks)
            for c in sorted(
                (c for c in pool if matches_craving(c, craving, flavors)),
                key=lambda c: (
                    TIER_ORDER[c.feasibility.tier] if c.feasibility.mapped_count else 3,
                    not c.quick,
                    c.source != "household",
                    c.title.lower(),
                ),
            )
        ][: limit * 2]

    unlock_counts: dict[str, list[str]] = defaultdict(list)
    unlock_label: dict[str, tuple[uuid.UUID | None, str]] = {}
    for c in almost:
        label, product_id = c.feasibility.missing[0]
        key = str(product_id) if product_id else starters.normalise(label)
        unlock_counts[key].append(c.title)
        unlock_label.setdefault(
            key, (product_id, stocks[product_id].product.name if product_id else label)
        )
    unlocks = sorted(
        (
            UnlockSuggestion(
                product_id=unlock_label[k][0],
                label=unlock_label[k][1],
                unlocks=len(v),
                recipes=v[:5],
            )
            for k, v in unlock_counts.items()
        ),
        key=lambda u: (-u.unlocks, u.label.lower()),
    )[:5]
    return (
        [_suggested(c, picked_set, stocks) for c in now[:limit]],
        [_suggested(c, picked_set, stocks) for c in almost[:limit]],
        ranked,
        unlocks,
    )


# ---- starters ----------------------------------------------------------------------------


def starter_detail(
    db: Session, household_id: uuid.UUID, slug: str, today: date
) -> tuple[StarterRecipe, list[tuple[Product | None, str]], Feasibility, uuid.UUID | None]:
    starter = starters.get_starter(slug)
    if starter is None:
        raise not_found("Starter recipe")
    products = active_products(db, household_id)
    lines, matches = starter_lines(starter, products)
    stocks = load_stock(db, household_id, today, [p.id for _, p in products])
    copied = db.scalar(
        select(Recipe.id).where(
            Recipe.household_id == household_id,
            Recipe.source_ref == slug,
            Recipe.archived_at.is_(None),
        )
    )
    return starter, matches, feasibility(lines, stocks, Decimal(1)), copied


def copy_starter(
    db: Session, household_id: uuid.UUID, slug: str, req: StarterCopy, today: date
) -> Recipe:
    starter, matches, _, copied = starter_detail(db, household_id, slug, today)
    if copied is not None:
        raise ApiError(
            409,
            ErrorCode.ALREADY_EXISTS,
            "You already copied this recipe.",
            {"recipe_id": str(copied)},
        )
    if req.products is not None and len(req.products) != len(starter.ingredients):
        raise _validation(
            f"Give one product (or null) for each of the {len(starter.ingredients)} ingredients.",
            {"field": "products"},
        )
    product_ids = (
        req.products if req.products is not None else [p.id if p else None for p, _ in matches]
    )
    ingredients: list[IngredientIn] = []
    for ing, product_id in zip(starter.ingredients, product_ids, strict=True):
        linked = None
        for link in ing.links:
            linked = db.scalar(
                select(Recipe.id).where(
                    Recipe.household_id == household_id,
                    Recipe.source_ref == link,
                    Recipe.archived_at.is_(None),
                )
            )
            if linked:
                break
        ingredients.append(
            IngredientIn(
                label=ing.label,
                note=ing.note,
                product_id=product_id,
                linked_recipe_id=linked,
                quantity=ing.quantity,
                unit=ing.unit,
                optional=ing.optional,
            )
        )
    description = starter.description
    if starter.references:
        refs = "\n".join(starter.references)
        description = (
            f"{description}\n\nReferences:\n{refs}" if description else f"References:\n{refs}"
        )
    return create_recipe(
        db,
        household_id,
        RecipeCreate(
            title=starter.title,
            description=description,
            base_servings=starter.base_servings,
            yield_text=starter.yield_text,
            instructions=starter.instructions,
            tags=list(starter.tags),
            cuisine=starter.cuisine,
            flavors=list(starter.flavors),
            total_minutes=starter.total_minutes,
            ingredients=ingredients,
        ),
        source="starter",
        source_ref=starter.slug,
    )

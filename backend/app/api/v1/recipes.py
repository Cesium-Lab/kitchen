"""Recipe routes: CRUD, preview/cook, cook history, discovery and starter recipes."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select

from app.api.idempotent import IdempotencyKey
from app.api.pagination import DEFAULT_LIMIT, Cursor, Limit, decode_offset, encode_offset
from app.api.v1.inventory import _View
from app.auth.dependencies import CurrentAuth, DbSession, HouseholdCtx
from app.models import Product, Recipe, RecipeCook, RecipeIngredient, User
from app.schemas.recipes import (
    CookRequest,
    CookResponse,
    DeductedOut,
    IngredientOut,
    NotDeductedOut,
    PreviewOut,
    PreviewRequest,
    RecipeCookOut,
    RecipeCookPage,
    RecipeCreate,
    RecipeOut,
    RecipePage,
    RecipeSuggestions,
    RecipeSummary,
    RecipeUpdate,
    StarterCopy,
    StarterDetail,
    StarterIngredientOut,
    StarterMatch,
    StarterOut,
    StarterPage,
)
from app.services import recipes, starters
from app.services.recipes import Feasibility
from app.services.starters import StarterRecipe
from app.services.units import canonical

router = APIRouter(prefix="/households/{household_id}", tags=["recipes"])
starter_router = APIRouter(tags=["recipes"])


def _servings(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _ingredients_out(
    db: DbSession, household_id: uuid.UUID, ings: list[RecipeIngredient]
) -> list[IngredientOut]:
    product_ids = {i.product_id for i in ings if i.product_id}
    linked_ids = {i.linked_recipe_id for i in ings if i.linked_recipe_id}
    names = (
        dict(
            db.execute(
                select(Product.id, Product.name).where(
                    Product.household_id == household_id, Product.id.in_(product_ids)
                )
            ).all()
        )
        if product_ids
        else {}
    )
    titles = (
        dict(
            db.execute(
                select(Recipe.id, Recipe.title).where(
                    Recipe.household_id == household_id, Recipe.id.in_(linked_ids)
                )
            ).all()
        )
        if linked_ids
        else {}
    )
    return [
        IngredientOut(
            id=i.id,
            label=i.label,
            note=i.note,
            product_id=i.product_id,
            product_name=names.get(i.product_id) if i.product_id else None,
            linked_recipe_id=i.linked_recipe_id,
            linked_recipe_title=titles.get(i.linked_recipe_id) if i.linked_recipe_id else None,
            quantity=format(i.quantity.normalize(), "f") if i.quantity is not None else None,
            unit=i.unit,
            optional=i.optional,
        )
        for i in ings
    ]


def recipe_out(db: DbSession, recipe: Recipe, feas: Feasibility) -> RecipeOut:
    return RecipeOut(
        id=recipe.id,
        title=recipe.title,
        description=recipe.description,
        base_servings=_servings(recipe.base_servings),
        yield_text=recipe.yield_text,
        instructions=recipe.instructions,
        tags=list(recipe.tags),
        cuisine=recipe.cuisine,
        flavors=list(recipe.flavors),
        total_minutes=recipe.total_minutes,
        source=recipe.source,
        source_ref=recipe.source_ref,
        archived_at=recipe.archived_at,
        version=recipe.version,
        created_at=recipe.created_at,
        updated_at=recipe.updated_at,
        ingredients=_ingredients_out(db, recipe.household_id, recipes.ingredients_of(db, recipe)),
        availability=feas.out(),
    )


def _full(db: DbSession, view: _View, recipe: Recipe) -> RecipeOut:
    feas = recipes.availability_for(db, view.ctx.household_id, view.today, [recipe])[recipe.id]
    return recipe_out(db, recipe, feas)


def starter_out(s: StarterRecipe) -> StarterOut:
    return StarterOut(
        slug=s.slug,
        title=s.title,
        description=s.description,
        cuisine=s.cuisine,
        flavors=list(s.flavors),
        tags=list(s.tags),
        base_servings=s.base_servings,
        yield_text=s.yield_text,
        total_minutes=s.total_minutes,
        ingredients=[
            StarterIngredientOut(
                label=i.label,
                note=i.note,
                quantity=i.quantity,
                unit=i.unit,
                optional=i.optional,
                links=list(i.links),
            )
            for i in s.ingredients
        ],
        instructions=s.instructions,
        references=list(s.references),
        attribution=s.attribution,
    )


# ---- recipes -------------------------------------------------------------------------------


@router.get("/recipes", response_model=RecipePage)
def list_recipes(
    ctx: HouseholdCtx,
    db: DbSession,
    request: Request,
    search: Annotated[str | None, Query(max_length=120)] = None,
    tag: Annotated[str | None, Query(max_length=30)] = None,
    include_archived: bool = False,
) -> RecipePage:
    """Your recipes, A to Z, with availability at their base servings."""
    view = _View(ctx, request, db)
    rows = recipes.list_recipes(
        db, ctx.household_id, search=search, tag=tag, include_archived=include_archived
    )
    feas = recipes.availability_for(db, ctx.household_id, view.today, rows)
    return RecipePage(
        items=[
            RecipeSummary(
                id=r.id,
                title=r.title,
                tags=list(r.tags),
                cuisine=r.cuisine,
                flavors=list(r.flavors),
                total_minutes=r.total_minutes,
                base_servings=_servings(r.base_servings),
                source=r.source,
                source_ref=r.source_ref,
                archived_at=r.archived_at,
                availability=feas[r.id].out(),
            )
            for r in rows
        ],
        next_cursor=None,
    )


@router.post("/recipes", response_model=RecipeOut, status_code=201)
def create_recipe(
    body: RecipeCreate, ctx: HouseholdCtx, db: DbSession, request: Request
) -> RecipeOut:
    view = _View(ctx, request, db)
    recipe = recipes.create_recipe(db, ctx.household_id, body)
    db.commit()
    return _full(db, view, recipe)


@router.get("/recipes/{recipe_id}", response_model=RecipeOut)
def get_recipe(
    recipe_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession, request: Request
) -> RecipeOut:
    view = _View(ctx, request, db)
    return _full(db, view, recipes.get_recipe(db, ctx.household_id, recipe_id))


@router.patch("/recipes/{recipe_id}", response_model=RecipeOut)
def update_recipe(
    recipe_id: uuid.UUID, body: RecipeUpdate, ctx: HouseholdCtx, db: DbSession, request: Request
) -> RecipeOut:
    """Needs expected_version (409 STALE_RECIPE_VERSION). ``ingredients`` replaces the list."""
    view = _View(ctx, request, db)
    recipe = recipes.update_recipe(db, ctx.household_id, recipe_id, body)
    db.commit()
    return _full(db, view, recipe)


@router.delete(
    "/recipes/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response
)
def archive_recipe(
    recipe_id: uuid.UUID, ctx: HouseholdCtx, db: DbSession, request: Request
) -> Response:
    """Archive (cook history is kept)."""
    view = _View(ctx, request, db)
    recipes.archive_recipe(db, ctx.household_id, recipe_id, view.now)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/recipes/{recipe_id}/preview", response_model=PreviewOut)
def preview_recipe(
    recipe_id: uuid.UUID, body: PreviewRequest, ctx: HouseholdCtx, db: DbSession, request: Request
) -> PreviewOut:
    """Scaled requirements, FEFO allocations, shortages and amounts worth checking.
    Changes nothing."""
    view = _View(ctx, request, db)
    return recipes.preview(db, ctx.household_id, recipe_id, view.today, body)


def _cook_outs(
    db: DbSession, household_id: uuid.UUID, cooks: list[RecipeCook]
) -> list[RecipeCookOut]:
    deducted = recipes.deductions(db, household_id, [c.id for c in cooks])
    names = (
        dict(
            db.execute(
                select(User.id, User.display_name).where(
                    User.id.in_({c.actor_user_id for c in cooks})
                )
            ).all()
        )
        if cooks
        else {}
    )
    return [
        RecipeCookOut(
            id=c.id,
            recipe_id=c.recipe_id,
            recipe_title=str(c.snapshot.get("title", "")),
            recipe_version=c.recipe_version,
            servings=_servings(c.servings),
            mode=c.mode,
            cooked_at=c.cooked_at,
            actor_display_name=names.get(c.actor_user_id, ""),
            deducted=[
                DeductedOut(
                    product_id=pid,
                    product_name=name,
                    quantity=canonical(amount),
                    unit=unit,
                )
                for pid, name, amount, unit in deducted[c.id]
            ],
            not_deducted=[NotDeductedOut(**n) for n in c.snapshot.get("not_deducted", [])],
        )
        for c in cooks
    ]


@router.post("/recipes/{recipe_id}/cook", response_model=CookResponse)
def cook_recipe(
    recipe_id: uuid.UUID,
    body: CookRequest,
    ctx: HouseholdCtx,
    db: DbSession,
    request: Request,
    key: IdempotencyKey,
) -> JSONResponse:
    """Confirm allocations from a preview. Versions are enforced; all or nothing."""
    view = _View(ctx, request, db)

    def action() -> tuple[int, BaseModel]:
        result = recipes.cook(db, view.actor, recipe_id, view.today, body)
        return 200, CookResponse(
            cook=_cook_outs(db, ctx.household_id, [result.cook])[0],
            batches=[view.out(b) for b in result.batches],
            event_ids=[e.id for e in result.events],
            affected_product_ids=result.affected_product_ids,
        )

    payload = {"recipe_id": str(recipe_id), "body": body.model_dump(mode="json")}
    return view.mutate("recipe_cook", key, payload, action)


@router.get("/recipe-cooks", response_model=RecipeCookPage)
def list_recipe_cooks(
    ctx: HouseholdCtx,
    db: DbSession,
    recipe_id: uuid.UUID | None = None,
    limit: Limit = DEFAULT_LIMIT,
    cursor: Cursor = None,
) -> RecipeCookPage:
    offset = decode_offset(cursor)
    cooks, more = recipes.list_cooks(db, ctx.household_id, recipe_id, offset, limit)
    return RecipeCookPage(
        items=_cook_outs(db, ctx.household_id, cooks),
        next_cursor=encode_offset(offset + limit) if more else None,
    )


@router.get("/recipe-suggestions", response_model=RecipeSuggestions)
def recipe_suggestions(
    ctx: HouseholdCtx,
    db: DbSession,
    request: Request,
    mode: Literal["make_now", "use_up"] = "make_now",
    product_ids: Annotated[list[uuid.UUID] | None, Query(max_length=50)] = None,
    q: Annotated[
        str | None, Query(max_length=120, description="Craving, e.g. 'spicy noodles'.")
    ] = None,
    flavor: Annotated[
        list[str] | None, Query(max_length=12, description="Repeatable flavor filter (any of).")
    ] = None,
) -> RecipeSuggestions:
    """Feasibility tiers over your recipes and starters (spec §3.5). ``use_up`` ranks by
    how many picked products a recipe uses, then tier, then earliest expiry. ``q`` (a
    craving) and ``flavor`` filter recipes into ``ranked``, by tier."""
    view = _View(ctx, request, db)
    now, almost, ranked, unlocks = recipes.suggestions(
        db,
        ctx.household_id,
        view.today,
        mode=mode,
        picked=product_ids or [],
        craving=q.strip() if q and q.strip() else None,
        flavors=[f.strip().lower() for f in flavor or [] if f.strip()],
    )
    return RecipeSuggestions(
        mode=mode, can_make_now=now, almost=almost, ranked=ranked, unlocks=unlocks
    )


# ---- starters ------------------------------------------------------------------------------


@starter_router.get("/starter-recipes", response_model=StarterPage)
def list_starters(
    auth: CurrentAuth,
    search: Annotated[str | None, Query(max_length=120)] = None,
    tag: Annotated[str | None, Query(max_length=30)] = None,
) -> StarterPage:
    """The bundled, read-only starter collection (any signed-in user)."""
    return StarterPage(items=[starter_out(s) for s in starters.search(search, tag)])


@router.get("/starter-recipes/{slug}", response_model=StarterDetail)
def starter_detail(slug: str, ctx: HouseholdCtx, db: DbSession, request: Request) -> StarterDetail:
    """A starter with suggested product matches and availability for your household."""
    view = _View(ctx, request, db)
    starter, matches, feas, copied = recipes.starter_detail(db, ctx.household_id, slug, view.today)
    linked = {link for i in starter.ingredients for link in i.links}
    return StarterDetail(
        starter=starter_out(starter),
        matches=[
            StarterMatch(
                index=index,
                product_id=product.id if product else None,
                product_name=product.name if product else None,
                kind=kind,
            )
            for index, (product, kind) in enumerate(matches)
        ],
        availability=feas.out(),
        copied_recipe_id=copied,
        linked_titles={
            s: found.title for s in sorted(linked) if (found := starters.get_starter(s)) is not None
        },
    )


@router.post("/starter-recipes/{slug}/copy", response_model=RecipeOut, status_code=201)
def copy_starter(
    slug: str, body: StarterCopy, ctx: HouseholdCtx, db: DbSession, request: Request
) -> RecipeOut:
    """Copy into your recipes, mapping ingredients to products (suggested matches when
    ``products`` is omitted). 409 ALREADY_EXISTS if you already have a copy."""
    view = _View(ctx, request, db)
    recipe = recipes.copy_starter(db, ctx.household_id, slug, body, view.today)
    db.commit()
    return _full(db, view, recipe)

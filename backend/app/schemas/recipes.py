"""Recipe request/response models (spec §3.4, §3.5, §5.1, §5.2). Decimal strings only."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    Field,
    StringConstraints,
    model_validator,
)

from app.schemas.common import Name120, StrictModel, blank_to_none
from app.schemas.inventory import BatchOut
from app.schemas.quantities import QuantityStr
from app.services.units import InputUnit


def _positive(value: str) -> str:
    if float(value) <= 0:
        raise ValueError("must be greater than zero")
    return value


ServingsStr = Annotated[
    str,
    StringConstraints(strip_whitespace=True, pattern=r"^\d{1,4}(\.\d{1,2})?$"),
    AfterValidator(_positive),
]
Tag = Annotated[
    str,
    BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v),
    StringConstraints(pattern=r"^[a-z0-9-]{1,30}$"),
]
ShortText = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None,
    BeforeValidator(blank_to_none),
]
YieldText = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None,
    BeforeValidator(blank_to_none),
]
LongText = Annotated[str, StringConstraints(max_length=20000)]
Cuisine = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None,
    BeforeValidator(blank_to_none),
]
Tier = Literal["can_make_now", "almost", "needs_more"]


# ---- recipes -------------------------------------------------------------------------------


class IngredientIn(StrictModel):
    """``product_id`` maps the line to stock (optional). Free-text lines never deduct.
    ``linked_recipe_id`` points at one of your recipes that makes it (e.g. a sauce)."""

    label: Name120
    note: ShortText = None
    product_id: uuid.UUID | None = None
    linked_recipe_id: uuid.UUID | None = None
    quantity: QuantityStr | None = None
    unit: InputUnit | None = None
    optional: bool = False

    @model_validator(mode="after")
    def check(self) -> Self:
        if (self.quantity is None) != (self.unit is None):
            raise ValueError("quantity and unit go together")
        return self


class RecipeCreate(StrictModel):
    title: Name120
    description: Annotated[LongText | None, BeforeValidator(blank_to_none)] = None
    base_servings: ServingsStr = "4"
    yield_text: YieldText = None
    instructions: LongText = ""
    tags: list[Tag] = Field(default_factory=list, max_length=12)
    cuisine: Cuisine = None
    flavors: list[Tag] = Field(
        default_factory=list, max_length=12, description="Flavor/technique words, e.g. charred."
    )
    total_minutes: int | None = Field(default=None, ge=1, le=10080)
    ingredients: list[IngredientIn] = Field(default_factory=list, max_length=100)


class RecipeUpdate(StrictModel):
    """Omitted fields are unchanged; ``ingredients`` replaces the whole list. Every
    change bumps the version (stale previews then fail to cook)."""

    expected_version: int = Field(ge=1)
    title: Name120 | None = None
    description: Annotated[LongText | None, BeforeValidator(blank_to_none)] = None
    base_servings: ServingsStr | None = None
    yield_text: YieldText = None
    instructions: LongText | None = None
    tags: list[Tag] | None = Field(default=None, max_length=12)
    cuisine: Cuisine = None
    flavors: list[Tag] | None = Field(default=None, max_length=12)
    total_minutes: int | None = Field(default=None, ge=1, le=10080)
    ingredients: list[IngredientIn] | None = Field(default=None, max_length=100)


class IngredientOut(BaseModel):
    id: uuid.UUID
    label: str
    note: str | None
    product_id: uuid.UUID | None
    product_name: str | None
    linked_recipe_id: uuid.UUID | None
    linked_recipe_title: str | None
    quantity: str | None
    unit: InputUnit | None
    optional: bool


class Availability(BaseModel):
    """Feasibility at the recipe's base servings (spec §3.5)."""

    tier: Tier
    missing: list[str] = Field(description="Mandatory ingredients you don't have enough of.")
    probably: bool = Field(description="Relies on packages with unknown or incomparable amounts.")
    mapped_count: int = Field(description="Ingredients linked to stock (0: no availability).")


class RecipeOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    base_servings: str
    yield_text: str | None
    instructions: str
    tags: list[str]
    cuisine: str | None
    flavors: list[str]
    total_minutes: int | None
    source: Literal["manual", "starter"]
    source_ref: str | None
    archived_at: datetime | None
    version: int
    created_at: datetime
    updated_at: datetime
    ingredients: list[IngredientOut]
    availability: Availability


class RecipeSummary(BaseModel):
    id: uuid.UUID
    title: str
    tags: list[str]
    cuisine: str | None
    flavors: list[str]
    total_minutes: int | None
    base_servings: str
    source: Literal["manual", "starter"]
    source_ref: str | None
    archived_at: datetime | None
    availability: Availability


class RecipePage(BaseModel):
    items: list[RecipeSummary]
    next_cursor: str | None


# ---- preview and cook ----------------------------------------------------------------------


class PreviewRequest(StrictModel):
    servings: ServingsStr
    include_optional: bool = False
    acknowledged_past_batch_ids: list[uuid.UUID] = Field(
        default_factory=list,
        max_length=100,
        description="Past-date packages the user chose to include; never used otherwise.",
    )


IngredientStatus = Literal[
    "covered",  # measured packages cover the amount
    "short",  # not enough, and no unknown-amount packages
    "probably",  # short on measured stock but unknown-amount packages exist
    "unmeasured",  # the recipe gives no amount ("salt to taste")
    "incompatible",  # the recipe unit can't be compared with the product's (no density)
    "unmapped",  # free text: never deducted
    "skipped",  # optional and not included
]


class AllocationOut(BaseModel):
    batch_id: uuid.UUID
    quantity: str = Field(description="Base unit.")
    unit: Literal["each", "g", "ml"]
    expected_version: int
    expires_on: date | None
    estimated: bool
    location_id: uuid.UUID


class PackageRef(BaseModel):
    batch_id: uuid.UUID
    quantity: str | None
    unit: Literal["each", "g", "ml"]
    expected_version: int
    expires_on: date | None
    estimated: bool
    quantity_mode: Literal["measured", "unknown"]


class IngredientPreview(BaseModel):
    ingredient_id: uuid.UUID
    label: str
    note: str | None
    optional: bool
    product_id: uuid.UUID | None
    product_name: str | None
    linked_recipe_id: uuid.UUID | None
    status: IngredientStatus
    amount_text: str | None = Field(description="Scaled amount as written, e.g. '1.5 cup'.")
    required: str | None = Field(description="Scaled requirement in the product's base unit.")
    unit: Literal["each", "g", "ml"] | None
    allocated: str | None
    shortage: str | None
    needs_check: bool = Field(
        description="Estimated/unknown stock close to the requirement: confirm before cooking."
    )
    allocations: list[AllocationOut]
    past_date_packages: list[PackageRef] = Field(description="Not used unless acknowledged.")
    unknown_packages: list[PackageRef]


class PreviewOut(BaseModel):
    recipe_id: uuid.UUID
    recipe_version: int
    servings: str
    scale: str
    include_optional: bool
    ingredients: list[IngredientPreview]
    complete_possible: bool = Field(
        description="Every mandatory measured ingredient is covered by measured packages."
    )
    tier: Tier


class CookAllocation(StrictModel):
    ingredient_id: uuid.UUID
    batch_id: uuid.UUID
    quantity: QuantityStr = Field(description="In the product's base unit.")
    expected_version: int = Field(ge=1)


class CookRequest(StrictModel):
    recipe_version: int = Field(ge=1)
    servings: ServingsStr
    mode: Literal["complete", "partial"]
    include_optional: bool = False
    allocations: list[CookAllocation] = Field(default_factory=list, max_length=200)
    acknowledged_past_batch_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    acknowledge_partial: bool = Field(
        default=False, description="Required for partial mode: some items are not deducted."
    )

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.mode == "partial" and not self.acknowledge_partial:
            raise ValueError("partial cooking needs acknowledge_partial")
        return self


class DeductedOut(BaseModel):
    product_id: uuid.UUID
    product_name: str
    quantity: str
    unit: Literal["each", "g", "ml"]


class NotDeductedOut(BaseModel):
    label: str
    reason: str


class RecipeCookOut(BaseModel):
    id: uuid.UUID
    recipe_id: uuid.UUID
    recipe_title: str
    recipe_version: int
    servings: str
    mode: Literal["complete", "partial"]
    cooked_at: datetime
    actor_display_name: str
    deducted: list[DeductedOut]
    not_deducted: list[NotDeductedOut]


class CookResponse(BaseModel):
    cook: RecipeCookOut
    batches: list[BatchOut]
    event_ids: list[uuid.UUID]
    affected_product_ids: list[uuid.UUID] = Field(
        description="Products to show in the post-cook review (deducted or not)."
    )


class RecipeCookPage(BaseModel):
    items: list[RecipeCookOut]
    next_cursor: str | None


# ---- discovery -----------------------------------------------------------------------------


class SuggestedRecipe(BaseModel):
    source: Literal["household", "starter"]
    id: str = Field(description="Recipe UUID, or starter slug.")
    title: str
    tags: list[str]
    cuisine: str | None
    flavors: list[str]
    total_minutes: int | None
    quick: bool
    tier: Tier
    missing: list[str]
    probably: bool
    used_picked: list[uuid.UUID] = Field(description="Picked products this recipe uses.")
    earliest_expiry: date | None = Field(description="Among the picked products it uses.")


class UnlockSuggestion(BaseModel):
    product_id: uuid.UUID | None
    label: str
    unlocks: int
    recipes: list[str]


class RecipeSuggestions(BaseModel):
    mode: Literal["make_now", "use_up"]
    can_make_now: list[SuggestedRecipe]
    almost: list[SuggestedRecipe]
    ranked: list[SuggestedRecipe] = Field(
        description="use_up: recipes using picked items. With `q`/`flavor`: the matching "
        "recipes, by tier."
    )
    unlocks: list[UnlockSuggestion] = Field(
        description="Buy one thing to move 'almost' recipes to 'can make now'. Never auto-added."
    )


# ---- starters ------------------------------------------------------------------------------


class StarterIngredientOut(BaseModel):
    label: str
    note: str | None
    quantity: str | None
    unit: InputUnit | None
    optional: bool
    links: list[str]


class StarterOut(BaseModel):
    slug: str
    title: str
    description: str | None
    cuisine: str
    flavors: list[str]
    tags: list[str]
    base_servings: str
    yield_text: str | None
    total_minutes: int | None
    ingredients: list[StarterIngredientOut]
    instructions: str
    references: list[str]
    attribution: str


class StarterPage(BaseModel):
    items: list[StarterOut]


class StarterMatch(BaseModel):
    index: int
    product_id: uuid.UUID | None
    product_name: str | None
    kind: Literal["exact", "partial", "staple", "none"]


class StarterDetail(BaseModel):
    starter: StarterOut
    matches: list[StarterMatch]
    availability: Availability
    copied_recipe_id: uuid.UUID | None = Field(description="Your copy, if you made one.")
    linked_titles: dict[str, str] = Field(description="slug -> title for linked starters.")


class StarterCopy(StrictModel):
    products: list[uuid.UUID | None] | None = Field(
        default=None,
        max_length=100,
        description="One entry per starter ingredient (null: free text). Omit to use the "
        "suggested matches.",
    )

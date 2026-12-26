import type { RecipeSummary, Starter } from "../recipes/api";
import type { DishStatus, MapRecipe } from "./types";

/** Map ids: household recipes keep their UUID; starters are "starter:<slug>". */
export const STARTER_PREFIX = "starter:";

const NO_CUISINE = "Other";

const TIER_STATUS: Record<RecipeSummary["availability"]["tier"], DishStatus> = {
  can_make_now: "ready",
  almost: "missing_one",
  needs_more: "later",
};

/** A picture for the map tile from words in the title (the title is always shown too). */
const ICONS: [RegExp, string][] = [
  [/taco/i, "🌮"],
  [/quesadilla|tortilla|kathi|roll/i, "🫓"],
  [/noodle|japchae|ramen|lo mein/i, "🍜"],
  [/curry|tikka masala|keema|dal|lentil/i, "🍛"],
  [/biryani|fried rice|lemon rice|\brice\b|bowl|don\b|donburi/i, "🍚"],
  [/onigiri|musubi/i, "🍙"],
  [/soup|stew|braise/i, "🍲"],
  [/salmon|fish|shrimp|prawn/i, "🐟"],
  [/egg|omelet/i, "🍳"],
  [/toast|sandwich|bread/i, "🍞"],
  [/bean|chickpea/i, "🫘"],
  [/tofu/i, "🧈"],
  [/salsa|sauce|dip/i, "🥫"],
  [/salad|slaw/i, "🥗"],
  [/pork|bacon|belly/i, "🥓"],
  [/beef|steak|galbi|bulgogi|gyudon|carne/i, "🥩"],
  [/chicken|karaage|tandoori|tinga|pollo/i, "🍗"],
  [/pepper|chili|chile|spicy/i, "🌶️"],
  [/banana|fruit/i, "🍌"],
];

export function iconFor(title: string): string | undefined {
  return ICONS.find(([pattern]) => pattern.test(title))?.[1];
}

function fromRecipe(recipe: RecipeSummary): MapRecipe {
  const status = TIER_STATUS[recipe.availability.tier];
  const missing = recipe.availability.missing[0];
  const icon = iconFor(recipe.title);
  return {
    id: recipe.id,
    title: recipe.title,
    cuisine: recipe.cuisine?.trim() || NO_CUISINE,
    flavors: recipe.flavors,
    status,
    ...(status === "missing_one" && missing ? { missing } : {}),
    ...(icon ? { icon } : {}),
  };
}

function fromStarter(starter: Starter): MapRecipe {
  const icon = iconFor(starter.title);
  return {
    id: `${STARTER_PREFIX}${starter.slug}`,
    title: starter.title,
    cuisine: starter.cuisine.trim() || NO_CUISINE,
    flavors: starter.flavors,
    status: "later", // no pantry check until it's copied into your recipes
    ...(starter.description ? { blurb: starter.description } : {}),
    ...(icon ? { icon } : {}),
  };
}

/**
 * The household's recipes (with their can-make-now tier) plus the bundled starters,
 * as flavor map dishes. A starter already copied into the household (its recipe's
 * `source_ref` is the starter slug) appears once, as the household recipe. Archived
 * recipes are left out.
 */
export function toMapRecipes(recipes: RecipeSummary[], starters: Starter[]): MapRecipe[] {
  const active = recipes.filter((r) => r.archived_at === null);
  const copied = new Set(
    active.filter((r) => r.source === "starter" && r.source_ref).map((r) => r.source_ref),
  );
  return [
    ...active.map(fromRecipe),
    ...starters.filter((s) => !copied.has(s.slug)).map(fromStarter),
  ];
}

/** Where "Open recipe" goes for a map dish id. */
export function recipePath(id: string): string {
  return id.startsWith(STARTER_PREFIX)
    ? `/recipes/starters/${encodeURIComponent(id.slice(STARTER_PREFIX.length))}`
    : `/recipes/${encodeURIComponent(id)}`;
}

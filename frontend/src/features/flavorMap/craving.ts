import type { DishStatus, MapRecipe } from "./types";

const FILLER = new Set([
  "a",
  "an",
  "and",
  "the",
  "or",
  "with",
  "something",
  "sounds",
  "good",
  "i",
  "want",
  "feel",
  "like",
  "some",
  "for",
  "me",
  "really",
  "kind",
  "of",
  "food",
]);

/** Lower-case words of a craving, without filler ("Charred and savory" → charred, savory). */
export function cravingWords(text: string): string[] {
  return text
    .toLowerCase()
    .split(/[^a-z0-9-]+/)
    .flatMap((w) => (w.includes("-") ? [w, ...w.split("-")] : [w]))
    .filter((w, i, all) => w.length >= 3 && !FILLER.has(w) && all.indexOf(w) === i);
}

/** How many craving words a dish matches. Prefixes count ("char" matches "charred"),
 * and so do the title and cuisine. */
export function matchScore(recipe: MapRecipe, words: string[]): number {
  if (words.length === 0) return 0;
  const haystack = [
    ...recipe.flavors.flatMap((f) => [f.toLowerCase(), ...f.toLowerCase().split("-")]),
    ...recipe.title.toLowerCase().split(/[^a-z0-9]+/),
    recipe.cuisine.toLowerCase(),
  ].filter(Boolean);
  return words.filter((w) => haystack.some((h) => h.startsWith(w) || w.startsWith(h))).length;
}

const STATUS_RANK: Record<DishStatus, number> = { ready: 0, missing_one: 1, later: 2 };

export function byStatus(a: MapRecipe, b: MapRecipe): number {
  return STATUS_RANK[a.status] - STATUS_RANK[b.status] || a.title.localeCompare(b.title);
}

export type Trail = { flavor: string; to: MapRecipe };

/**
 * "Follow a flavor": from one dish to the best dish in *another* cuisine sharing one of
 * its flavors. Flavors the craving asked for come first, then the dish's own order;
 * among candidates, makeable dishes win. Null when nothing else shares a flavor.
 */
export function followTrail(
  recipes: MapRecipe[],
  from: MapRecipe,
  words: string[] = [],
): Trail | null {
  const flavors = [...from.flavors].sort((a, b) => {
    const wanted = (f: string): number =>
      words.some((w) => f.toLowerCase().startsWith(w)) ? 0 : 1;
    return wanted(a) - wanted(b);
  });
  for (const flavor of flavors) {
    const candidates = recipes
      .filter((r) => r.cuisine !== from.cuisine && r.flavors.includes(flavor))
      .sort(byStatus);
    const to = candidates[0];
    if (to) return { flavor, to };
  }
  return null;
}

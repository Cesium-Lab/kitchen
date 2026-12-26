/** Flavor map input: one dish. Shaped so recipe-suggestion data maps onto it directly
 * once Checkpoint 5's recipe API exists (cuisine, flavor tags, feasibility tier). */
export type DishStatus = "ready" | "missing_one" | "later";

export type MapRecipe = {
  id: string;
  title: string;
  cuisine: string;
  flavors: string[];
  status: DishStatus;
  /** The one missing ingredient, for `missing_one`. */
  missing?: string;
  /** A short picture for the map node (emoji); the title is always shown too. */
  icon?: string;
  blurb?: string;
};

export function statusText(recipe: MapRecipe): string {
  if (recipe.status === "ready") return "Can make now";
  if (recipe.status === "missing_one") return `Needs ${recipe.missing ?? "one more thing"}`;
  return "Needs more";
}

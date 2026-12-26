import type { ReactElement } from "react";
import { Link, useNavigate } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { secondaryButton } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useRecipes, useStarters, type RecipeSummary, type Starter } from "../recipes/api";
import { FlavorMap } from "./FlavorMap";
import { recipePath, toMapRecipes } from "./fromRecipes";

/** The flavor map over real data at `/recipes/flavor-map`: your recipes (with what you
 * can make now) plus the starter collection. */
export function FlavorMapPage(): ReactElement {
  const { householdId } = useHousehold();
  const navigate = useNavigate();
  const recipes = useRecipes(householdId, "");
  const starters = useStarters("");
  return (
    <FlavorMapView
      recipes={recipes.data}
      starters={starters.data}
      loading={recipes.isPending || starters.isPending}
      error={recipes.error ?? starters.error}
      onOpenRecipe={(id) => {
        void navigate(recipePath(id));
      }}
    />
  );
}

/** Prop-driven so it can be tested without the router and query setup. */
export function FlavorMapView({
  recipes,
  starters,
  loading,
  error,
  onOpenRecipe,
}: {
  recipes: RecipeSummary[] | undefined;
  starters: Starter[] | undefined;
  loading: boolean;
  error: unknown;
  onOpenRecipe: (id: string) => void;
}): ReactElement {
  const dishes = toMapRecipes(recipes ?? [], starters ?? []);
  return (
    <>
      <PageHeader title="Flavor map">
        <Link to="/recipes" className={`${secondaryButton} inline-flex items-center`}>
          All recipes
        </Link>
      </PageHeader>
      {loading ? <p role="status">Loading…</p> : null}
      <ErrorText error={error} />
      {!loading && !error && dishes.length === 0 ? (
        <p className="text-text-muted">
          No recipes yet. Add one or copy a starter, then come back to explore by flavor.
        </p>
      ) : null}
      {!loading && dishes.length > 0 ? (
        <FlavorMap recipes={dishes} onOpenRecipe={onOpenRecipe} />
      ) : null}
    </>
  );
}

import { useState, type ReactElement } from "react";
import { Link, useSearchParams } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { inputClass, primaryButton, secondaryButton } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useRecipes, useStarters } from "./api";
import { AvailabilityText } from "./AvailabilityText";

type Tab = "mine" | "starters";

export function RecipesPage(): ReactElement {
  const { householdId } = useHousehold();
  const [params, setParams] = useSearchParams();
  const tab: Tab = params.get("tab") === "starters" ? "starters" : "mine";
  const [search, setSearch] = useState("");
  const mine = useRecipes(householdId, tab === "mine" ? search.trim() : "");
  const starters = useStarters(tab === "starters" ? search.trim() : "");

  return (
    <>
      <PageHeader title="Recipes">
        <div className="flex flex-wrap justify-end gap-2">
          <Link to="/recipes/flavor-map" className={`${secondaryButton} inline-flex items-center`}>
            Flavor map
          </Link>
          <Link to="/recipes/new" className={`${primaryButton} inline-flex items-center`}>
            New recipe
          </Link>
        </div>
      </PageHeader>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div role="tablist" aria-label="Recipe collections" className="flex gap-1">
          {(
            [
              ["mine", "My recipes"],
              ["starters", "Starter recipes"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              role="tab"
              aria-selected={tab === value}
              onClick={() => {
                setParams(value === "mine" ? {} : { tab: value });
              }}
              className={`min-h-11 rounded-lg border px-3 font-medium ${
                tab === value ? "border-accent bg-surface" : "border-border"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        <label className="min-w-40 flex-1">
          <span className="sr-only">Search recipes</span>
          <input
            type="search"
            placeholder={tab === "mine" ? "Search your recipes" : "Search starters or ingredients"}
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
            }}
            className={inputClass}
          />
        </label>
      </div>

      {tab === "mine" ? (
        <>
          {mine.isPending ? <p role="status">Loading…</p> : null}
          <ErrorText error={mine.error} />
          {mine.data?.length === 0 ? (
            <p className="rounded-xl border border-dashed border-border bg-surface p-6 text-text-muted">
              {search
                ? "No recipes match."
                : "No recipes yet. Write one, or copy a starter recipe."}
            </p>
          ) : null}
          <ul aria-label="My recipes" className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {mine.data?.map((r) => (
              <li key={r.id}>
                <Link
                  to={`/recipes/${r.id}`}
                  className="block h-full rounded-xl border border-border bg-surface p-3 hover:bg-surface-muted"
                >
                  <span className="block font-semibold">{r.title}</span>
                  <AvailabilityText availability={r.availability} />
                  {r.cuisine || r.flavors.length || r.tags.length ? (
                    <span className="block text-sm text-text-muted">
                      {[r.cuisine, ...r.flavors, ...r.tags].filter(Boolean).join(" · ")}
                    </span>
                  ) : null}
                </Link>
              </li>
            ))}
          </ul>
        </>
      ) : (
        <>
          {starters.isPending ? <p role="status">Loading…</p> : null}
          <ErrorText error={starters.error} />
          <ul aria-label="Starter recipes" className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {starters.data?.map((s) => (
              <li key={s.slug}>
                <Link
                  to={`/recipes/starters/${s.slug}`}
                  className="block h-full rounded-xl border border-border bg-surface p-3 hover:bg-surface-muted"
                >
                  <span className="block font-semibold">{s.title}</span>
                  {s.description ? (
                    <span className="block text-sm text-text-muted">{s.description}</span>
                  ) : null}
                  <span className="block text-sm text-text-muted">
                    {[s.cuisine, ...s.flavors, ...s.tags].join(" · ")}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

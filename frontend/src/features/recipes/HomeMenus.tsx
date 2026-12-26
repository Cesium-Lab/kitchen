import { useEffect, useState, type ReactElement } from "react";
import { Link, useSearchParams } from "react-router";

import { ApiRequestError } from "../../api/errors";
import { ErrorText } from "../../components/ErrorText";
import { CollapsibleSection } from "../../components/CollapsibleSection";
import { inputClass, secondaryButton } from "../../components/Section";
import { useAllProducts } from "../inventory/api";
import { useAddItem, useDefaultListId } from "../shopping/api";
import { useSuggestions, type SuggestedRecipe } from "./api";

function href(r: SuggestedRecipe): string {
  return r.source === "starter" ? `/recipes/starters/${r.id}` : `/recipes/${r.id}`;
}

function RecipeLine({
  recipe,
  detail,
}: {
  recipe: SuggestedRecipe;
  detail?: string;
}): ReactElement {
  return (
    <li>
      <Link
        to={href(recipe)}
        className="block h-full rounded-lg border border-border bg-bg p-2 hover:bg-surface-muted"
      >
        <span className="block font-medium">{recipe.title}</span>
        <span className="block text-sm text-text-muted">
          {[
            recipe.quick ? "quick" : null,
            recipe.source === "starter" ? "starter" : null,
            recipe.probably ? "probably" : null,
            detail,
          ]
            .filter(Boolean)
            .join(" · ")}
        </span>
      </Link>
    </li>
  );
}

/** "Buy X → unlocks N recipes". Adding to the list is an explicit tap. */
function UnlockButton({
  householdId,
  productId,
  label,
}: {
  householdId: string;
  productId: string | null;
  label: string;
}): ReactElement {
  const listId = useDefaultListId(householdId);
  const add = useAddItem(householdId);
  if (
    add.isSuccess ||
    (add.error instanceof ApiRequestError && add.error.code === "ALREADY_EXISTS")
  ) {
    return <span className="text-sm text-text-muted">On your list</span>;
  }
  return (
    <button
      type="button"
      disabled={!listId || add.isPending}
      aria-label={`Add ${label} to the shopping list`}
      onClick={() => {
        if (listId) add.mutate({ listId, body: productId ? { product_id: productId } : { label } });
      }}
      className={secondaryButton}
    >
      Add to list
    </button>
  );
}

export function MakeSomethingNow({ householdId }: { householdId: string }): ReactElement {
  const suggestions = useSuggestions(householdId, "make_now", []);
  const s = suggestions.data;
  return (
    <CollapsibleSection
      id="home-make-now"
      title="Make something now"
      description="From what you have. Snacks and quick ones first."
    >
      {suggestions.isPending ? <p role="status">Loading…</p> : null}
      <ErrorText error={suggestions.error} />
      {s && s.can_make_now.length === 0 && s.almost.length === 0 ? (
        <p className="text-text-muted">
          Nothing yet. Link recipe ingredients to your products, or{" "}
          <Link to="/recipes?tab=starters" className="text-accent underline">
            browse the starter recipes
          </Link>
          .
        </p>
      ) : null}
      {s?.can_make_now.length ? (
        <ul
          aria-label="Can make now"
          className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3"
        >
          {s.can_make_now.slice(0, 6).map((r) => (
            <RecipeLine key={`${r.source}:${r.id}`} recipe={r} />
          ))}
        </ul>
      ) : null}
      {s?.almost.length ? (
        <>
          <h3 className="mt-3 font-semibold">Almost</h3>
          <ul aria-label="Almost" className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {s.almost.slice(0, 6).map((r) => (
              <RecipeLine
                key={`${r.source}:${r.id}`}
                recipe={r}
                detail={`need ${r.missing[0] ?? ""}`}
              />
            ))}
          </ul>
        </>
      ) : null}
      {s?.unlocks.length ? (
        <>
          <h3 className="mt-3 font-semibold">Worth buying</h3>
          <ul aria-label="Worth buying" className="space-y-1">
            {s.unlocks.map((u) => (
              <li key={u.product_id ?? u.label} className="flex flex-wrap items-center gap-2">
                <span className="min-w-0 flex-1">
                  Buy <span className="font-medium">{u.label}</span> → unlocks {u.unlocks} recipe
                  {u.unlocks === 1 ? "" : "s"}
                  <span className="block text-sm text-text-muted">{u.recipes.join(", ")}</span>
                </span>
                <UnlockButton householdId={householdId} productId={u.product_id} label={u.label} />
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </CollapsibleSection>
  );
}

export function UseSomethingUp({
  householdId,
  suggested,
}: {
  householdId: string;
  suggested: { id: string; name: string }[];
}): ReactElement {
  const products = useAllProducts(householdId);
  const [params] = useSearchParams();
  // "Find recipes" from an inventory selection arrives as /?use=id1,id2#use-up.
  const fromUrl = (params.get("use") ?? "").split(",").filter(Boolean);
  const [picked, setPicked] = useState<string[]>(() =>
    fromUrl.length ? fromUrl : suggested.slice(0, 3).map((p) => p.id),
  );
  const [extra, setExtra] = useState<{ id: string; name: string }[]>([]);
  const results = useSuggestions(householdId, "use_up", picked);
  const named = new Map([
    ...(products.data ?? []).map((p) => [p.id, p.name] as const),
    ...suggested.map((s) => [s.id, s.name] as const),
  ]);
  const chips = [
    ...suggested,
    ...[...picked, ...extra.map((e) => e.id)]
      .filter((id, i, all) => all.indexOf(id) === i && !suggested.some((s) => s.id === id))
      .map((id) => ({ id, name: named.get(id) ?? "…" })),
  ];
  useEffect(() => {
    if (fromUrl.length) document.getElementById("home-use-up")?.scrollIntoView({ block: "start" });
    // Only on arrival.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const toggle = (id: string): void => {
    setPicked((all) => (all.includes(id) ? all.filter((x) => x !== id) : [...all, id]));
  };
  return (
    <CollapsibleSection
      id="home-use-up"
      title="Use something up"
      description="Pick what to use. Things close to their date are suggested."
    >
      <div className="flex flex-wrap gap-2" role="group" aria-label="Ingredients to use up">
        {chips.map((c) => (
          <label
            key={c.id}
            className="flex min-h-11 cursor-pointer items-center gap-2 rounded-full border border-border px-3 has-[:checked]:border-accent has-[:checked]:font-semibold"
          >
            <input
              type="checkbox"
              checked={picked.includes(c.id)}
              onChange={() => {
                toggle(c.id);
              }}
              className="accent-[var(--cs-accent)]"
            />
            {c.name}
          </label>
        ))}
        <label className="min-w-48">
          <span className="sr-only">Add something to use up</span>
          <select
            value=""
            onChange={(e) => {
              const p = products.data?.find((x) => x.id === e.target.value);
              if (!p) return;
              setExtra((all) =>
                all.some((x) => x.id === p.id) ? all : [...all, { id: p.id, name: p.name }],
              );
              setPicked((all) => (all.includes(p.id) ? all : [...all, p.id]));
            }}
            className={inputClass}
          >
            <option value="">Add something…</option>
            {products.data?.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <ErrorText error={results.error} />
      {picked.length === 0 ? (
        <p className="mt-2 text-text-muted">Pick something to see recipes that use it.</p>
      ) : null}
      {picked.length && results.data?.ranked.length === 0 ? (
        <p className="mt-2 text-text-muted">No recipes use these yet.</p>
      ) : null}
      {results.data?.ranked.length ? (
        <ul
          aria-label="Recipes that use them"
          className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3"
        >
          {results.data.ranked.slice(0, 9).map((r) => (
            <RecipeLine
              key={`${r.source}:${r.id}`}
              recipe={r}
              detail={`uses ${String(r.used_picked.length)} · ${
                r.tier === "can_make_now"
                  ? "can make now"
                  : r.tier === "almost"
                    ? `need ${r.missing[0] ?? ""}`
                    : `needs ${String(r.missing.length)} more`
              }`}
            />
          ))}
        </ul>
      ) : null}
    </CollapsibleSection>
  );
}

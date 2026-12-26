import { useState, type ReactElement } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { inputClass, primaryButton, secondaryButton, Section } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useProductBatches } from "../inventory/api";
import { formatAmount, formatDate, type BaseUnit } from "../inventory/format";
import { PackageCard } from "../inventory/PackageCard";
import { useLocations } from "../settings/api";
import {
  useArchiveRecipe,
  useCook,
  useCooks,
  usePreview,
  useRecipe,
  type CookResponse,
  type IngredientPreview,
  type Preview,
  type Recipe,
} from "./api";
import { AvailabilityText } from "./AvailabilityText";
import { LinkedText } from "./LinkedText";

function amount(quantity: string | null, unit: BaseUnit | null): string {
  return quantity && unit ? formatAmount(quantity, unit) : "";
}

function statusText(i: IngredientPreview): { text: string; tone: string } {
  switch (i.status) {
    case "covered":
      return { text: "Have enough", tone: "text-accent" };
    case "short":
      return { text: `Short ${amount(i.shortage, i.unit)}`, tone: "text-warning" };
    case "probably":
      return {
        text: `Probably: ${amount(i.shortage, i.unit)} more needed unless a package without an amount covers it`,
        tone: "text-warning",
      };
    case "unmeasured":
      return { text: "No amount in the recipe (not deducted)", tone: "text-text-muted" };
    case "incompatible":
      return {
        text: "This unit can't be compared with how it's tracked (not deducted)",
        tone: "text-text-muted",
      };
    case "unmapped":
      return { text: "Not linked to stock", tone: "text-text-muted" };
    case "skipped":
      return { text: "Optional, left out", tone: "text-text-muted" };
  }
}

/** One product's packages with the usual quick updates (used up, about half left …). */
function ProductPackages({
  householdId,
  productId,
  onlyIds,
}: {
  householdId: string;
  productId: string;
  onlyIds?: string[];
}): ReactElement | null {
  const batches = useProductBatches(householdId, productId);
  const locations = useLocations(householdId);
  const shown = (batches.data ?? []).filter((b) => !onlyIds || onlyIds.includes(b.id));
  if (!shown.length) return null;
  return (
    <ul aria-label="Packages" className="mt-2 space-y-2">
      {shown.map((batch) => (
        <PackageCard
          key={`${batch.id}:${String(batch.version)}`}
          householdId={householdId}
          batch={batch}
          locations={locations.data ?? []}
          suggested={false}
        />
      ))}
    </ul>
  );
}

function CookPanel({
  recipe,
  preview,
  acknowledged,
  onCooked,
}: {
  recipe: Recipe;
  preview: Preview;
  acknowledged: string[];
  onCooked: (result: CookResponse) => void;
}): ReactElement {
  const { householdId } = useHousehold();
  const cook = useCook(householdId, recipe.id);
  const [acknowledge, setAcknowledge] = useState(false);
  const complete = preview.complete_possible;
  const notDeducted = preview.ingredients.filter((i) =>
    ["unmapped", "unmeasured", "incompatible"].includes(i.status),
  );
  const run = (): void => {
    cook.mutate(
      {
        recipe_version: preview.recipe_version,
        servings: preview.servings,
        mode: complete ? "complete" : "partial",
        acknowledge_partial: !complete && acknowledge,
        include_optional: preview.include_optional,
        acknowledged_past_batch_ids: acknowledged,
        allocations: preview.ingredients.flatMap((i) =>
          i.allocations.map((a) => ({
            ingredient_id: i.ingredient_id,
            batch_id: a.batch_id,
            quantity: a.quantity,
            expected_version: a.expected_version,
          })),
        ),
      },
      { onSuccess: onCooked },
    );
  };
  return (
    <Section title="Cook it">
      {complete ? (
        <p>Everything with an amount is covered. Cooking deducts it from your packages.</p>
      ) : (
        <>
          <p>Some ingredients aren't fully covered. You can still record what you used.</p>
          <label className="mt-2 flex min-h-11 items-center gap-2">
            <input
              type="checkbox"
              checked={acknowledge}
              onChange={(e) => {
                setAcknowledge(e.target.checked);
              }}
            />
            Record a partial cook: only what's covered gets deducted
          </label>
        </>
      )}
      {notDeducted.length ? (
        <p className="mt-2 text-sm text-text-muted">
          Not deducted either way: {notDeducted.map((i) => i.label).join(", ")}.
        </p>
      ) : null}
      <ErrorText error={cook.error} />
      {cook.uncertain ? (
        <p className="text-sm text-text-muted">
          We couldn't confirm that was saved. Pressing it again is safe: it won't deduct twice.
        </p>
      ) : null}
      <button
        type="button"
        disabled={cook.isPending || (!complete && !acknowledge)}
        onClick={run}
        className={`${primaryButton} mt-3`}
      >
        {cook.isPending ? "Saving…" : complete ? "Cook it" : "Record what I used"}
      </button>
    </Section>
  );
}

function PostCookReview({
  recipe,
  result,
  onDone,
}: {
  recipe: Recipe;
  result: CookResponse;
  onDone: () => void;
}): ReactElement {
  const { householdId } = useHousehold();
  const cooked = result.cook;
  const names = new Map(recipe.ingredients.map((i) => [i.product_id, i.product_name]));
  return (
    <Section
      title="Cooked. Anything to update?"
      description="Mark packages used up or update what's left. Skipping this is fine."
    >
      <p role="status">
        Recorded {cooked.mode === "partial" ? "a partial cook" : "the cook"} of {cooked.servings}{" "}
        servings.
        {cooked.deducted.length
          ? ` Deducted ${cooked.deducted
              .map((d) => `${formatAmount(d.quantity, d.unit)} ${d.product_name}`)
              .join(", ")}.`
          : ""}
      </p>
      {cooked.not_deducted.length ? (
        <ul className="mt-1 text-sm text-text-muted">
          {cooked.not_deducted.map((n) => (
            <li key={n.label}>
              {n.label}: {n.reason}
            </li>
          ))}
        </ul>
      ) : null}
      <div className="mt-3 space-y-3">
        {result.affected_product_ids.map((pid) => (
          <div key={pid}>
            <h3 className="font-semibold">{names.get(pid) ?? "Product"}</h3>
            <ProductPackages householdId={householdId} productId={pid} />
          </div>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        <Link
          to={`/leftovers/new?name=${encodeURIComponent(recipe.title)}&cook=${cooked.id}`}
          className={`${secondaryButton} inline-flex items-center`}
        >
          Save leftovers
        </Link>
        <button type="button" onClick={onDone} className={primaryButton}>
          Done
        </button>
      </div>
    </Section>
  );
}

export function RecipePage(): ReactElement {
  const { recipeId = "" } = useParams();
  const { householdId } = useHousehold();
  const recipe = useRecipe(householdId, recipeId);
  if (recipe.isPending) return <p role="status">Loading…</p>;
  if (recipe.isError) return <ErrorText error={recipe.error} />;
  return <RecipeView key={recipe.data.id} recipe={recipe.data} />;
}

function RecipeView({ recipe }: { recipe: Recipe }): ReactElement {
  const { householdId } = useHousehold();
  const navigate = useNavigate();
  const archive = useArchiveRecipe(householdId);
  const cooks = useCooks(householdId, recipe.id);
  const [servings, setServings] = useState(recipe.base_servings);
  const [includeOptional, setIncludeOptional] = useState(false);
  const [acknowledged, setAcknowledged] = useState<string[]>([]);
  const [confirmed, setConfirmed] = useState<string[]>([]);
  const [result, setResult] = useState<CookResponse | null>(null);
  const validServings = /^\d{1,4}(\.\d{1,2})?$/.test(servings.trim()) && Number(servings) > 0;
  const preview = usePreview(
    householdId,
    recipe.id,
    {
      servings: validServings ? servings.trim() : recipe.base_servings,
      include_optional: includeOptional,
      acknowledged_past_batch_ids: acknowledged,
    },
    !result,
  );
  const p = preview.data;
  const toCheck =
    p?.ingredients.filter((i) => i.needs_check && !confirmed.includes(i.ingredient_id)) ?? [];
  const hasOptional = recipe.ingredients.some((i) => i.optional);

  return (
    <>
      <PageHeader title={recipe.title}>
        <div className="flex flex-wrap justify-end gap-2">
          <Link
            to={`/recipes/${recipe.id}/edit`}
            className={`${secondaryButton} inline-flex items-center`}
          >
            Edit
          </Link>
          <button
            type="button"
            disabled={archive.isPending}
            onClick={() => {
              archive.mutate(recipe.id, {
                onSuccess: () => {
                  void navigate("/recipes");
                },
              });
            }}
            className={secondaryButton}
          >
            Archive
          </button>
        </div>
      </PageHeader>
      <div className="space-y-4">
        {recipe.archived_at ? <p className="text-warning">This recipe is archived.</p> : null}
        {recipe.cuisine || recipe.flavors.length ? (
          <p className="text-sm text-text-muted">
            {[recipe.cuisine, ...recipe.flavors].filter(Boolean).join(" · ")}
          </p>
        ) : null}
        {recipe.description ? (
          <LinkedText className="whitespace-pre-line text-text-muted" text={recipe.description} />
        ) : null}
        <ErrorText error={archive.error} />
        {result ? (
          <PostCookReview
            recipe={recipe}
            result={result}
            onDone={() => {
              setResult(null);
              setConfirmed([]);
            }}
          />
        ) : null}

        <Section title="Ingredients">
          <div className="mb-3 flex flex-wrap items-end gap-3">
            <label className="w-28">
              <span className="text-sm font-medium">Servings</span>
              <input
                inputMode="decimal"
                value={servings}
                onChange={(e) => {
                  setServings(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
            {recipe.yield_text ? (
              <span className="pb-3 text-text-muted">
                Makes {recipe.yield_text} per{" "}
                {recipe.base_servings === "1" ? "batch" : `${recipe.base_servings} servings`}
              </span>
            ) : null}
            {hasOptional ? (
              <label className="flex min-h-11 items-center gap-2">
                <input
                  type="checkbox"
                  checked={includeOptional}
                  onChange={(e) => {
                    setIncludeOptional(e.target.checked);
                  }}
                />
                Include optional ingredients
              </label>
            ) : null}
          </div>
          {!validServings ? (
            <p role="alert" className="text-sm text-danger">
              Servings must be a number greater than zero.
            </p>
          ) : null}
          <AvailabilityText availability={recipe.availability} />
          <ErrorText error={preview.error} />
          <ul aria-label="Ingredients" className="mt-2 divide-y divide-border">
            {(p?.ingredients ?? []).map((i) => {
              const status = statusText(i);
              const source = recipe.ingredients.find((r) => r.id === i.ingredient_id);
              return (
                <li key={i.ingredient_id} className="py-2">
                  <p>
                    {i.amount_text ? <span className="font-semibold">{i.amount_text} </span> : null}
                    {i.label}
                    {i.note ? <span className="text-text-muted"> ({i.note})</span> : null}
                    {i.optional ? <span className="text-text-muted"> · optional</span> : null}
                    {i.product_name && i.product_name.toLowerCase() !== i.label.toLowerCase() ? (
                      <span className="text-text-muted"> · {i.product_name}</span>
                    ) : null}
                  </p>
                  <p className={`text-sm ${status.tone}`}>{status.text}</p>
                  {source?.linked_recipe_id ? (
                    <p className="text-sm">
                      Or make it:{" "}
                      <Link
                        to={`/recipes/${source.linked_recipe_id}`}
                        className="text-accent underline"
                      >
                        {source.linked_recipe_title}
                      </Link>
                    </p>
                  ) : null}
                  {i.past_date_packages.length ? (
                    <div className="mt-1 text-sm">
                      {i.past_date_packages.map((pkg) => (
                        <label key={pkg.batch_id} className="flex min-h-11 items-center gap-2">
                          <input
                            type="checkbox"
                            checked={acknowledged.includes(pkg.batch_id)}
                            onChange={(e) => {
                              setAcknowledged((all) =>
                                e.target.checked
                                  ? [...all, pkg.batch_id]
                                  : all.filter((x) => x !== pkg.batch_id),
                              );
                            }}
                          />
                          Use the past-date package ({amount(pkg.quantity, pkg.unit)}
                          {pkg.expires_on ? `, date ${formatDate(pkg.expires_on)}` : ""})
                        </label>
                      ))}
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        </Section>

        {!result && toCheck.length ? (
          <Section
            title="Check the amounts that matter"
            description="These are rough estimates close to what the recipe needs. Confirm or update them before cooking."
          >
            <ul className="space-y-3">
              {toCheck.map((i) => (
                <li key={i.ingredient_id}>
                  <p className="font-semibold">
                    {i.label}: need {amount(i.required, i.unit)}
                  </p>
                  {i.product_id ? (
                    <ProductPackages householdId={householdId} productId={i.product_id} />
                  ) : null}
                  <button
                    type="button"
                    onClick={() => {
                      setConfirmed((all) => [...all, i.ingredient_id]);
                    }}
                    className={`${secondaryButton} mt-2`}
                  >
                    Looks right
                  </button>
                </li>
              ))}
            </ul>
          </Section>
        ) : null}

        {!result && p && validServings && !recipe.archived_at ? (
          <CookPanel
            key={`${String(p.recipe_version)}:${p.servings}:${String(p.complete_possible)}`}
            recipe={recipe}
            preview={p}
            acknowledged={acknowledged}
            onCooked={(r) => {
              setResult(r);
            }}
          />
        ) : null}

        <Section title="Instructions">
          {recipe.instructions ? (
            <LinkedText className="whitespace-pre-line" text={recipe.instructions} />
          ) : (
            <p className="text-text-muted">No instructions yet.</p>
          )}
        </Section>

        {cooks.data?.length ? (
          <Section title="Cooked before">
            <ul className="text-sm">
              {cooks.data.map((c) => (
                <li key={c.id}>
                  {new Date(c.cooked_at).toLocaleDateString()} · {c.servings} servings
                  {c.mode === "partial" ? " · partial" : ""}
                </li>
              ))}
            </ul>
          </Section>
        ) : null}
      </div>
    </>
  );
}

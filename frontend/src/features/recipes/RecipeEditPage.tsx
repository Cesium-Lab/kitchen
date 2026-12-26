import { useState, type ReactElement, type SubmitEvent } from "react";
import { useNavigate, useParams } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { inputClass, primaryButton, secondaryButton, Section } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useAllProducts, type Product } from "../inventory/api";
import { isValidQuantity } from "../inventory/decimal";
import { UNIT_OPTIONS, type InputUnit } from "../inventory/format";
import { useRecipe, useRecipes, useSaveRecipe, type IngredientIn, type Recipe } from "./api";

type Row = {
  key: string;
  label: string;
  note: string;
  quantity: string;
  unit: InputUnit | "";
  productId: string;
  linkedId: string;
  optional: boolean;
};

const ALL_UNITS: { value: InputUnit; label: string }[] = [
  ...UNIT_OPTIONS.each,
  ...UNIT_OPTIONS.g,
  ...UNIT_OPTIONS.ml,
];

function emptyRow(): Row {
  return {
    key: crypto.randomUUID(),
    label: "",
    note: "",
    quantity: "",
    unit: "",
    productId: "",
    linkedId: "",
    optional: false,
  };
}

function rowsFrom(recipe: Recipe | undefined): Row[] {
  if (!recipe?.ingredients.length) return [emptyRow()];
  return recipe.ingredients.map((i) => ({
    key: i.id,
    label: i.label,
    note: i.note ?? "",
    quantity: i.quantity ?? "",
    unit: i.unit ?? "",
    productId: i.product_id ?? "",
    linkedId: i.linked_recipe_id ?? "",
    optional: i.optional,
  }));
}

export function RecipeEditPage(): ReactElement {
  const { recipeId } = useParams();
  const { householdId } = useHousehold();
  const recipe = useRecipe(householdId, recipeId ?? null);
  if (recipeId && recipe.isPending) return <p role="status">Loading…</p>;
  if (recipeId && recipe.isError) return <ErrorText error={recipe.error} />;
  return <RecipeForm key={recipe.data?.version ?? "new"} recipe={recipe.data} />;
}

function IngredientRow({
  row,
  index,
  products,
  recipes,
  onChange,
  onRemove,
}: {
  row: Row;
  index: number;
  products: Product[];
  recipes: { id: string; title: string }[];
  onChange: (next: Row) => void;
  onRemove: () => void;
}): ReactElement {
  const set = <K extends keyof Row>(key: K, value: Row[K]): void => {
    onChange({ ...row, [key]: value });
  };
  const n = String(index + 1);
  return (
    <li className="space-y-2 rounded-lg border border-border bg-bg p-3">
      <div className="grid gap-2 sm:grid-cols-[1fr_6rem_8rem]">
        <label className="block">
          <span className="text-sm font-medium">Ingredient {n}</span>
          <input
            maxLength={120}
            value={row.label}
            onChange={(e) => {
              set("label", e.target.value);
            }}
            className={`${inputClass} mt-1`}
          />
        </label>
        <label className="block">
          <span className="text-sm font-medium">Amount</span>
          <input
            inputMode="decimal"
            aria-label={`Amount for ingredient ${n}`}
            value={row.quantity}
            onChange={(e) => {
              set("quantity", e.target.value);
            }}
            className={`${inputClass} mt-1`}
          />
        </label>
        <label className="block">
          <span className="text-sm font-medium">Unit</span>
          <select
            aria-label={`Unit for ingredient ${n}`}
            value={row.unit}
            onChange={(e) => {
              set("unit", e.target.value as InputUnit | "");
            }}
            className={`${inputClass} mt-1`}
          >
            <option value="">—</option>
            {ALL_UNITS.map((u) => (
              <option key={u.value} value={u.value}>
                {u.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="grid gap-2 sm:grid-cols-3">
        <label className="block">
          <span className="text-sm font-medium">Uses product</span>
          <select
            aria-label={`Product for ingredient ${n}`}
            value={row.productId}
            onChange={(e) => {
              set("productId", e.target.value);
            }}
            className={`${inputClass} mt-1`}
          >
            <option value="">Not linked (never deducted)</option>
            {products.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="text-sm font-medium">Note (optional)</span>
          <input
            maxLength={120}
            aria-label={`Note for ingredient ${n}`}
            placeholder="e.g. minced"
            value={row.note}
            onChange={(e) => {
              set("note", e.target.value);
            }}
            className={`${inputClass} mt-1`}
          />
        </label>
        <label className="block">
          <span className="text-sm font-medium">Or make it with</span>
          <select
            aria-label={`Recipe that makes ingredient ${n}`}
            value={row.linkedId}
            onChange={(e) => {
              set("linkedId", e.target.value);
            }}
            className={`${inputClass} mt-1`}
          >
            <option value="">No recipe</option>
            {recipes.map((r) => (
              <option key={r.id} value={r.id}>
                {r.title}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <label className="flex min-h-11 items-center gap-2">
          <input
            type="checkbox"
            checked={row.optional}
            onChange={(e) => {
              set("optional", e.target.checked);
            }}
          />
          Optional
        </label>
        <button
          type="button"
          onClick={onRemove}
          aria-label={`Remove ingredient ${n}`}
          className={secondaryButton}
        >
          Remove
        </button>
      </div>
    </li>
  );
}

function RecipeForm({ recipe }: { recipe: Recipe | undefined }): ReactElement {
  const { householdId } = useHousehold();
  const navigate = useNavigate();
  const products = useAllProducts(householdId);
  const others = useRecipes(householdId, "");
  const save = useSaveRecipe(householdId);
  const [title, setTitle] = useState(recipe?.title ?? "");
  const [description, setDescription] = useState(recipe?.description ?? "");
  const [servings, setServings] = useState(recipe?.base_servings ?? "4");
  const [yieldText, setYieldText] = useState(recipe?.yield_text ?? "");
  const [minutes, setMinutes] = useState(recipe?.total_minutes ? String(recipe.total_minutes) : "");
  const [tags, setTags] = useState(recipe?.tags.join(", ") ?? "");
  const [cuisine, setCuisine] = useState(recipe?.cuisine ?? "");
  const [flavors, setFlavors] = useState(recipe?.flavors.join(", ") ?? "");
  const [instructions, setInstructions] = useState(recipe?.instructions ?? "");
  const [rows, setRows] = useState<Row[]>(() => rowsFrom(recipe));
  const [problem, setProblem] = useState<string | null>(null);

  const linkable = (others.data ?? []).filter((r) => r.id !== recipe?.id);

  const submit = (event: SubmitEvent<HTMLFormElement>): void => {
    event.preventDefault();
    const filled = rows.filter((r) => r.label.trim());
    const badAmount = filled.find(
      (r) =>
        (r.quantity.trim() !== "") !== (r.unit !== "") ||
        (r.quantity && !isValidQuantity(r.quantity)),
    );
    const words = (text: string): string[] =>
      text
        .split(",")
        .map((t) => t.trim().toLowerCase().replace(/\s+/g, "-"))
        .filter(Boolean);
    const tagList = words(tags);
    const found = !title.trim()
      ? "Give the recipe a title."
      : !/^\d{1,4}(\.\d{1,2})?$/.test(servings.trim()) || Number(servings) <= 0
        ? "Servings must be a number greater than zero."
        : minutes && !/^\d{1,5}$/.test(minutes.trim())
          ? "Total time is in whole minutes."
          : badAmount
            ? `“${badAmount.label}” needs both an amount and a unit, or neither.`
            : null;
    if (found) {
      setProblem(found);
      return;
    }
    setProblem(null);
    const ingredients: IngredientIn[] = filled.map((r) => ({
      label: r.label.trim(),
      note: r.note.trim() || null,
      product_id: r.productId || null,
      linked_recipe_id: r.linkedId || null,
      ...(r.quantity.trim() && r.unit ? { quantity: r.quantity.trim(), unit: r.unit } : {}),
      optional: r.optional,
    }));
    const fields = {
      title: title.trim(),
      description: description.trim() || null,
      base_servings: servings.trim(),
      yield_text: yieldText.trim() || null,
      instructions,
      tags: tagList,
      cuisine: cuisine.trim() || null,
      flavors: words(flavors),
      total_minutes: minutes ? Number(minutes) : null,
      ingredients,
    };
    save.mutate(
      {
        id: recipe?.id ?? null,
        body: recipe ? { expected_version: recipe.version, ...fields } : fields,
      },
      {
        onSuccess: (saved) => {
          void navigate(`/recipes/${saved.id}`);
        },
      },
    );
  };

  return (
    <>
      <PageHeader title={recipe ? `Edit ${recipe.title}` : "New recipe"} />
      <form onSubmit={submit} noValidate className="space-y-4">
        <Section title="About">
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block sm:col-span-2">
              <span className="text-sm font-medium">Title</span>
              <input
                maxLength={120}
                value={title}
                onChange={(e) => {
                  setTitle(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
            <label className="block">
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
            <label className="block">
              <span className="text-sm font-medium">Makes (optional)</span>
              <input
                maxLength={60}
                placeholder="e.g. ¾ cup, 6 rice balls"
                value={yieldText}
                onChange={(e) => {
                  setYieldText(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
            <label className="block">
              <span className="text-sm font-medium">Total time in minutes (optional)</span>
              <input
                inputMode="numeric"
                value={minutes}
                onChange={(e) => {
                  setMinutes(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
            <label className="block">
              <span className="text-sm font-medium">Tags (comma separated)</span>
              <input
                placeholder="e.g. snack, breakfast"
                value={tags}
                onChange={(e) => {
                  setTags(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
            <label className="block">
              <span className="text-sm font-medium">Cuisine (optional)</span>
              <input
                maxLength={40}
                placeholder="e.g. Mexican, Korean BBQ"
                value={cuisine}
                onChange={(e) => {
                  setCuisine(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
            <label className="block">
              <span className="text-sm font-medium">Flavors (comma separated)</span>
              <input
                placeholder="e.g. charred, citrusy, spicy"
                value={flavors}
                onChange={(e) => {
                  setFlavors(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
            <label className="block sm:col-span-2">
              <span className="text-sm font-medium">Description (optional)</span>
              <textarea
                rows={2}
                value={description}
                onChange={(e) => {
                  setDescription(e.target.value);
                }}
                className={`${inputClass} mt-1 py-2`}
              />
            </label>
          </div>
        </Section>
        <Section
          title="Ingredients"
          description="Link an ingredient to a product to check stock and deduct it when you cook. Unlinked ones are just notes."
        >
          <ol className="space-y-2">
            {rows.map((row, index) => (
              <IngredientRow
                key={row.key}
                row={row}
                index={index}
                products={products.data ?? []}
                recipes={linkable}
                onChange={(next) => {
                  setRows((all) => all.map((r) => (r.key === row.key ? next : r)));
                }}
                onRemove={() => {
                  setRows((all) => all.filter((r) => r.key !== row.key));
                }}
              />
            ))}
          </ol>
          <button
            type="button"
            onClick={() => {
              setRows((all) => [...all, emptyRow()]);
            }}
            className={`${secondaryButton} mt-3`}
          >
            Add ingredient
          </button>
        </Section>
        <Section title="Instructions">
          <label className="block">
            <span className="sr-only">Instructions</span>
            <textarea
              rows={8}
              value={instructions}
              onChange={(e) => {
                setInstructions(e.target.value);
              }}
              className={`${inputClass} py-2`}
            />
          </label>
        </Section>
        {problem ? (
          <p role="alert" className="text-danger">
            {problem}
          </p>
        ) : null}
        <ErrorText error={save.error} />
        <button type="submit" disabled={save.isPending} className={primaryButton}>
          {save.isPending ? "Saving…" : "Save recipe"}
        </button>
      </form>
    </>
  );
}

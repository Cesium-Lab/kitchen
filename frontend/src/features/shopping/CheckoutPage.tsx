import { useState, type ReactElement, type SubmitEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { inputClass, primaryButton, secondaryButton, Section } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useAllProducts, useCreateProduct, type Product } from "../inventory/api";
import { isValidQuantity } from "../inventory/decimal";
import { BASE_UNIT_LABELS, UNIT_OPTIONS, type BaseUnit, type InputUnit } from "../inventory/format";
import { ACCEPTED_TYPES, prepareForUpload } from "../capture/photo";
import { useLocations } from "../settings/api";
import { RECEIPT_MAX_EDGE, uploadReceiptImage } from "../trips/api";
import { itemAmountText, linePrefill } from "./amounts";
import { useCheckout, useShoppingList, type CheckoutLine, type ShoppingItem } from "./api";

const NEW_PRODUCT = "__new__";
const NO_STOCK = "__no_stock__";

type Draft = {
  version: number; // the item version this review started from
  choice: string; // product id, NEW_PRODUCT, NO_STOCK or "" (not chosen yet)
  newBase: BaseUnit;
  unknown: boolean;
  quantity: string;
  unit: InputUnit;
  packages: string;
  location: string;
  expiresOn: string;
  price: string;
  complete: boolean;
  skip: boolean; // leave on the list for now
};

function initialDraft(
  item: ShoppingItem,
  product: Product | undefined,
  fallbackLocation: string,
): Draft {
  const prefill = linePrefill(item, product);
  return {
    version: item.version,
    choice: item.product_id ?? "",
    newBase: item.target?.unit ?? "each",
    unknown: false,
    quantity: prefill.quantity,
    unit: prefill.unit,
    packages: String(prefill.packageCount),
    location: product?.default_location_id ?? fallbackLocation,
    expiresOn: "",
    price: "",
    complete: false,
    skip: false,
  };
}

function baseUnitOf(draft: Draft, products: Product[]): BaseUnit {
  if (draft.choice === NEW_PRODUCT) return draft.newBase;
  return products.find((p) => p.id === draft.choice)?.base_unit ?? "each";
}

const PRICE = /^\d{1,12}(\.\d{1,2})?$/;

/** A free-text item's list amount that can't be compared with the chosen product
 * (e.g. 5 kg on the list, stocked as a product tracked by volume). */
function amountMismatch(item: ShoppingItem, draft: Draft, products: Product[]): boolean {
  if (item.product_id || !item.target) return false;
  if (draft.choice === "" || draft.choice === NO_STOCK) return false;
  return baseUnitOf(draft, products) !== item.target.unit;
}

function problemWith(item: ShoppingItem, draft: Draft, products: Product[]): string | null {
  if (draft.choice === "") return "Choose a product, create one, or mark it as not stocked.";
  if (amountMismatch(item, draft, products) && !draft.complete)
    return "The list amount can't be compared with this product. Tick “Done with this item” to check it off.";
  if (draft.price && !PRICE.test(draft.price.trim())) return "Enter the price like 4.99.";
  if (draft.choice === NO_STOCK) return null;
  if (!draft.location) return "Choose where it's stored.";
  if (!draft.unknown && !isValidQuantity(draft.quantity))
    return "Enter the amount per package (greater than zero).";
  const count = Number(draft.packages);
  if (!Number.isInteger(count) || count < 1 || count > 50) return "Packages must be 1 to 50.";
  return null;
}

function LineCard({
  item,
  draft,
  products,
  locations,
  onChange,
  problem,
}: {
  item: ShoppingItem;
  draft: Draft;
  products: Product[];
  locations: { id: string; name: string }[];
  onChange: (next: Draft) => void;
  problem: string | null;
}): ReactElement {
  const set = <K extends keyof Draft>(key: K, value: Draft[K]): void => {
    onChange({ ...draft, [key]: value });
  };
  const linked = products.find((p) => p.id === item.product_id);
  const base = baseUnitOf(draft, products);
  const unit = UNIT_OPTIONS[base].some((u) => u.value === draft.unit) ? draft.unit : base;
  const amount = itemAmountText(item, linked?.package_label);
  const stocking = draft.choice !== NO_STOCK;

  if (draft.skip) {
    return (
      <Section title={item.label}>
        <p className="text-text-muted">Left on the list for next time.</p>
        <button
          type="button"
          onClick={() => {
            set("skip", false);
          }}
          className={`${secondaryButton} mt-2`}
        >
          Include it
        </button>
      </Section>
    );
  }

  return (
    <Section title={item.label} {...(amount ? { description: `On the list: ${amount}` } : {})}>
      <div className="space-y-3">
        {item.product_id ? (
          <p>
            Stocking as <span className="font-semibold">{linked?.name ?? item.product_name}</span>
          </p>
        ) : (
          <label className="block">
            <span className="text-sm font-medium">Stock it as</span>
            <select
              value={draft.choice}
              onChange={(e) => {
                const choice = e.target.value;
                const product = products.find((p) => p.id === choice);
                const prefill = linePrefill(item, product);
                onChange({
                  ...draft,
                  choice,
                  ...(product
                    ? {
                        quantity: prefill.quantity,
                        unit: prefill.unit,
                        packages: String(prefill.packageCount),
                        location: product.default_location_id ?? draft.location,
                      }
                    : {}),
                });
              }}
              className={`${inputClass} mt-1`}
            >
              <option value="">Choose…</option>
              <option value={NEW_PRODUCT}>New product named “{item.label}”</option>
              <option value={NO_STOCK}>Bought it, but don't track it in inventory</option>
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.brand ? `${p.name} · ${p.brand}` : p.name}
                </option>
              ))}
            </select>
          </label>
        )}
        {draft.choice === NEW_PRODUCT ? (
          <label className="block max-w-xs">
            <span className="text-sm font-medium">Track it by</span>
            <select
              value={draft.newBase}
              onChange={(e) => {
                const next = e.target.value as BaseUnit;
                onChange({ ...draft, newBase: next, unit: next });
              }}
              className={`${inputClass} mt-1`}
            >
              {(Object.keys(BASE_UNIT_LABELS) as BaseUnit[]).map((u) => (
                <option key={u} value={u}>
                  {BASE_UNIT_LABELS[u]}
                </option>
              ))}
            </select>
          </label>
        ) : null}

        {stocking && draft.choice ? (
          <>
            <label className="flex min-h-11 items-center gap-2">
              <input
                type="checkbox"
                checked={draft.unknown}
                onChange={(e) => {
                  set("unknown", e.target.checked);
                }}
              />
              I don't know how much
            </label>
            <div className="grid gap-3 sm:grid-cols-3">
              {!draft.unknown ? (
                <>
                  <label className="block">
                    <span className="text-sm font-medium">Amount per package</span>
                    <input
                      inputMode="decimal"
                      value={draft.quantity}
                      onChange={(e) => {
                        set("quantity", e.target.value);
                      }}
                      className={`${inputClass} mt-1`}
                    />
                  </label>
                  <label className="block">
                    <span className="text-sm font-medium">Unit</span>
                    <select
                      value={unit}
                      onChange={(e) => {
                        set("unit", e.target.value as InputUnit);
                      }}
                      className={`${inputClass} mt-1`}
                    >
                      {UNIT_OPTIONS[base].map((u) => (
                        <option key={u.value} value={u.value}>
                          {u.label}
                        </option>
                      ))}
                    </select>
                  </label>
                </>
              ) : null}
              <label className="block">
                <span className="text-sm font-medium">Packages</span>
                <input
                  type="number"
                  min={1}
                  max={50}
                  value={draft.packages}
                  onChange={(e) => {
                    set("packages", e.target.value);
                  }}
                  className={`${inputClass} mt-1`}
                />
              </label>
              <label className="block">
                <span className="text-sm font-medium">Stored in</span>
                <select
                  value={draft.location}
                  onChange={(e) => {
                    set("location", e.target.value);
                  }}
                  className={`${inputClass} mt-1`}
                >
                  <option value="">Choose…</option>
                  {locations.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block">
                <span className="text-sm font-medium">Best-before (optional)</span>
                <input
                  type="date"
                  value={draft.expiresOn}
                  onChange={(e) => {
                    set("expiresOn", e.target.value);
                  }}
                  className={`${inputClass} mt-1`}
                />
              </label>
            </div>
          </>
        ) : null}
        {draft.choice ? (
          <label className="block max-w-48">
            <span className="text-sm font-medium">Price paid (optional)</span>
            <input
              inputMode="decimal"
              placeholder="e.g. 4.99"
              value={draft.price}
              onChange={(e) => {
                set("price", e.target.value);
              }}
              className={`${inputClass} mt-1`}
            />
          </label>
        ) : null}
        {amountMismatch(item, draft, products) ? (
          <p className="text-sm text-warning">
            The list says {amount}, which can't be compared with how this product is tracked. Tick
            “Done with this item” to check it off anyway.
          </p>
        ) : null}
        {item.target && stocking ? (
          <label className="flex min-h-11 items-center gap-2">
            <input
              type="checkbox"
              checked={draft.complete}
              onChange={(e) => {
                set("complete", e.target.checked);
              }}
            />
            Done with this item, even if I bought less
          </label>
        ) : null}
        <button
          type="button"
          onClick={() => {
            set("skip", true);
          }}
          className={secondaryButton}
        >
          Leave it for later
        </button>
        {problem ? (
          <p role="alert" className="text-sm text-danger">
            {problem}
          </p>
        ) : null}
      </div>
    </Section>
  );
}

function toLine(
  item: ShoppingItem,
  draft: Draft,
  productId: string | null,
  base: BaseUnit,
): CheckoutLine {
  const price = draft.price.trim() ? { purchase_total: draft.price.trim() } : {};
  if (draft.choice === NO_STOCK) {
    return { shopping_item_id: item.id, expected_version: draft.version, stock: false, ...price };
  }
  const unit = UNIT_OPTIONS[base].some((u) => u.value === draft.unit) ? draft.unit : base;
  return {
    shopping_item_id: item.id,
    expected_version: draft.version,
    stock: true,
    ...(item.product_id ? {} : { product_id: productId }),
    location_id: draft.location,
    package_count: Number(draft.packages),
    expires_on: draft.expiresOn || null,
    mark_complete: draft.complete,
    ...(draft.unknown
      ? { quantity_mode: "unknown" }
      : { quantity_mode: "measured", quantity: draft.quantity.trim(), unit }),
    ...price,
  };
}

function localDate(): string {
  const now = new Date();
  const pad = (n: number): string => String(n).padStart(2, "0");
  return `${String(now.getFullYear())}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

export function CheckoutPage(): ReactElement {
  const { householdId } = useHousehold();
  const [params] = useSearchParams();
  const listId = params.get("list");
  const list = useShoppingList(householdId, listId);
  const products = useAllProducts(householdId);
  const locations = useLocations(householdId);
  if (!listId)
    return (
      <p>
        No list chosen. <Link to="/shopping">Back to shopping</Link>
      </p>
    );
  if (list.isPending || products.isPending || locations.isPending)
    return <p role="status">Loading…</p>;
  if (list.isError) return <ErrorText error={list.error} />;
  const items = list.data.items.filter((i) => i.status === "checked");
  return (
    <CheckoutForm
      listId={listId}
      items={items}
      products={products.data ?? []}
      locations={locations.data ?? []}
    />
  );
}

function CheckoutForm({
  listId,
  items,
  products,
  locations,
}: {
  listId: string;
  items: ShoppingItem[];
  products: Product[];
  locations: { id: string; name: string }[];
}): ReactElement {
  const { householdId } = useHousehold();
  const navigate = useNavigate();
  const checkout = useCheckout(householdId);
  const createProduct = useCreateProduct(householdId);
  const fallbackLocation = locations[0]?.id ?? "";
  const [drafts, setDrafts] = useState<Record<string, Draft>>(() =>
    Object.fromEntries(
      items.map((i) => [
        i.id,
        initialDraft(
          i,
          products.find((p) => p.id === i.product_id),
          fallbackLocation,
        ),
      ]),
    ),
  );
  const [merchant, setMerchant] = useState("");
  const [receipt, setReceipt] = useState<File | null>(null);
  const [day, setDay] = useState(localDate());
  const [problems, setProblems] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  // Items ticked elsewhere can appear while this page is open (the list refetches):
  // they get a fresh draft instead of crashing the page.
  const draftFor = (item: ShoppingItem): Draft =>
    drafts[item.id] ??
    initialDraft(
      item,
      products.find((p) => p.id === item.product_id),
      fallbackLocation,
    );
  const included = items.filter((i) => !draftFor(i).skip);

  const submit = async (event: SubmitEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    const found: Record<string, string> = {};
    for (const item of included) {
      const problem = problemWith(item, draftFor(item), products);
      if (problem) found[item.id] = problem;
    }
    setProblems(found);
    if (Object.keys(found).length || included.length === 0) return;
    setBusy(true);
    try {
      // Create new products first; remember them so a retry doesn't create them again.
      const resolved: Record<string, string> = {};
      for (const item of included) {
        const draft = draftFor(item);
        if (draft.choice !== NEW_PRODUCT) continue;
        const created = await createProduct.mutateAsync({
          name: item.label,
          base_unit: draft.newBase,
          default_location_id: draft.location || null,
        });
        resolved[item.id] = created.id;
        setDrafts((d) => ({ ...d, [item.id]: { ...draft, choice: created.id } }));
      }
      const lines = included.map((item) => {
        const draft = draftFor(item);
        const productId = resolved[item.id] ?? (draft.choice || null);
        const base = draft.choice === NEW_PRODUCT ? draft.newBase : baseUnitOf(draft, products);
        return toLine(item, draft, productId, base);
      });
      const today = localDate();
      const [y, m, d] = day.split("-").map(Number);
      const result = await checkout.mutateAsync({
        listId,
        body: {
          merchant: merchant.trim() || null,
          ...(day && day !== today
            ? { purchased_at: new Date(y ?? 1970, (m ?? 1) - 1, d ?? 1, 12).toISOString() }
            : {}),
          lines,
        },
      });
      const packages = result.batches.length;
      const message = `Checked out ${String(lines.length)} item${lines.length === 1 ? "" : "s"}${
        packages
          ? `: ${String(packages)} package${packages === 1 ? "" : "s"} added to inventory`
          : ""
      }.`;
      if (receipt) {
        try {
          const photo = await prepareForUpload(receipt, RECEIPT_MAX_EDGE);
          await uploadReceiptImage(householdId, result.receipt_id, photo);
        } catch {
          // The checkout itself succeeded; let the trip page retry the photo.
          void navigate(`/shopping/trips/${result.receipt_id}?photo=failed`);
          return;
        }
      }
      void navigate(`/shopping?list=${listId}&done=${encodeURIComponent(message)}`);
    } catch {
      // Shown below via ErrorText.
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader title="Check out" />
      {items.length === 0 ? (
        <p>
          Nothing is ticked.{" "}
          <Link to="/shopping" className="font-medium underline">
            Back to the list
          </Link>
        </p>
      ) : (
        <form onSubmit={(e) => void submit(e)} noValidate className="space-y-4">
          <Section title="Trip">
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block">
                <span className="text-sm font-medium">Store (optional)</span>
                <input
                  maxLength={120}
                  value={merchant}
                  onChange={(e) => {
                    setMerchant(e.target.value);
                  }}
                  className={`${inputClass} mt-1`}
                />
              </label>
              <label className="block">
                <span className="text-sm font-medium">Date</span>
                <input
                  type="date"
                  max={localDate()}
                  value={day}
                  onChange={(e) => {
                    setDay(e.target.value);
                  }}
                  className={`${inputClass} mt-1`}
                />
              </label>
            </div>
            <label className="mt-3 block">
              <span className="text-sm font-medium">Receipt photo (optional)</span>
              <input
                type="file"
                accept={ACCEPTED_TYPES}
                onChange={(e) => {
                  setReceipt(e.target.files?.[0] ?? null);
                }}
                className="mt-1 block w-full rounded-lg border border-border bg-bg p-2 text-sm"
              />
              <span className="mt-1 block text-xs text-text-muted">
                Only your household can see it. You can add more on the trip page later.
              </span>
            </label>
          </Section>
          {items.map((item) => (
            <LineCard
              key={item.id}
              item={item}
              draft={draftFor(item)}
              products={products}
              locations={locations}
              problem={problems[item.id] ?? null}
              onChange={(next) => {
                setDrafts((d) => ({ ...d, [item.id]: next }));
              }}
            />
          ))}
          <ErrorText error={createProduct.error ?? checkout.error} />
          {checkout.uncertain ? (
            <p className="text-sm text-text-muted">
              We couldn't confirm the checkout. Pressing it again is safe: nothing is added twice.
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <button
              type="submit"
              disabled={busy || included.length === 0}
              className={primaryButton}
            >
              {busy
                ? "Saving…"
                : `Confirm ${String(included.length)} item${included.length === 1 ? "" : "s"}`}
            </button>
            <Link
              to={`/shopping?list=${listId}`}
              className={`${secondaryButton} inline-flex items-center`}
            >
              Back to the list
            </Link>
          </div>
        </form>
      )}
    </>
  );
}

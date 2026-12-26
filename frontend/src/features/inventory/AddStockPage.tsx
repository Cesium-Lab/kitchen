import { useState, type ReactElement, type SubmitEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { inputClass, primaryButton, secondaryButton, Section } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { lookupBarcode } from "../scanner/api";
import { CameraScanner } from "../scanner/CameraScanner";
import type { ScanFormat } from "../scanner/decoder";
import { useCategories, useLocations } from "../settings/api";
import {
  useCreateProduct,
  useProduct,
  useProductSearch,
  useStockIn,
  type Product,
  type ProductCreate,
  type StockInRequest,
} from "./api";
import { isValidQuantity, trim } from "./decimal";
import { BASE_UNIT_LABELS, UNIT_OPTIONS, type BaseUnit, type InputUnit } from "./format";

type NewProduct = {
  name: string;
  base_unit: BaseUnit;
  brand: string;
  category_id: string;
  package_quantity: string;
  package_label: string;
  barcode: string;
};

const EMPTY_PRODUCT: NewProduct = {
  name: "",
  base_unit: "each",
  brand: "",
  category_id: "",
  package_quantity: "",
  package_label: "",
  barcode: "",
};

function ProductPicker({
  householdId,
  selected,
  onSelect,
}: {
  householdId: string;
  selected: Product | null;
  onSelect: (product: Product | null) => void;
}): ReactElement {
  const [search, setSearch] = useState("");
  const results = useProductSearch(householdId, search.trim());
  if (selected) {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <p>
          <span className="font-semibold">{selected.name}</span>
          {selected.brand ? <span className="text-text-muted"> · {selected.brand}</span> : null}
        </p>
        <button
          type="button"
          onClick={() => {
            onSelect(null);
          }}
          className={secondaryButton}
        >
          Change product
        </button>
      </div>
    );
  }
  return (
    <div>
      <label className="block">
        <span className="text-sm font-medium">Find a product you've added before</span>
        <input
          type="search"
          value={search}
          placeholder="e.g. milk"
          onChange={(e) => {
            setSearch(e.target.value);
          }}
          className={`${inputClass} mt-1`}
        />
      </label>
      <ul aria-label="Matching products" className="mt-2 space-y-1">
        {results.data?.map((product) => (
          <li key={product.id}>
            <button
              type="button"
              onClick={() => {
                onSelect(product);
              }}
              className="min-h-11 w-full rounded-lg border border-border px-3 text-left hover:bg-surface-muted"
            >
              {product.name}
              {product.brand ? <span className="text-text-muted"> · {product.brand}</span> : null}
            </button>
          </li>
        ))}
      </ul>
      {results.data?.length === 0 && search ? (
        <p className="mt-2 text-sm text-text-muted">No saved product matches. Create it below.</p>
      ) : null}
    </div>
  );
}

function NewProductFields({
  value,
  onChange,
  householdId,
}: {
  value: NewProduct;
  onChange: (next: NewProduct) => void;
  householdId: string;
}): ReactElement {
  const categories = useCategories(householdId);
  const set = <K extends keyof NewProduct>(key: K, v: NewProduct[K]): void => {
    onChange({ ...value, [key]: v });
  };
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <label className="block sm:col-span-2">
        <span className="text-sm font-medium">Product name</span>
        <input
          required
          maxLength={120}
          value={value.name}
          onChange={(e) => {
            set("name", e.target.value);
          }}
          className={`${inputClass} mt-1`}
        />
      </label>
      <label className="block">
        <span className="text-sm font-medium">Track it by</span>
        <select
          value={value.base_unit}
          onChange={(e) => {
            set("base_unit", e.target.value as BaseUnit);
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
      <label className="block">
        <span className="text-sm font-medium">Category (optional)</span>
        <select
          value={value.category_id}
          onChange={(e) => {
            set("category_id", e.target.value);
          }}
          className={`${inputClass} mt-1`}
        >
          <option value="">None</option>
          {categories.data?.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </label>
      <label className="block">
        <span className="text-sm font-medium">Brand (optional)</span>
        <input
          maxLength={120}
          value={value.brand}
          onChange={(e) => {
            set("brand", e.target.value);
          }}
          className={`${inputClass} mt-1`}
        />
      </label>
      <label className="block">
        <span className="text-sm font-medium">Barcode (optional)</span>
        <input
          inputMode="numeric"
          maxLength={20}
          value={value.barcode}
          onChange={(e) => {
            set("barcode", e.target.value);
          }}
          className={`${inputClass} mt-1`}
        />
      </label>
      <label className="block">
        <span className="text-sm font-medium">
          Package size in {value.base_unit === "each" ? "items" : value.base_unit} (optional)
        </span>
        <input
          inputMode="decimal"
          placeholder="e.g. 500"
          value={value.package_quantity}
          onChange={(e) => {
            set("package_quantity", e.target.value);
          }}
          className={`${inputClass} mt-1`}
        />
      </label>
      <label className="block">
        <span className="text-sm font-medium">Package name (optional)</span>
        <input
          maxLength={40}
          placeholder="e.g. box, bag, carton"
          value={value.package_label}
          onChange={(e) => {
            set("package_label", e.target.value);
          }}
          className={`${inputClass} mt-1`}
        />
      </label>
    </div>
  );
}

/** Prefill for a chosen product: its unit, package size (or 1 item) and usual location. */
function prefill(product: Product): { unit: InputUnit; quantity: string; location: string | null } {
  return {
    unit: product.base_unit,
    quantity: product.package_quantity
      ? trim(product.package_quantity)
      : product.base_unit === "each"
        ? "1"
        : "",
    location: product.default_location_id,
  };
}

export function AddStockPage(): ReactElement {
  const { householdId } = useHousehold();
  const [params] = useSearchParams();
  const preselected = params.get("product");
  const preselectedProduct = useProduct(householdId, preselected);
  if (preselected && preselectedProduct.isPending) return <p role="status">Loading…</p>;
  // Keyed so the form starts fresh, with prefills computed once in its initial state.
  return (
    <AddStockForm
      key={preselectedProduct.data?.id ?? "new"}
      initialProduct={preselectedProduct.data ?? null}
    />
  );
}

/** Single-item scan (spec §6.1): known barcode -> that product; unknown -> a new product
 * with the barcode filled in (and the provider's name suggestion when lookup is on). */
function BarcodeEntry({
  householdId,
  onKnown,
  onUnknown,
}: {
  householdId: string;
  onKnown: (product: Product) => void;
  onUnknown: (barcode: string, suggestion: string | null) => void;
}): ReactElement {
  const [code, setCode] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const resolve = async (raw: string, format?: ScanFormat): Promise<void> => {
    setBusy(true);
    setError(null);
    try {
      const result = await lookupBarcode(householdId, raw, format);
      if (result.product) onKnown(result.product);
      else onUnknown(raw, result.candidate?.name ?? null);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="mb-3 space-y-2 border-b border-border pb-3">
      <CameraScanner mode="single" onDetect={(d) => void resolve(d.code, d.format)} />
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (code.trim()) void resolve(code.trim());
        }}
      >
        <label className="min-w-48 flex-1">
          <span className="text-sm font-medium">Barcode (optional)</span>
          <input
            inputMode="numeric"
            value={code}
            onChange={(e) => {
              setCode(e.target.value);
            }}
            className={`${inputClass} mt-1`}
          />
        </label>
        <button type="submit" disabled={busy || !code.trim()} className={secondaryButton}>
          Look up
        </button>
      </form>
      <ErrorText error={error} />
    </div>
  );
}

function AddStockForm({ initialProduct }: { initialProduct: Product | null }): ReactElement {
  const { householdId } = useHousehold();
  const navigate = useNavigate();
  const locations = useLocations(householdId);
  const createProduct = useCreateProduct(householdId);
  const stockIn = useStockIn(householdId);

  const initial = initialProduct ? prefill(initialProduct) : null;
  const [product, setProduct] = useState<Product | null>(initialProduct);
  const [creating, setCreating] = useState(false);
  const [draft, setDraft] = useState<NewProduct>(EMPTY_PRODUCT);
  const [unknownAmount, setUnknownAmount] = useState(false);
  const [quantity, setQuantity] = useState(initial?.quantity ?? "");
  const [unit, setUnit] = useState<InputUnit>(initial?.unit ?? "each");
  const [estimated, setEstimated] = useState(true);
  const [packages, setPackages] = useState("1");
  const [expiresOn, setExpiresOn] = useState("");
  const [chosenLocation, setChosenLocation] = useState(initial?.location ?? "");
  const [kind, setKind] = useState<"purchase" | "initial_stock">("purchase");
  const [price, setPrice] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const baseUnit: BaseUnit = creating ? draft.base_unit : (product?.base_unit ?? "each");
  // Derived, not synced by effects: fall back to a valid unit and the first location.
  const effectiveUnit = UNIT_OPTIONS[baseUnit].some((u) => u.value === unit) ? unit : baseUnit;
  const locationId = chosenLocation || (locations.data?.[0]?.id ?? "");
  const setLocationId = setChosenLocation;

  const choose = (next: Product | null): void => {
    setProduct(next);
    if (!next) return;
    const values = prefill(next);
    setUnit(values.unit);
    setQuantity(values.quantity);
    if (values.location) setChosenLocation(values.location);
  };

  const busy = createProduct.isPending || stockIn.isPending;
  const noLocations = locations.data?.length === 0;

  const onSubmit = async (event: SubmitEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setFormError(null);
    const problem =
      !creating && !product
        ? "Choose a product or create a new one."
        : creating && !draft.name.trim()
          ? "Give the new product a name."
          : !unknownAmount && !isValidQuantity(quantity)
            ? "Enter an amount greater than zero (up to 6 decimals)."
            : !locationId
              ? "Choose where it's stored."
              : price && !/^\d+(\.\d{1,2})?$/.test(price)
                ? "Enter the price like 4.99."
                : null;
    if (problem) {
      setFormError(problem);
      return;
    }

    let target = product;
    if (creating) {
      const body: ProductCreate = {
        name: draft.name.trim(),
        base_unit: draft.base_unit,
        brand: draft.brand || null,
        barcode: draft.barcode || null,
        category_id: draft.category_id || null,
        default_location_id: locationId,
        package_quantity: draft.package_quantity || null,
        package_label: draft.package_label || null,
      };
      try {
        target = await createProduct.mutateAsync(body);
      } catch {
        return; // shown by ErrorText
      }
      setProduct(target);
      setCreating(false);
    }
    if (!target) return;
    const request: StockInRequest = {
      product_id: target.id,
      location_id: locationId,
      kind,
      package_count: Number(packages) || 1,
      expires_on: expiresOn || null,
      ...(unknownAmount
        ? { quantity_mode: "unknown" }
        : {
            quantity_mode: "measured",
            quantity: quantity.trim(),
            unit: effectiveUnit,
            quantity_estimated: estimated,
          }),
      ...(kind === "purchase" && price ? { purchase_total: price } : {}),
    };
    try {
      await stockIn.mutateAsync(request);
    } catch {
      return;
    }
    void navigate(`/inventory/products/${target.id}`);
  };

  return (
    <>
      <PageHeader title="Add groceries" />
      {noLocations ? (
        <p role="alert" className="mb-4 rounded-lg border border-warning/50 p-3">
          Add a storage location first in{" "}
          <Link to="/settings" className="font-medium underline">
            Settings
          </Link>
          .
        </p>
      ) : null}
      <form onSubmit={(e) => void onSubmit(e)} noValidate className="space-y-4">
        <Section title="What is it?">
          {!product && !creating ? (
            <BarcodeEntry
              householdId={householdId}
              onKnown={choose}
              onUnknown={(barcode, suggestion) => {
                setDraft({ ...EMPTY_PRODUCT, barcode, name: suggestion ?? "" });
                setCreating(true);
              }}
            />
          ) : null}
          {creating ? (
            <>
              <NewProductFields value={draft} onChange={setDraft} householdId={householdId} />
              <button
                type="button"
                onClick={() => {
                  setCreating(false);
                }}
                className={`${secondaryButton} mt-3`}
              >
                Pick an existing product instead
              </button>
            </>
          ) : (
            <>
              <ProductPicker householdId={householdId} selected={product} onSelect={choose} />
              {!product ? (
                <button
                  type="button"
                  onClick={() => {
                    setCreating(true);
                    setDraft(EMPTY_PRODUCT);
                  }}
                  className={`${secondaryButton} mt-3`}
                >
                  New product
                </button>
              ) : null}
            </>
          )}
          <ErrorText error={createProduct.error} />
        </Section>

        <Section title="How much?">
          <label className="flex min-h-11 items-center gap-2">
            <input
              type="checkbox"
              checked={unknownAmount}
              onChange={(e) => {
                setUnknownAmount(e.target.checked);
              }}
            />
            I don't know how much (track it without an amount)
          </label>
          {!unknownAmount ? (
            <div className="mt-2 grid gap-3 sm:grid-cols-3">
              <label className="block">
                <span className="text-sm font-medium">Amount per package</span>
                <input
                  inputMode="decimal"
                  value={quantity}
                  onChange={(e) => {
                    setQuantity(e.target.value);
                  }}
                  className={`${inputClass} mt-1`}
                />
              </label>
              <label className="block">
                <span className="text-sm font-medium">Unit</span>
                <select
                  value={effectiveUnit}
                  onChange={(e) => {
                    setUnit(e.target.value as InputUnit);
                  }}
                  className={`${inputClass} mt-1`}
                >
                  {UNIT_OPTIONS[baseUnit].map((u) => (
                    <option key={u.value} value={u.value}>
                      {u.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex min-h-11 items-center gap-2 self-end">
                <input
                  type="checkbox"
                  checked={estimated}
                  onChange={(e) => {
                    setEstimated(e.target.checked);
                  }}
                />
                Rough estimate
              </label>
            </div>
          ) : null}
          <label className="mt-3 block max-w-40">
            <span className="text-sm font-medium">Number of packages</span>
            <input
              type="number"
              min={1}
              max={50}
              value={packages}
              onChange={(e) => {
                setPackages(e.target.value);
              }}
              className={`${inputClass} mt-1`}
            />
          </label>
        </Section>

        <Section title="Where and when?">
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block">
              <span className="text-sm font-medium">Stored in</span>
              <select
                value={locationId}
                onChange={(e) => {
                  setLocationId(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              >
                {locations.data?.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="text-sm font-medium">Best-before / use-by date (optional)</span>
              <input
                type="date"
                value={expiresOn}
                onChange={(e) => {
                  setExpiresOn(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
          </div>
          <fieldset className="mt-3">
            <legend className="text-sm font-medium">Is this a new purchase?</legend>
            <div className="mt-1 flex flex-wrap gap-4">
              <label className="flex min-h-11 items-center gap-2">
                <input
                  type="radio"
                  name="kind"
                  checked={kind === "purchase"}
                  onChange={() => {
                    setKind("purchase");
                  }}
                />
                Just bought it
              </label>
              <label className="flex min-h-11 items-center gap-2">
                <input
                  type="radio"
                  name="kind"
                  checked={kind === "initial_stock"}
                  onChange={() => {
                    setKind("initial_stock");
                  }}
                />
                Already had it
              </label>
            </div>
          </fieldset>
          {kind === "purchase" ? (
            <label className="mt-2 block max-w-48">
              <span className="text-sm font-medium">Total price (optional)</span>
              <input
                inputMode="decimal"
                placeholder="e.g. 4.99"
                value={price}
                onChange={(e) => {
                  setPrice(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
          ) : null}
        </Section>

        {formError ? (
          <p role="alert" className="text-danger">
            {formError}
          </p>
        ) : null}
        <ErrorText error={stockIn.error} />
        {stockIn.uncertain ? (
          <p className="text-sm text-text-muted">
            We couldn't confirm that was saved. Pressing Save again is safe: it won't add it twice.
          </p>
        ) : null}
        <button type="submit" disabled={busy || noLocations} className={primaryButton}>
          {busy ? "Saving…" : "Save"}
        </button>
      </form>
    </>
  );
}

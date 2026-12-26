import { useState, type ReactElement, type SubmitEvent } from "react";
import { Link, useParams } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { inputClass, primaryButton, secondaryButton, Section } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { AddToListButton, ProductThreshold } from "../shopping/ProductShopping";
import { useCategories, useLocations } from "../settings/api";
import {
  useProduct,
  useProductBatches,
  useProductEvents,
  useUpdateProduct,
  type Batch,
  type Product,
} from "./api";
import { displayBarcode } from "./barcode";
import { fromMicro, toMicro, trim } from "./decimal";
import { formatPackages, formatQuantity } from "./format";
import { History } from "./History";
import { PackageCard } from "./PackageCard";

function summary(product: Product, batches: Batch[]): string {
  const measured = batches.filter((b) => b.quantity_mode === "measured");
  const unknown = batches.length - measured.length;
  if (batches.length === 0) return "Not in stock";
  const parts: string[] = [];
  if (measured.length) {
    const total = fromMicro(
      measured.reduce((sum, b) => sum + toMicro(b.quantity_remaining ?? "0"), 0n),
    );
    const estimated = measured.some((b) => b.quantity_estimated);
    if (product.package_quantity) {
      const ratio = Number(total) / Number(product.package_quantity);
      parts.push(formatPackages(String(Math.round(ratio * 4) / 4), product.package_label));
    }
    parts.push(formatQuantity(total, product.base_unit, estimated));
  }
  if (unknown) parts.push(`${String(unknown)} without an amount`);
  parts.push(`${String(batches.length)} package${batches.length === 1 ? "" : "s"}`);
  return parts.join(" · ");
}

function EditProduct({ product, onDone }: { product: Product; onDone: () => void }): ReactElement {
  const { householdId } = useHousehold();
  const categories = useCategories(householdId);
  const locations = useLocations(householdId);
  const update = useUpdateProduct(householdId, product.id);
  const [name, setName] = useState(product.name);
  const [brand, setBrand] = useState(product.brand ?? "");
  const [category, setCategory] = useState(product.category_id ?? "");
  const [location, setLocation] = useState(product.default_location_id ?? "");
  const [size, setSize] = useState(product.package_quantity ? trim(product.package_quantity) : "");
  const [label, setLabel] = useState(product.package_label ?? "");
  const [notes, setNotes] = useState(product.notes ?? "");
  const [barcode, setBarcode] = useState(product.barcode ? displayBarcode(product.barcode) : "");

  const onSubmit = (e: SubmitEvent<HTMLFormElement>): void => {
    e.preventDefault();
    update.mutate(
      {
        name: name.trim(),
        brand: brand.trim() || null,
        category_id: category || null,
        default_location_id: location || null,
        package_quantity: size.trim() || null,
        package_label: label.trim() || null,
        notes: notes.trim() || null,
        // Optional; the server validates the check digit and keeps barcodes unique.
        barcode: barcode.trim() || null,
      },
      { onSuccess: onDone },
    );
  };
  const unit = product.base_unit === "each" ? "items" : product.base_unit;
  return (
    <form onSubmit={onSubmit} className="grid gap-3 sm:grid-cols-2">
      <label className="block sm:col-span-2">
        <span className="text-sm font-medium">Name</span>
        <input
          required
          maxLength={120}
          value={name}
          onChange={(e) => {
            setName(e.target.value);
          }}
          className={`${inputClass} mt-1`}
        />
      </label>
      <label className="block">
        <span className="text-sm font-medium">Brand</span>
        <input
          maxLength={120}
          value={brand}
          onChange={(e) => {
            setBrand(e.target.value);
          }}
          className={`${inputClass} mt-1`}
        />
      </label>
      <label className="block">
        <span className="text-sm font-medium">Category</span>
        <select
          value={category}
          onChange={(e) => {
            setCategory(e.target.value);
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
        <span className="text-sm font-medium">Usually stored in</span>
        <select
          value={location}
          onChange={(e) => {
            setLocation(e.target.value);
          }}
          className={`${inputClass} mt-1`}
        >
          <option value="">No default</option>
          {locations.data?.map((l) => (
            <option key={l.id} value={l.id}>
              {l.name}
            </option>
          ))}
        </select>
      </label>
      <label className="block">
        <span className="text-sm font-medium">Package size ({unit})</span>
        <input
          inputMode="decimal"
          value={size}
          onChange={(e) => {
            setSize(e.target.value);
          }}
          className={`${inputClass} mt-1`}
        />
      </label>
      <label className="block">
        <span className="text-sm font-medium">Package name</span>
        <input
          maxLength={40}
          placeholder="box, bag…"
          value={label}
          onChange={(e) => {
            setLabel(e.target.value);
          }}
          className={`${inputClass} mt-1`}
        />
      </label>
      <label className="block sm:col-span-2">
        <span className="text-sm font-medium">Barcode (optional)</span>
        <input
          inputMode="numeric"
          maxLength={20}
          placeholder="Scan or type the number under the bars"
          value={barcode}
          onChange={(e) => {
            setBarcode(e.target.value);
          }}
          className={`${inputClass} mt-1`}
        />
      </label>
      <label className="block sm:col-span-2">
        <span className="text-sm font-medium">Notes</span>
        <input
          maxLength={2000}
          value={notes}
          onChange={(e) => {
            setNotes(e.target.value);
          }}
          className={`${inputClass} mt-1`}
        />
      </label>
      <div className="flex gap-2 sm:col-span-2">
        <button type="submit" disabled={update.isPending} className={primaryButton}>
          Save product
        </button>
        <button type="button" onClick={onDone} className={secondaryButton}>
          Cancel
        </button>
      </div>
      <div className="sm:col-span-2">
        <ErrorText error={update.error} />
      </div>
    </form>
  );
}

export function ProductPage(): ReactElement {
  const { productId = "" } = useParams();
  const { householdId } = useHousehold();
  const product = useProduct(householdId, productId);
  const batches = useProductBatches(householdId, productId);
  const events = useProductEvents(householdId, productId);
  const locations = useLocations(householdId);
  const [editing, setEditing] = useState(false);

  if (product.isPending) return <p role="status">Loading…</p>;
  if (product.isError) return <ErrorText error={product.error} />;
  const p = product.data;
  const active = batches.data ?? [];

  return (
    <>
      <PageHeader title={p.name}>
        <div className="flex flex-wrap justify-end gap-2">
          <Link
            to={`/inventory/new?product=${p.id}`}
            className={`${primaryButton} inline-flex items-center`}
          >
            Add package
          </Link>
          {p.archived_at ? null : (
            <AddToListButton householdId={householdId} productId={p.id} productName={p.name} />
          )}
        </div>
      </PageHeader>
      <div className="space-y-4">
        <Section title="In stock">
          <p className="text-lg">{summary(p, active)}</p>
          {p.brand ? <p className="text-sm text-text-muted">{p.brand}</p> : null}
          {p.archived_at ? (
            <p className="mt-1 text-sm text-warning">This product is archived.</p>
          ) : null}
          <ErrorText error={batches.error} />
          {active.length ? (
            <ul aria-label="Packages" className="mt-3 space-y-2">
              {active.map((batch, index) => (
                <PackageCard
                  key={`${batch.id}:${String(batch.version)}`}
                  householdId={householdId}
                  batch={batch}
                  locations={locations.data ?? []}
                  suggested={index === 0 && active.length > 1}
                />
              ))}
            </ul>
          ) : null}
        </Section>

        <Section title="Low-stock alert">
          <ProductThreshold householdId={householdId} product={p} />
        </Section>

        <Section title="Product details">
          {editing ? (
            <EditProduct
              product={p}
              onDone={() => {
                setEditing(false);
              }}
            />
          ) : (
            <>
              <dl className="grid gap-1 text-sm sm:grid-cols-[10rem_1fr]">
                <dt className="text-text-muted">Tracked by</dt>
                <dd>{p.base_unit === "each" ? "count" : p.base_unit}</dd>
                <dt className="text-text-muted">Package size</dt>
                <dd>
                  {p.package_quantity
                    ? `${formatQuantity(p.package_quantity, p.base_unit, false)}${p.package_label ? ` per ${p.package_label}` : ""}`
                    : "Not set"}
                </dd>
                <dt className="text-text-muted">Barcode</dt>
                <dd>{p.barcode ? displayBarcode(p.barcode) : "Not set"}</dd>
                {p.notes ? (
                  <>
                    <dt className="text-text-muted">Notes</dt>
                    <dd>{p.notes}</dd>
                  </>
                ) : null}
              </dl>
              <button
                type="button"
                onClick={() => {
                  setEditing(true);
                }}
                className={`${secondaryButton} mt-3`}
              >
                Edit product
              </button>
            </>
          )}
        </Section>

        <Section title="Activity">
          <ErrorText error={events.error} />
          {events.data ? <History events={events.data} /> : null}
        </Section>
      </div>
    </>
  );
}

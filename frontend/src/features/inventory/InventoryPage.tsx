import { useId, useState, type ReactElement } from "react";
import { Link, useSearchParams } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { inputClass, primaryButton } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useLocations } from "../settings/api";
import { useInventory, type InventoryFilters, type InventoryRow } from "./api";
import {
  EXPIRY_FILTERS,
  EXPIRY_TONE,
  expiryLabel,
  formatPackages,
  formatQuantity,
  type ExpiryBucket,
} from "./format";

function rowSummary(row: InventoryRow): string {
  const unit = row.unit;
  const parts: string[] = [];
  if (row.measured_total !== null) {
    parts.push(
      row.approx_packages !== null
        ? formatPackages(row.approx_packages, row.product.package_label)
        : formatQuantity(row.measured_total, unit, row.any_estimated),
    );
  }
  if (row.unknown_package_count > 0) {
    parts.push(
      row.measured_total === null
        ? "amount unknown"
        : `+ ${String(row.unknown_package_count)} unmeasured`,
    );
  }
  parts.push(`${String(row.package_count)} package${row.package_count === 1 ? "" : "s"}`);
  return parts.join(" · ");
}

function Row({
  row,
  locationName,
}: {
  row: InventoryRow;
  locationName: (id: string) => string;
}): ReactElement {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const first = row.packages[0];
  const multiple = row.packages.length > 1;
  // One package: its own quantity line (amount · where). Several: the combined summary.
  const summary =
    !multiple && first
      ? `${formatQuantity(first.quantity_remaining, first.unit, first.quantity_estimated)} · ${locationName(first.location_id)}`
      : rowSummary(row);

  const toggle = (): void => {
    setOpen((v) => !v);
  };
  const productPath = `/inventory/products/${row.product.id}`;

  return (
    <li className="rounded-xl border border-border bg-surface">
      {/* Tapping the card (outside its links) expands the packages for mouse and touch;
          keyboard and screen-reader users get the same toggle from the arrow button. */}
      <div
        className={`flex items-start gap-2 p-3 ${multiple ? "cursor-pointer rounded-xl hover:bg-surface-muted" : ""}`}
        onClick={multiple ? toggle : undefined}
      >
        {multiple ? (
          <button
            type="button"
            aria-expanded={open}
            aria-controls={panelId}
            aria-label={`${open ? "Hide" : "Show"} packages for ${row.product.name}`}
            onClick={(e) => {
              e.stopPropagation();
              toggle();
            }}
            className="-ml-1 flex size-8 shrink-0 items-center justify-center rounded text-text-muted hover:bg-surface"
          >
            <span aria-hidden="true">{open ? "▾" : "▸"}</span>
          </button>
        ) : null}
        <div className="min-w-0 flex-1">
          <Link
            to={productPath}
            onClick={(e) => {
              e.stopPropagation();
            }}
            className="font-semibold underline-offset-2 hover:underline"
          >
            {row.product.name}
          </Link>
          {row.product.brand ? (
            <span className="ml-2 text-sm text-text-muted">{row.product.brand}</span>
          ) : null}
          <p className="text-sm">{summary}</p>
          {first ? (
            <p className={`text-sm ${EXPIRY_TONE[row.expiry_bucket]}`}>
              {expiryLabel(row.expiry_bucket, first.days_until_expiry, first.expires_on)}
            </p>
          ) : null}
        </div>
        <Link
          to={productPath}
          aria-label={`Open ${row.product.name}`}
          onClick={(e) => {
            e.stopPropagation();
          }}
          className="inline-flex min-h-11 shrink-0 items-center rounded-lg border border-border bg-surface px-3 text-sm font-medium hover:bg-surface-muted"
        >
          Open
        </Link>
      </div>
      {multiple ? (
        <ul
          id={panelId}
          hidden={!open}
          aria-label={`${row.product.name} packages`}
          className="border-t border-border"
        >
          {row.packages.map((pkg, index) => (
            <li key={pkg.id} className="flex flex-wrap items-center gap-x-3 px-3 py-2 text-sm">
              <span className="font-medium">
                {formatQuantity(pkg.quantity_remaining, pkg.unit, pkg.quantity_estimated)}
              </span>
              <span className="text-text-muted">{locationName(pkg.location_id)}</span>
              <span className={EXPIRY_TONE[pkg.expiry_bucket]}>
                {expiryLabel(pkg.expiry_bucket, pkg.days_until_expiry, pkg.expires_on)}
              </span>
              {index === 0 ? (
                <span className="rounded bg-surface-muted px-1.5 text-xs font-medium">
                  Use first
                </span>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </li>
  );
}

function readFilters(params: URLSearchParams): InventoryFilters {
  const expiry = params.getAll("expiry") as ExpiryBucket[];
  const sort = params.get("sort");
  return {
    ...(params.get("q") ? { search: params.get("q") ?? "" } : {}),
    ...(params.get("location") ? { location_id: params.get("location") ?? "" } : {}),
    ...(expiry.length ? { expiry } : {}),
    sort: sort === "name" ? "name" : "expiry",
  };
}

export function InventoryPage(): ReactElement {
  const { householdId } = useHousehold();
  const [params, setParams] = useSearchParams();
  const filters = readFilters(params);
  const inventory = useInventory(householdId, filters);
  const locations = useLocations(householdId);
  const locationName = (id: string): string =>
    locations.data?.find((l) => l.id === id)?.name ?? "Unknown location";

  const update = (key: string, value: string | null): void => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };
  const expiry = params.get("expiry") ?? "";
  const filtered = Boolean(filters.search ?? filters.location_id ?? filters.expiry);

  return (
    <>
      <PageHeader title="Inventory">
        <Link to="/inventory/new" className={`${primaryButton} inline-flex items-center`}>
          Add groceries
        </Link>
      </PageHeader>
      <form
        role="search"
        aria-label="Filter inventory"
        onSubmit={(e) => {
          e.preventDefault();
        }}
        className="mb-4 grid gap-2 sm:grid-cols-4"
      >
        <label className="sm:col-span-2">
          <span className="sr-only">Search inventory</span>
          <input
            type="search"
            placeholder="Search food"
            value={params.get("q") ?? ""}
            onChange={(e) => {
              update("q", e.target.value);
            }}
            className={inputClass}
          />
        </label>
        <label>
          <span className="sr-only">Location</span>
          <select
            value={params.get("location") ?? ""}
            onChange={(e) => {
              update("location", e.target.value);
            }}
            className={inputClass}
          >
            <option value="">All locations</option>
            {locations.data?.map((l) => (
              <option key={l.id} value={l.id}>
                {l.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span className="sr-only">Expiry</span>
          <select
            value={expiry}
            onChange={(e) => {
              update("expiry", e.target.value);
            }}
            className={inputClass}
          >
            <option value="">Any date</option>
            {EXPIRY_FILTERS.map((f) => (
              <option key={f.value} value={f.value}>
                {f.label}
              </option>
            ))}
          </select>
        </label>
        <fieldset className="flex items-center gap-3 text-sm sm:col-span-4">
          <legend className="sr-only">Sort</legend>
          <span className="text-text-muted">Sort:</span>
          {(["expiry", "name"] as const).map((s) => (
            <label key={s} className="flex min-h-11 items-center gap-1.5">
              <input
                type="radio"
                name="sort"
                checked={(filters.sort ?? "expiry") === s}
                onChange={() => {
                  update("sort", s === "expiry" ? null : s);
                }}
              />
              {s === "expiry" ? "Use soonest" : "Name"}
            </label>
          ))}
        </fieldset>
      </form>

      {inventory.isPending ? <p role="status">Loading inventory…</p> : null}
      <ErrorText error={inventory.error} />
      {inventory.data?.rows.length === 0 ? (
        <section className="rounded-xl border border-dashed border-border bg-surface p-6 text-text-muted">
          {filtered ? (
            <p>Nothing matches these filters.</p>
          ) : (
            <p>
              Nothing in stock yet.{" "}
              <Link to="/inventory/new" className="font-medium text-accent underline">
                Add your groceries
              </Link>{" "}
              to start tracking.
            </p>
          )}
        </section>
      ) : null}
      <ul aria-label="Products in stock" className="space-y-2">
        {inventory.data?.rows.map((row) => (
          <Row key={row.product.id} row={row} locationName={locationName} />
        ))}
      </ul>
    </>
  );
}

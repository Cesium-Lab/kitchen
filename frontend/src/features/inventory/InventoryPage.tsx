import { useId, useState, type ReactElement } from "react";
import { Link, useSearchParams } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { inputClass, primaryButton } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useCategories, useLocations } from "../settings/api";
import { useInventory, type InventoryFilters, type InventoryRow, type InventorySort } from "./api";
import { FilterPanel, type FilterSection } from "./FilterPanel";
import {
  EXPIRY_FILTERS,
  EXPIRY_TONE,
  expiryLabel,
  formatPackages,
  formatQuantity,
  type ExpiryBucket,
} from "./format";
import { SortMenu } from "./SortMenu";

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

const SORT_OPTIONS: { value: InventorySort; label: string }[] = [
  { value: "expiry", label: "Use soonest" },
  { value: "name", label: "Name (A–Z)" },
  { value: "name_desc", label: "Name (Z–A)" },
  { value: "recent", label: "Recently added" },
  { value: "packages", label: "Most packages" },
];

function readFilters(params: URLSearchParams): InventoryFilters {
  const sort = params.get("sort") as InventorySort | null;
  const location = params.getAll("location");
  const category = params.getAll("category");
  const expiry = params.getAll("expiry") as ExpiryBucket[];
  return {
    ...(params.get("q") ? { search: params.get("q") ?? "" } : {}),
    ...(location.length ? { location_id: location } : {}),
    ...(category.length ? { category_id: category } : {}),
    ...(expiry.length ? { expiry } : {}),
    sort: SORT_OPTIONS.some((o) => o.value === sort) && sort ? sort : "expiry",
  };
}

export function InventoryPage(): ReactElement {
  const { householdId } = useHousehold();
  const [params, setParams] = useSearchParams();
  const filters = readFilters(params);
  const inventory = useInventory(householdId, filters);
  const locations = useLocations(householdId);
  const categories = useCategories(householdId);
  const [showFilters, setShowFilters] = useState(false);
  const locationName = (id: string): string =>
    locations.data?.find((l) => l.id === id)?.name ?? "Unknown location";

  const setParam = (key: string, value: string | null): void => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };
  const toggleParam = (key: string, value: string): void => {
    const next = new URLSearchParams(params);
    const values = next.getAll(key);
    next.delete(key);
    for (const v of values.includes(value)
      ? values.filter((x) => x !== value)
      : [...values, value]) {
      next.append(key, v);
    }
    setParams(next, { replace: true });
  };
  const clearFilters = (): void => {
    const next = new URLSearchParams(params);
    for (const key of ["location", "category", "expiry"]) next.delete(key);
    setParams(next, { replace: true });
  };

  const sections: FilterSection[] = [
    {
      id: "location",
      title: "Location",
      options: (locations.data ?? []).map((l) => ({ value: l.id, label: l.name })),
      selected: params.getAll("location"),
      onToggle: (v) => {
        toggleParam("location", v);
      },
    },
    {
      id: "expiry",
      title: "Use by",
      options: EXPIRY_FILTERS,
      selected: params.getAll("expiry"),
      onToggle: (v) => {
        toggleParam("expiry", v);
      },
    },
    {
      id: "category",
      title: "Category",
      options: (categories.data ?? []).map((c) => ({ value: c.id, label: c.name })),
      selected: params.getAll("category"),
      onToggle: (v) => {
        toggleParam("category", v);
      },
    },
  ];
  const activeFilters = sections.reduce((n, s) => n + s.selected.length, 0);
  const filtered = Boolean(filters.search) || activeFilters > 0;
  const ready = !locations.isPending && !categories.isPending;

  return (
    <>
      <PageHeader title="Inventory">
        <Link to="/inventory/new" className={`${primaryButton} inline-flex items-center`}>
          Add groceries
        </Link>
      </PageHeader>
      <div className="grid gap-4 md:grid-cols-[1fr_15rem] md:items-start">
        <aside className={`md:order-last ${showFilters ? "" : "hidden md:block"}`}>
          {/* Keyed so sections re-open for active filters once the options load. */}
          {ready ? (
            <FilterPanel key="loaded" sections={sections} onClearAll={clearFilters} />
          ) : null}
        </aside>
        <div className="min-w-0">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <label className="min-w-40 flex-1">
              <span className="sr-only">Search inventory</span>
              <input
                type="search"
                placeholder="Search food"
                value={params.get("q") ?? ""}
                onChange={(e) => {
                  setParam("q", e.target.value);
                }}
                className={inputClass}
              />
            </label>
            <button
              type="button"
              aria-expanded={showFilters}
              onClick={() => {
                setShowFilters((v) => !v);
              }}
              className="flex min-h-11 items-center rounded-lg border border-border bg-surface px-3 text-sm font-medium md:hidden"
            >
              Filters{activeFilters ? ` (${String(activeFilters)})` : ""}
            </button>
            <SortMenu
              options={SORT_OPTIONS}
              value={filters.sort ?? "expiry"}
              onChange={(v) => {
                setParam("sort", v === "expiry" ? null : v);
              }}
            />
          </div>

          {inventory.isPending ? <p role="status">Loading inventory…</p> : null}
          <ErrorText error={inventory.error} />
          {inventory.data?.rows.length === 0 ? (
            <section className="rounded-xl border border-dashed border-border bg-surface p-6 text-text-muted">
              {filtered ? (
                <p>
                  Nothing matches these filters.{" "}
                  <button
                    type="button"
                    onClick={clearFilters}
                    className="font-medium text-accent underline"
                  >
                    Clear filters
                  </button>
                </p>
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
        </div>
      </div>
    </>
  );
}

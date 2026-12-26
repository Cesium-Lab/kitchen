import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type MouseEvent,
  type PointerEvent,
  type ReactElement,
} from "react";
import { Link, useSearchParams } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { inputClass, primaryButton, secondaryButton } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useCategories, useLocations } from "../settings/api";
import { useInventory, type InventoryFilters, type InventoryRow, type InventorySort } from "./api";
import { FilterPanel, type FilterSection } from "./FilterPanel";
import {
  EXPIRY_DOT,
  EXPIRY_FILTERS,
  EXPIRY_TONE,
  expiryLabel,
  relativeExpiry,
  formatPackages,
  formatQuantity,
  type ExpiryBucket,
} from "./format";
import { SelectionBar } from "./SelectionBar";
import { SortMenu } from "./SortMenu";
import { useSelection, type Selection } from "./useSelection";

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

type RowProps = {
  row: InventoryRow;
  rows: InventoryRow[];
  locationName: (id: string) => string;
  selection: Selection;
  selecting: boolean;
};

const LONG_PRESS_MS = 450;

function DateText({
  bucket,
  days,
  expiresOn,
}: {
  bucket: ExpiryBucket;
  days: number | null;
  expiresOn: string | null;
}): ReactElement {
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap ${EXPIRY_TONE[bucket]}`}
      title={expiryLabel(bucket, days, expiresOn)}
    >
      <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${EXPIRY_DOT[bucket]}`} />
      {relativeExpiry(days, expiresOn)}
    </span>
  );
}

function Pick({
  label,
  checked,
  mixed,
  visible,
  onToggle,
}: {
  label: string;
  checked: boolean;
  mixed?: boolean;
  visible: boolean;
  onToggle: () => void;
}): ReactElement {
  return (
    <input
      type="checkbox"
      aria-label={label}
      checked={checked}
      ref={(el) => {
        if (el) el.indeterminate = Boolean(mixed);
      }}
      onClick={(e) => {
        e.stopPropagation();
      }}
      onChange={onToggle}
      className={`pick size-5 shrink-0 cursor-pointer rounded-full accent-[var(--cs-accent)] ${
        visible ? "" : "invisible group-hover:visible focus-visible:visible"
      }`}
    />
  );
}

function Row({ row, rows, locationName, selection, selecting }: RowProps): ReactElement {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const first = row.packages[0];
  const multiple = row.packages.length > 1;
  const state = selection.state(row);
  const press = useRef<{ timer: number | null; held: boolean }>({ timer: null, held: false });
  // One package: its own amount. Several: the combined summary.
  const amount =
    !multiple && first
      ? formatQuantity(first.quantity_remaining, first.unit, first.quantity_estimated)
      : rowSummary(row);
  const where = !multiple && first ? locationName(first.location_id) : null;
  const productPath = `/inventory/products/${row.product.id}`;

  // Inbox-style selection (owner design): Ctrl/Cmd-click toggles, Shift-click selects a
  // range, press-and-hold selects on touch; while selecting, a click toggles. Otherwise a
  // click expands the packages.
  const onClick = (e: MouseEvent<HTMLDivElement>): void => {
    if ((e.target as HTMLElement).closest("a, button, input, select")) return;
    if (press.current.held) {
      press.current.held = false;
      return;
    }
    if (e.shiftKey) {
      selection.range(rows, row);
    } else if (e.metaKey || e.ctrlKey) {
      selection.toggleProduct(row);
    } else if (selecting) {
      selection.toggleProduct(row);
    } else if (multiple) {
      setOpen((v) => !v);
    }
  };
  const cancelPress = (): void => {
    if (press.current.timer !== null) window.clearTimeout(press.current.timer);
    press.current.timer = null;
  };
  const onPointerDown = (e: PointerEvent<HTMLDivElement>): void => {
    if (e.pointerType !== "touch" || (e.target as HTMLElement).closest("a, button, input")) return;
    press.current.held = false;
    press.current.timer = window.setTimeout(() => {
      press.current.held = true;
      selection.toggleProduct(row);
      if ("vibrate" in navigator) navigator.vibrate(15); // not in Safari
    }, LONG_PRESS_MS);
  };

  const tint =
    state === "all"
      ? "bg-accent/10 ring-2 ring-accent"
      : state === "some"
        ? "bg-accent/5 ring-1 ring-accent"
        : "";

  return (
    <li className={`group rounded-xl border border-border bg-surface ${tint}`}>
      <div
        className={`flex cursor-default select-none flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 ${
          !selecting && multiple ? "cursor-pointer" : ""
        } [-webkit-touch-callout:none]`}
        onClick={onClick}
        onMouseDown={(e) => {
          if (e.shiftKey) e.preventDefault(); // no text highlight on shift-click
        }}
        onPointerDown={onPointerDown}
        onPointerUp={cancelPress}
        onPointerMove={cancelPress}
        onPointerCancel={cancelPress}
        onContextMenu={(e) => {
          if (press.current.held) e.preventDefault();
        }}
      >
        {multiple ? (
          <button
            type="button"
            aria-expanded={open}
            aria-controls={panelId}
            aria-label={`${open ? "Hide" : "Show"} packages for ${row.product.name}`}
            onClick={() => {
              setOpen((v) => !v);
            }}
            className="-ml-1 flex size-8 shrink-0 items-center justify-center rounded text-text-muted hover:bg-surface-muted"
          >
            <span aria-hidden="true">{open ? "▾" : "▸"}</span>
          </button>
        ) : (
          <span aria-hidden="true" className="-ml-1 size-8 shrink-0" />
        )}
        <span className="min-w-0 flex-1 basis-40">
          <Link to={productPath} className="font-semibold underline-offset-2 hover:underline">
            {row.product.name}
          </Link>
          {row.product.brand ? (
            <span className="ml-2 text-sm text-text-muted">{row.product.brand}</span>
          ) : null}
        </span>
        <span className="text-sm">{amount}</span>
        {where ? <span className="text-sm text-text-muted">{where}</span> : null}
        {first ? (
          <span className="text-sm">
            <DateText
              bucket={row.expiry_bucket}
              days={first.days_until_expiry}
              expiresOn={first.expires_on}
            />
          </span>
        ) : null}
        <Link
          to={productPath}
          aria-label={`Open ${row.product.name}`}
          className="inline-flex min-h-9 shrink-0 items-center rounded-lg border border-border px-3 text-sm font-medium hover:bg-surface-muted"
        >
          Open
        </Link>
        <Pick
          label={`Select ${row.product.name}`}
          checked={state === "all"}
          mixed={state === "some"}
          visible={selecting}
          onToggle={() => {
            selection.toggleProduct(row);
          }}
        />
      </div>
      {multiple ? (
        <ul
          id={panelId}
          hidden={!open}
          aria-label={`${row.product.name} packages`}
          className="border-t border-border"
        >
          {row.packages.map((pkg, index) => {
            const ticked = selection.isPackagePicked(row.product.id, pkg.id);
            return (
              <li
                key={pkg.id}
                onClick={() => {
                  if (selecting) selection.togglePackage(row, pkg.id);
                }}
                className={`flex select-none flex-wrap items-center gap-x-3 py-1.5 pl-12 pr-3 text-sm ${
                  ticked ? "bg-accent/10" : ""
                } ${selecting ? "cursor-pointer" : ""}`}
              >
                <span className="font-medium">
                  {formatQuantity(pkg.quantity_remaining, pkg.unit, pkg.quantity_estimated)}
                </span>
                <span className="text-text-muted">{locationName(pkg.location_id)}</span>
                <DateText
                  bucket={pkg.expiry_bucket}
                  days={pkg.days_until_expiry}
                  expiresOn={pkg.expires_on}
                />
                {index === 0 ? (
                  <span className="rounded bg-surface-muted px-1.5 text-xs font-medium">
                    Use first
                  </span>
                ) : null}
                <span className="ml-auto">
                  <Pick
                    label={`Select package ${String(index + 1)} of ${row.product.name}`}
                    checked={ticked}
                    visible={selecting}
                    onToggle={() => {
                      selection.togglePackage(row, pkg.id);
                    }}
                  />
                </span>
              </li>
            );
          })}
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
  const selection = useSelection();
  const [selectMode, setSelectMode] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const selecting = selectMode || selection.any;
  const rows = useMemo(() => inventory.data?.rows ?? [], [inventory.data]);
  const { clear: clearSelection, selectAll } = selection;

  // Esc clears; Ctrl/Cmd+A selects every visible product (not while typing).
  useEffect(() => {
    const onKey = (e: KeyboardEvent): void => {
      const typing = (e.target as HTMLElement | null)?.closest(
        "input, textarea, select, [contenteditable]",
      );
      if (e.key === "Escape" && (selection.any || selectMode) && !typing) {
        clearSelection();
        setSelectMode(false);
      } else if (
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === "a" &&
        !typing &&
        rows.length
      ) {
        e.preventDefault();
        selectAll(rows);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
    };
  }, [rows, selection.any, selectMode, clearSelection, selectAll]);

  const pickedPackages = rows.flatMap((r) =>
    r.packages.filter((p) => selection.isPackagePicked(r.product.id, p.id)),
  );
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
        <div className="flex flex-wrap justify-end gap-2">
          <Link to="/inventory/scan" className={`${secondaryButton} inline-flex items-center`}>
            Scan groceries
          </Link>
          <Link to="/inventory/new" className={`${primaryButton} inline-flex items-center`}>
            Add groceries
          </Link>
          <button
            type="button"
            aria-pressed={selecting}
            onClick={() => {
              if (selecting) {
                clearSelection();
                setSelectMode(false);
              } else {
                setSelectMode(true);
              }
            }}
            className={`${secondaryButton} ${selecting ? "border-accent bg-accent/10" : ""}`}
          >
            {selecting ? "Done" : "Select"}
          </button>
        </div>
      </PageHeader>
      {notice ? (
        <p role="status" className="mb-3 rounded-lg border border-accent/50 p-3">
          {notice}{" "}
          <button
            type="button"
            onClick={() => {
              setNotice(null);
            }}
            className="ml-2 text-sm underline"
          >
            Dismiss
          </button>
        </p>
      ) : null}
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
            {selecting && rows.length ? (
              <button
                type="button"
                onClick={() => {
                  if (selection.productCount === rows.length) clearSelection();
                  else selectAll(rows);
                }}
                className="flex min-h-11 items-center rounded-lg border border-border bg-surface px-3 text-sm font-medium"
              >
                {selection.productCount === rows.length ? "Select none" : "Select all"}
              </button>
            ) : null}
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
          <ul aria-label="Products in stock" className="space-y-1.5">
            {rows.map((row) => (
              <Row
                key={row.product.id}
                row={row}
                rows={rows}
                locationName={locationName}
                selection={selection}
                selecting={selecting}
              />
            ))}
          </ul>
          {selection.any ? (
            <SelectionBar
              householdId={householdId}
              productIds={[...selection.picked.keys()]}
              packages={pickedPackages}
              locations={locations.data ?? []}
              onDone={(message) => {
                setNotice(message);
                clearSelection();
                setSelectMode(false);
              }}
              onCancel={() => {
                clearSelection();
                setSelectMode(false);
              }}
            />
          ) : null}
        </div>
      </div>
    </>
  );
}

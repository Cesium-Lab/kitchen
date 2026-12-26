import { useState, type ReactElement, type SubmitEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import {
  dangerButton,
  inputClass,
  primaryButton,
  secondaryButton,
  Section,
} from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useCreateProduct, useProductSearch } from "../inventory/api";
import { isValidQuantity, trim } from "../inventory/decimal";
import {
  BASE_UNIT_LABELS,
  formatQuantity,
  UNIT_OPTIONS,
  type BaseUnit,
  type InputUnit,
} from "../inventory/format";
import { useLocations, type Location } from "../settings/api";
import {
  useAbandonSession,
  useAddScan,
  useCommitSession,
  useOpenSession,
  useRemoveScan,
  useScanSession,
  useUpdateScan,
  type ScanItem,
} from "./api";
import { CameraScanner } from "./CameraScanner";
import type { Detection } from "./decoder";

function ProductChooser({
  item,
  onChoose,
}: {
  item: ScanItem;
  onChoose: (productId: string) => void;
}): ReactElement {
  const { householdId } = useHousehold();
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState(item.candidate?.name ?? "");
  const [baseUnit, setBaseUnit] = useState<BaseUnit>("each");
  const results = useProductSearch(householdId, search.trim());
  const create = useCreateProduct(householdId);

  if (creating) {
    return (
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (!name.trim()) return;
          create.mutate(
            { name: name.trim(), base_unit: baseUnit, brand: item.candidate?.brand ?? null },
            {
              onSuccess: (product) => {
                onChoose(product.id);
              },
            },
          );
        }}
      >
        <label className="min-w-40 flex-1">
          <span className="text-sm font-medium">Name this product</span>
          <input
            value={name}
            maxLength={120}
            onChange={(e) => {
              setName(e.target.value);
            }}
            className={`${inputClass} mt-1`}
          />
        </label>
        <label>
          <span className="text-sm font-medium">Track it by</span>
          <select
            value={baseUnit}
            onChange={(e) => {
              setBaseUnit(e.target.value as BaseUnit);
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
        <button type="submit" disabled={create.isPending || !name.trim()} className={primaryButton}>
          Create
        </button>
        <button
          type="button"
          onClick={() => {
            setCreating(false);
          }}
          className={secondaryButton}
        >
          Back
        </button>
        <ErrorText error={create.error} />
      </form>
    );
  }
  return (
    <div>
      <label className="block">
        <span className="text-sm font-medium">Match to a saved product</span>
        <input
          type="search"
          value={search}
          placeholder="Search your products"
          onChange={(e) => {
            setSearch(e.target.value);
          }}
          className={`${inputClass} mt-1`}
        />
      </label>
      <ul className="mt-1 space-y-1">
        {results.data?.slice(0, 6).map((p) => (
          <li key={p.id}>
            <button
              type="button"
              onClick={() => {
                onChoose(p.id);
              }}
              className="min-h-11 w-full rounded-lg border border-border px-3 text-left hover:bg-surface-muted"
            >
              {p.name}
            </button>
          </li>
        ))}
      </ul>
      <button
        type="button"
        onClick={() => {
          setCreating(true);
        }}
        className={`${secondaryButton} mt-2`}
      >
        New product
      </button>
    </div>
  );
}

function ItemEditor({
  item,
  locations,
  sessionId,
}: {
  item: ScanItem;
  locations: Location[];
  sessionId: string;
}): ReactElement {
  const { householdId } = useHousehold();
  const update = useUpdateScan(householdId, sessionId);
  const remove = useRemoveScan(householdId, sessionId);
  const base = item.product?.base_unit;
  const [unknown, setUnknown] = useState(item.quantity_mode === "unknown");
  const [amount, setAmount] = useState(item.quantity ? trim(item.quantity) : "");
  const [unit, setUnit] = useState<InputUnit>(base ?? "each");
  const [count, setCount] = useState(String(item.count));
  const [expires, setExpires] = useState(item.expires_on ?? "");
  const [location, setLocation] = useState(item.location_id ?? "");

  const save = (e: SubmitEvent<HTMLFormElement>): void => {
    e.preventDefault();
    update.mutate({
      itemId: item.id,
      body: {
        count: Number(count) || 1,
        expires_on: expires || null,
        ...(location ? { location_id: location } : {}),
        ...(unknown
          ? { quantity_mode: "unknown" }
          : isValidQuantity(amount)
            ? { quantity_mode: "measured", quantity: amount.trim(), unit }
            : {}),
      },
    });
  };

  return (
    <div className="mt-2 space-y-3 border-t border-border pt-3">
      {item.product === null ? (
        <ProductChooser
          item={item}
          onChoose={(productId) => {
            update.mutate({ itemId: item.id, body: { product_id: productId } });
          }}
        />
      ) : (
        <form onSubmit={save} className="grid gap-2 sm:grid-cols-3">
          <label className="flex min-h-11 items-center gap-2 sm:col-span-3">
            <input
              type="checkbox"
              checked={unknown}
              onChange={(e) => {
                setUnknown(e.target.checked);
              }}
            />
            I don't know how much
          </label>
          {!unknown ? (
            <>
              <label>
                <span className="text-sm font-medium">Amount per package</span>
                <input
                  inputMode="decimal"
                  value={amount}
                  onChange={(e) => {
                    setAmount(e.target.value);
                  }}
                  className={`${inputClass} mt-1`}
                />
              </label>
              <label>
                <span className="text-sm font-medium">Unit</span>
                <select
                  value={unit}
                  onChange={(e) => {
                    setUnit(e.target.value as InputUnit);
                  }}
                  className={`${inputClass} mt-1`}
                >
                  {UNIT_OPTIONS[base ?? "each"].map((u) => (
                    <option key={u.value} value={u.value}>
                      {u.label}
                    </option>
                  ))}
                </select>
              </label>
            </>
          ) : null}
          <label>
            <span className="text-sm font-medium">Packages</span>
            <input
              type="number"
              min={1}
              max={50}
              value={count}
              onChange={(e) => {
                setCount(e.target.value);
              }}
              className={`${inputClass} mt-1`}
            />
          </label>
          <label>
            <span className="text-sm font-medium">Date on package</span>
            <input
              type="date"
              value={expires}
              onChange={(e) => {
                setExpires(e.target.value);
              }}
              className={`${inputClass} mt-1`}
            />
          </label>
          <label>
            <span className="text-sm font-medium">Stored in</span>
            <select
              value={location}
              onChange={(e) => {
                setLocation(e.target.value);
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
          <div className="flex items-end gap-2">
            <button type="submit" disabled={update.isPending} className={primaryButton}>
              Save item
            </button>
          </div>
        </form>
      )}
      <button
        type="button"
        onClick={() => {
          remove.mutate(item.id);
        }}
        className={dangerButton}
      >
        Remove from batch
      </button>
      <ErrorText error={update.error ?? remove.error} />
    </div>
  );
}

function ItemRow({
  item,
  locations,
  sessionId,
}: {
  item: ScanItem;
  locations: Location[];
  sessionId: string;
}): ReactElement {
  const [open, setOpen] = useState(!item.ready);
  const locationName = locations.find((l) => l.id === item.location_id)?.name;
  const base = item.product?.base_unit;
  return (
    <li className="rounded-xl border border-border bg-surface p-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="font-semibold">{item.product?.name ?? "Unknown barcode"}</span>
        {item.count > 1 ? (
          <span className="rounded bg-surface-muted px-1.5 text-sm">×{item.count}</span>
        ) : null}
        <span className="text-sm text-text-muted">{item.raw_code}</span>
        {item.product && base ? (
          <span className="text-sm">
            {item.quantity_mode === "unknown"
              ? "amount unknown"
              : item.quantity
                ? formatQuantity(item.quantity, base, item.quantity_estimated)
                : "amount needed"}
            {locationName ? ` · ${locationName}` : ""}
          </span>
        ) : null}
        <span className={`text-sm font-medium ${item.ready ? "text-accent" : "text-warning"}`}>
          {item.ready ? "Ready" : "Needs details"}
        </span>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => {
            setOpen((v) => !v);
          }}
          className={`${secondaryButton} ml-auto`}
        >
          {open ? "Done" : "Edit"}
        </button>
      </div>
      {item.product === null && item.candidate ? (
        <p className="mt-1 text-sm">
          Suggestion: {item.candidate.name}
          {item.candidate.brand ? ` (${item.candidate.brand})` : ""}
          {item.candidate.quantity_text ? ` · ${item.candidate.quantity_text}` : ""}
        </p>
      ) : null}
      {open ? (
        <ItemEditor
          key={`${item.id}:${item.product?.id ?? ""}`}
          item={item}
          locations={locations}
          sessionId={sessionId}
        />
      ) : null}
    </li>
  );
}

function ActiveSession({ sessionId }: { sessionId: string }): ReactElement {
  const { householdId } = useHousehold();
  const navigate = useNavigate();
  const session = useScanSession(householdId, sessionId);
  const locations = useLocations(householdId);
  const add = useAddScan(householdId, sessionId);
  const commit = useCommitSession(householdId, sessionId);
  const abandon = useAbandonSession(householdId, sessionId);
  const [code, setCode] = useState("");

  const onDetect = (d: Detection): void => {
    add.mutate({ code: d.code, format: d.format });
  };
  if (session.isPending) return <p role="status">Loading scan…</p>;
  if (session.isError) return <ErrorText error={session.error} />;
  const s = session.data;
  if (s.status !== "open") {
    return (
      <Section title={s.status === "committed" ? "Batch saved" : "Batch discarded"}>
        <p>
          {s.status === "committed"
            ? `${String(s.items.length)} items added to your inventory.`
            : "Nothing was added."}
        </p>
        <div className="mt-3 flex gap-2">
          <Link to="/inventory" className={`${primaryButton} inline-flex items-center`}>
            Go to inventory
          </Link>
          <Link to="/inventory/scan" className={`${secondaryButton} inline-flex items-center`}>
            Scan another batch
          </Link>
        </div>
      </Section>
    );
  }
  const allReady = s.items.length > 0 && s.items.every((i) => i.ready);

  return (
    <div className="space-y-4">
      <Section title="Scan">
        <CameraScanner mode="batch" onDetect={onDetect} />
        <form
          className="mt-3 flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (!code.trim()) return;
            add.mutate(
              { code: code.trim() },
              {
                onSuccess: () => {
                  setCode("");
                },
              },
            );
          }}
        >
          <label className="min-w-48 flex-1">
            <span className="text-sm font-medium">Or type a barcode</span>
            <input
              inputMode="numeric"
              value={code}
              onChange={(e) => {
                setCode(e.target.value);
              }}
              className={`${inputClass} mt-1`}
            />
          </label>
          <button type="submit" disabled={add.isPending || !code.trim()} className={primaryButton}>
            Add
          </button>
        </form>
        <ErrorText error={add.error} />
      </Section>

      <Section
        title={`This batch (${String(s.items.length)})`}
        description="Nothing is added to your inventory until you save the batch."
      >
        {s.items.length === 0 ? (
          <p className="text-text-muted">Scan or type a barcode to start.</p>
        ) : null}
        <ul aria-label="Scanned items" className="space-y-2">
          {s.items.map((item) => (
            <ItemRow
              key={item.id}
              item={item}
              locations={locations.data ?? []}
              sessionId={sessionId}
            />
          ))}
        </ul>
        <div className="mt-4 flex flex-wrap gap-2">
          <button
            type="button"
            disabled={!allReady || commit.isPending}
            onClick={() => {
              commit.mutate(null);
            }}
            className={primaryButton}
          >
            {commit.isPending ? "Saving…" : "Save batch to inventory"}
          </button>
          <button
            type="button"
            onClick={() => {
              abandon.mutate(undefined, {
                onSuccess: () => {
                  void navigate("/inventory");
                },
              });
            }}
            className={secondaryButton}
          >
            Discard batch
          </button>
        </div>
        {!allReady && s.items.length > 0 ? (
          <p className="mt-2 text-sm text-text-muted">
            Finish the items marked "Needs details" first.
          </p>
        ) : null}
        <ErrorText error={commit.error} />
        {commit.uncertain ? (
          <p className="text-sm text-text-muted">
            Couldn't confirm the save. Pressing Save again is safe.
          </p>
        ) : null}
      </Section>
    </div>
  );
}

export function ScanPage(): ReactElement {
  const { householdId } = useHousehold();
  const [params, setParams] = useSearchParams();
  const open = useOpenSession(householdId);
  const sessionId = params.get("session");

  return (
    <>
      <PageHeader title="Scan groceries" />
      {sessionId ? (
        <ActiveSession key={sessionId} sessionId={sessionId} />
      ) : (
        <Section
          title="Batch scanning"
          description="Scan a whole bag of groceries, then review and save them together."
        >
          <button
            type="button"
            disabled={open.isPending}
            onClick={() => {
              open.mutate(undefined, {
                onSuccess: (s) => {
                  setParams({ session: s.id });
                },
              });
            }}
            className={primaryButton}
          >
            Start a batch
          </button>
          <ErrorText error={open.error} />
        </Section>
      )}
    </>
  );
}

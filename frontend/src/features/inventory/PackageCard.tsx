import { useQueryClient } from "@tanstack/react-query";
import { useState, type ReactElement, type ReactNode } from "react";

import { ApiRequestError, errorMessage } from "../../api/errors";
import { dangerButton, inputClass, primaryButton, secondaryButton } from "../../components/Section";
import type { Location } from "../settings/api";
import {
  refreshInventory,
  useConsume,
  useCorrect,
  useDiscard,
  useMove,
  useUpdateBatch,
  type Batch,
} from "./api";
import { half, isValidQuantity, toMicro } from "./decimal";
import {
  EXPIRY_TONE,
  expiryLabel,
  formatQuantity,
  UNIT_OPTIONS,
  type BaseUnit,
  type InputUnit,
} from "./format";

type Panel = "use" | "update" | "discard" | "move" | "edit" | null;

type Props = {
  householdId: string;
  batch: Batch;
  locations: Location[];
  suggested: boolean;
};

function ActionError({
  error,
  onRefresh,
}: {
  error: unknown;
  onRefresh: () => void;
}): ReactElement | null {
  if (!error) return null;
  if (error instanceof ApiRequestError && error.code === "STALE_BATCH_VERSION") {
    return (
      <div role="alert" className="mt-2 rounded-lg border border-warning/50 p-2 text-sm">
        This package changed since you opened it (maybe on another device). Review the current
        amount, then try again.
        <button type="button" onClick={onRefresh} className={`${secondaryButton} ml-2`}>
          Refresh
        </button>
      </div>
    );
  }
  const uncertain = !(error instanceof ApiRequestError);
  return (
    <p role="alert" className="mt-2 text-sm text-danger">
      {errorMessage(error)}
      {uncertain ? " Trying again is safe: the same change won't be applied twice." : ""}
    </p>
  );
}

function AmountInput({
  unit,
  amount,
  setAmount,
  inputUnit,
  setInputUnit,
  label,
}: {
  unit: BaseUnit;
  amount: string;
  setAmount: (v: string) => void;
  inputUnit: InputUnit;
  setInputUnit: (u: InputUnit) => void;
  label: string;
}): ReactElement {
  return (
    <div className="flex flex-wrap items-end gap-2">
      <label className="w-28">
        <span className="text-sm font-medium">{label}</span>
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
        <span className="sr-only">Unit</span>
        <select
          value={inputUnit}
          onChange={(e) => {
            setInputUnit(e.target.value as InputUnit);
          }}
          className={inputClass}
        >
          {UNIT_OPTIONS[unit].map((u) => (
            <option key={u.value} value={u.value}>
              {u.label}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}

const DISCARD_REASONS = ["Spoiled", "Past its date", "Didn't like it", "Other"];

export function PackageCard({ householdId, batch, locations, suggested }: Props): ReactElement {
  const client = useQueryClient();
  const consume = useConsume(householdId);
  const discard = useDiscard(householdId);
  const move = useMove(householdId);
  const correct = useCorrect(householdId);
  const update = useUpdateBatch(householdId);
  const [panel, setPanel] = useState<Panel>(null);
  const [amount, setAmount] = useState("");
  const [inputUnit, setInputUnit] = useState<InputUnit>(batch.unit);
  const [exact, setExact] = useState(false);
  const [reason, setReason] = useState(DISCARD_REASONS[0] ?? "Other");
  const [destination, setDestination] = useState("");
  const [expires, setExpires] = useState(batch.expires_on ?? "");
  const [opened, setOpened] = useState(batch.opened_at !== null);
  const [notes, setNotes] = useState(batch.notes ?? "");

  const unit: BaseUnit = batch.unit;
  const measured = batch.quantity_mode === "measured";
  const remaining = batch.quantity_remaining ?? "0";
  const version = batch.version;
  const locationName =
    locations.find((l) => l.id === batch.location_id)?.name ?? "Unknown location";
  const otherLocations = locations.filter(
    (l) => l.id !== batch.location_id && l.archived_at === null,
  );
  const mutations = [consume, discard, move, correct, update];
  const busy = mutations.some((m) => m.isPending);
  const error = mutations.find((m) => m.isError)?.error;

  const open = (next: Panel): void => {
    for (const m of mutations) m.reset();
    setAmount("");
    setInputUnit(unit);
    setPanel(panel === next ? null : next);
  };
  const done = (): void => {
    setPanel(null);
  };
  const refresh = (): void => {
    for (const m of mutations) m.reset();
    void refreshInventory(client, householdId);
  };
  const id = batch.id;

  const button = (label: string, onClick: () => void, extra = ""): ReactNode => (
    <button
      key={label}
      type="button"
      disabled={busy}
      onClick={onClick}
      className={`${secondaryButton} ${extra}`}
    >
      {label}
    </button>
  );

  return (
    <li className="rounded-xl border border-border bg-surface p-3">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="text-lg font-semibold">
          {formatQuantity(batch.quantity_remaining, unit, batch.quantity_estimated)}
        </span>
        <span className="text-text-muted">{locationName}</span>
        <span className={EXPIRY_TONE[batch.expiry_bucket]}>
          {expiryLabel(batch.expiry_bucket, batch.days_until_expiry, batch.expires_on)}
        </span>
        {batch.opened_at ? <span className="text-sm text-text-muted">Opened</span> : null}
        {suggested ? (
          <span className="rounded bg-surface-muted px-1.5 text-xs font-medium">
            Use this one first
          </span>
        ) : null}
      </div>
      {batch.notes ? <p className="mt-1 text-sm text-text-muted">{batch.notes}</p> : null}

      <div className="mt-2 flex flex-wrap gap-2" role="group" aria-label="Package actions">
        {button("Use", () => {
          open("use");
        })}
        {measured
          ? button("Update amount", () => {
              open("update");
            })
          : null}
        {otherLocations.length
          ? button("Move", () => {
              open("move");
            })
          : null}
        {button("Discard", () => {
          open("discard");
        })}
        {button("Edit details", () => {
          open("edit");
        })}
      </div>

      {panel === "use" ? (
        <div className="mt-3 space-y-2">
          {measured ? (
            <>
              <div className="flex flex-wrap gap-2">
                {unit === "each" && toMicro(remaining) >= 1_000_000n
                  ? button("Use 1", () => {
                      consume.mutate(
                        {
                          batchId: id,
                          body: { expected_version: version, quantity: "1", unit: "each" },
                        },
                        { onSuccess: done },
                      );
                    })
                  : null}
                {toMicro(half(remaining)) > 0n
                  ? button("Use half", () => {
                      consume.mutate(
                        {
                          batchId: id,
                          body: { expected_version: version, quantity: half(remaining), unit },
                        },
                        { onSuccess: done },
                      );
                    })
                  : null}
                {button("Use all", () => {
                  consume.mutate(
                    { batchId: id, body: { expected_version: version, all_remaining: true } },
                    { onSuccess: done },
                  );
                })}
              </div>
              <form
                className="flex flex-wrap items-end gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (isValidQuantity(amount))
                    consume.mutate(
                      {
                        batchId: id,
                        body: {
                          expected_version: version,
                          quantity: amount.trim(),
                          unit: inputUnit,
                        },
                      },
                      { onSuccess: done },
                    );
                }}
              >
                <AmountInput
                  unit={unit}
                  amount={amount}
                  setAmount={setAmount}
                  inputUnit={inputUnit}
                  setInputUnit={setInputUnit}
                  label="Amount used"
                />
                <button
                  type="submit"
                  disabled={busy || !isValidQuantity(amount)}
                  className={primaryButton}
                >
                  Use amount
                </button>
              </form>
            </>
          ) : (
            button("Mark used up", () => {
              consume.mutate(
                { batchId: id, body: { expected_version: version, close_unknown: true } },
                { onSuccess: done },
              );
            })
          )}
        </div>
      ) : null}

      {panel === "update" && measured ? (
        <div className="mt-3 space-y-2">
          <p className="text-sm text-text-muted">Rough is fine: how much is left?</p>
          <div className="flex flex-wrap gap-2">
            {(
              [
                ["About ¾ left", "0.75"],
                ["About half left", "0.5"],
                ["About ¼ left", "0.25"],
              ] as const
            ).map(([label, fraction]) =>
              button(label, () => {
                correct.mutate(
                  {
                    batchId: id,
                    body: {
                      expected_version: version,
                      remaining_fraction: fraction,
                      reason: "estimate_update",
                    },
                  },
                  { onSuccess: done },
                );
              }),
            )}
            {button("Used up", () => {
              consume.mutate(
                { batchId: id, body: { expected_version: version, all_remaining: true } },
                { onSuccess: done },
              );
            })}
          </div>
          <form
            className="flex flex-wrap items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (!isValidQuantity(amount)) return;
              correct.mutate(
                {
                  batchId: id,
                  body: {
                    expected_version: version,
                    target_quantity: amount.trim(),
                    unit: inputUnit,
                    reason: exact ? "measured" : "estimate_update",
                    quantity_estimated: !exact,
                  },
                },
                { onSuccess: done },
              );
            }}
          >
            <AmountInput
              unit={unit}
              amount={amount}
              setAmount={setAmount}
              inputUnit={inputUnit}
              setInputUnit={setInputUnit}
              label="Amount left"
            />
            <label className="flex min-h-11 items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={exact}
                onChange={(e) => {
                  setExact(e.target.checked);
                }}
              />
              I weighed or counted it
            </label>
            <button
              type="submit"
              disabled={busy || !isValidQuantity(amount)}
              className={primaryButton}
            >
              Set amount
            </button>
          </form>
        </div>
      ) : null}

      {panel === "discard" ? (
        <div className="mt-3 space-y-2">
          <label className="block max-w-60">
            <span className="text-sm font-medium">Why?</span>
            <select
              value={reason}
              onChange={(e) => {
                setReason(e.target.value);
              }}
              className={`${inputClass} mt-1`}
            >
              {DISCARD_REASONS.map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
          </label>
          <div className="flex flex-wrap items-end gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                discard.mutate(
                  {
                    batchId: id,
                    body: measured
                      ? { expected_version: version, all_remaining: true, reason }
                      : { expected_version: version, close_unknown: true, reason },
                  },
                  { onSuccess: done },
                );
              }}
              className={dangerButton}
            >
              {measured ? "Discard all" : "Discard"}
            </button>
          </div>
          {measured ? (
            <form
              className="flex flex-wrap items-end gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (isValidQuantity(amount))
                  discard.mutate(
                    {
                      batchId: id,
                      body: {
                        expected_version: version,
                        quantity: amount.trim(),
                        unit: inputUnit,
                        reason,
                      },
                    },
                    { onSuccess: done },
                  );
              }}
            >
              <AmountInput
                unit={unit}
                amount={amount}
                setAmount={setAmount}
                inputUnit={inputUnit}
                setInputUnit={setInputUnit}
                label="Or just"
              />
              <button
                type="submit"
                disabled={busy || !isValidQuantity(amount)}
                className={dangerButton}
              >
                Discard amount
              </button>
            </form>
          ) : null}
        </div>
      ) : null}

      {panel === "move" ? (
        <div className="mt-3 space-y-2">
          <label className="block max-w-60">
            <span className="text-sm font-medium">Move to</span>
            <select
              value={destination}
              onChange={(e) => {
                setDestination(e.target.value);
              }}
              className={`${inputClass} mt-1`}
            >
              <option value="">Choose…</option>
              {otherLocations.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            disabled={busy || !destination}
            onClick={() => {
              move.mutate(
                {
                  batchId: id,
                  body: {
                    expected_version: version,
                    all_remaining: true,
                    destination_location_id: destination,
                  },
                },
                { onSuccess: done },
              );
            }}
            className={primaryButton}
          >
            Move whole package
          </button>
          {measured ? (
            <form
              className="flex flex-wrap items-end gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (destination && isValidQuantity(amount))
                  move.mutate(
                    {
                      batchId: id,
                      body: {
                        expected_version: version,
                        quantity: amount.trim(),
                        unit: inputUnit,
                        destination_location_id: destination,
                      },
                    },
                    { onSuccess: done },
                  );
              }}
            >
              <AmountInput
                unit={unit}
                amount={amount}
                setAmount={setAmount}
                inputUnit={inputUnit}
                setInputUnit={setInputUnit}
                label="Or move part"
              />
              <button
                type="submit"
                disabled={busy || !destination || !isValidQuantity(amount)}
                className={secondaryButton}
              >
                Move part
              </button>
            </form>
          ) : null}
        </div>
      ) : null}

      {panel === "edit" ? (
        <form
          className="mt-3 grid gap-2 sm:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault();
            update.mutate(
              {
                batchId: id,
                body: {
                  expected_version: version,
                  expires_on: expires || null,
                  opened_at: opened ? (batch.opened_at ?? new Date().toISOString()) : null,
                  notes: notes.trim() || null,
                },
              },
              { onSuccess: done },
            );
          }}
        >
          <label className="block">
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
          <label className="flex min-h-11 items-center gap-2 self-end">
            <input
              type="checkbox"
              checked={opened}
              onChange={(e) => {
                setOpened(e.target.checked);
              }}
            />
            Opened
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
          <div>
            <button type="submit" disabled={busy} className={primaryButton}>
              Save details
            </button>
          </div>
        </form>
      ) : null}

      <ActionError error={error} onRefresh={refresh} />
    </li>
  );
}

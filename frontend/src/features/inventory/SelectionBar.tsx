import { useQueryClient } from "@tanstack/react-query";
import { useState, type ReactElement } from "react";
import { useNavigate } from "react-router";

import { inputClass, primaryButton, secondaryButton } from "../../components/Section";
import { useDefaultListId } from "../shopping/api";
import { refreshInventory, type Batch } from "./api";
import { addAllToList, discardAll, markUsedUp, moveAll, type BulkResult } from "./bulk";

const DISCARD_REASONS = ["Spoiled", "Past its date", "Didn't like it", "Other"];

type Step = "menu" | "used" | "discard" | "move";

function plural(n: number, word: string): string {
  return `${String(n)} ${word}${n === 1 ? "" : "s"}`;
}

function summary(r: BulkResult, verb: string): string {
  const done = `${plural(r.done, "package")} ${verb}`;
  if (!r.failed) return `${done}.`;
  return `${done}; ${plural(r.failed, "package")} couldn't be changed (${r.messages.join(" ")}).`;
}

/** Sticky bar for the inventory selection (owner design, after the Heart inbox): counts,
 * then the bulk actions. Destructive ones confirm inline before anything changes. */
export function SelectionBar({
  householdId,
  productIds,
  packages,
  locations,
  onDone,
  onCancel,
}: {
  householdId: string;
  productIds: string[];
  packages: Batch[];
  locations: { id: string; name: string }[];
  onDone: (message: string) => void;
  onCancel: () => void;
}): ReactElement {
  const client = useQueryClient();
  const navigate = useNavigate();
  const listId = useDefaultListId(householdId);
  const [step, setStep] = useState<Step>("menu");
  const [reason, setReason] = useState(DISCARD_REASONS[0] ?? "Other");
  const [destination, setDestination] = useState("");
  const [busy, setBusy] = useState(false);

  const finish = async (run: () => Promise<string>): Promise<void> => {
    setBusy(true);
    try {
      const message = await run();
      await refreshInventory(client, householdId);
      setStep("menu");
      onDone(message);
    } finally {
      setBusy(false);
    }
  };

  const count = `${plural(productIds.length, "product")} · ${plural(packages.length, "package")} selected`;

  return (
    <div
      role="region"
      aria-label="Selection"
      className="fixed inset-x-3 bottom-[calc(4.5rem+env(safe-area-inset-bottom))] z-30 rounded-xl border border-accent bg-surface p-3 shadow-lg md:sticky md:inset-x-auto md:bottom-3 md:mt-3"
    >
      <div className="flex flex-wrap items-center gap-2">
        <p className="mr-auto font-semibold" aria-live="polite">
          {count}
        </p>
        {step === "menu" ? (
          <>
            <button
              type="button"
              disabled={busy || !listId}
              onClick={() =>
                void finish(async () => {
                  if (!listId) return "No shopping list.";
                  const r = await addAllToList(householdId, listId, productIds);
                  const added = r.done - r.already;
                  return `${plural(added, "product")} added to the shopping list${
                    r.already ? `, ${String(r.already)} already on it` : ""
                  }${r.failed ? `; ${String(r.failed)} failed` : ""}.`;
                })
              }
              className={secondaryButton}
            >
              Add to list
            </button>
            <button
              type="button"
              onClick={() => {
                void navigate(`/?use=${productIds.join(",")}`);
              }}
              className={secondaryButton}
            >
              Find recipes
            </button>
            <button
              type="button"
              disabled={!packages.length}
              onClick={() => {
                setStep("used");
              }}
              className={secondaryButton}
            >
              Used up
            </button>
            <button
              type="button"
              disabled={!packages.length}
              onClick={() => {
                setStep("discard");
              }}
              className={secondaryButton}
            >
              Discard
            </button>
            <button
              type="button"
              disabled={!packages.length}
              onClick={() => {
                setStep("move");
              }}
              className={secondaryButton}
            >
              Move to…
            </button>
            <button type="button" onClick={onCancel} className={secondaryButton}>
              Cancel
            </button>
          </>
        ) : null}
      </div>

      {step !== "menu" ? (
        <div className="mt-2 flex flex-wrap items-end gap-2">
          <p className="w-full sm:w-auto">
            {step === "used"
              ? `Mark ${plural(packages.length, "package")} used up?`
              : step === "discard"
                ? `Discard ${plural(packages.length, "package")}? This counts as waste.`
                : `Move ${plural(packages.length, "package")} to:`}
          </p>
          {step === "discard" ? (
            <label className="w-44">
              <span className="sr-only">Why?</span>
              <select
                value={reason}
                onChange={(e) => {
                  setReason(e.target.value);
                }}
                className={inputClass}
              >
                {DISCARD_REASONS.map((r) => (
                  <option key={r}>{r}</option>
                ))}
              </select>
            </label>
          ) : null}
          {step === "move" ? (
            <label className="w-44">
              <span className="sr-only">Move to</span>
              <select
                value={destination}
                onChange={(e) => {
                  setDestination(e.target.value);
                }}
                className={inputClass}
              >
                <option value="">Choose…</option>
                {locations.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          <button
            type="button"
            disabled={busy || (step === "move" && !destination)}
            onClick={() =>
              void finish(async () => {
                if (step === "used")
                  return summary(await markUsedUp(householdId, packages), "used up");
                if (step === "discard")
                  return summary(await discardAll(householdId, packages, reason), "discarded");
                return summary(await moveAll(householdId, packages, destination), "moved");
              })
            }
            className={primaryButton}
          >
            {busy
              ? "Saving…"
              : step === "used"
                ? "Mark used up"
                : step === "discard"
                  ? "Discard"
                  : "Move"}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setStep("menu");
            }}
            className={secondaryButton}
          >
            Back
          </button>
        </div>
      ) : null}
    </div>
  );
}

import { useState, type ReactElement, type SubmitEvent } from "react";

import { ErrorText } from "../../components/ErrorText";
import { inputClass, secondaryButton } from "../../components/Section";
import type { Product } from "../inventory/api";
import { isValidQuantity } from "../inventory/decimal";
import { defaultUnit, formatAmount, stockText, unitChoices } from "./amounts";
import { useDeleteThreshold, useSetThreshold, type AmountUnit, type ProductThreshold } from "./api";

/** "Keep at least …" for one product: shows the current threshold and edits it. */
export function ThresholdEditor({
  householdId,
  product,
  state,
  compact = false,
}: {
  householdId: string;
  product: Product;
  state: ProductThreshold;
  compact?: boolean;
}): ReactElement {
  const set = useSetThreshold(householdId);
  const remove = useDeleteThreshold(householdId);
  const current = state.threshold;
  const [editing, setEditing] = useState(false);
  const [quantity, setQuantity] = useState(current?.min.display_quantity ?? "");
  const [unit, setUnit] = useState<AmountUnit>(current?.min.display_unit ?? defaultUnit(product));
  const [problem, setProblem] = useState<string | null>(null);
  const choices = unitChoices(product);
  const effectiveUnit = choices.some((c) => c.value === unit)
    ? unit
    : (choices[0]?.value ?? "each");
  const busy = set.isPending || remove.isPending;

  const save = (event: SubmitEvent<HTMLFormElement>): void => {
    event.preventDefault();
    if (!isValidQuantity(quantity)) {
      setProblem("Enter an amount greater than zero.");
      return;
    }
    setProblem(null);
    set.mutate(
      {
        productId: product.id,
        body: { min_quantity: quantity.trim(), unit: effectiveUnit, enabled: true },
      },
      {
        onSuccess: () => {
          setEditing(false);
        },
      },
    );
  };

  const summary = current ? (
    <p>
      Keep at least{" "}
      <span className="font-semibold">{formatAmount(current.min, product.package_label)}</span>
      {current.enabled ? null : <span className="text-text-muted"> (paused)</span>}
      <span className="text-text-muted">
        {" "}
        · have{" "}
        {stockText(
          state.stock.measured_total,
          state.stock.unit,
          current.min,
          product.package_label,
        )}
        {state.stock.unknown_package_count > 0 ? " plus some without an amount" : ""}
      </span>
      {state.low ? <span className="font-semibold text-warning"> · Running low</span> : null}
    </p>
  ) : (
    <p className="text-text-muted">No low-stock alert. Set one to get shopping suggestions.</p>
  );

  if (!editing) {
    return (
      <div className={compact ? "space-y-1" : "space-y-2"}>
        {summary}
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => {
              setEditing(true);
            }}
            className={secondaryButton}
          >
            {current ? "Change" : "Set a low-stock alert"}
          </button>
          {current ? (
            <>
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  set.mutate({
                    productId: product.id,
                    body: {
                      min_quantity: current.min.display_quantity,
                      unit: current.min.display_unit,
                      enabled: !current.enabled,
                    },
                  });
                }}
                className={secondaryButton}
              >
                {current.enabled ? "Pause" : "Resume"}
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  remove.mutate(product.id);
                }}
                className={secondaryButton}
              >
                Remove alert
              </button>
            </>
          ) : null}
        </div>
        <ErrorText error={set.error ?? remove.error} />
      </div>
    );
  }

  return (
    <form onSubmit={save} noValidate className="space-y-2">
      <div className="flex flex-wrap items-end gap-2">
        <label className="w-28">
          <span className="text-sm font-medium">Keep at least</span>
          <input
            inputMode="decimal"
            value={quantity}
            onChange={(e) => {
              setQuantity(e.target.value);
            }}
            className={`${inputClass} mt-1`}
          />
        </label>
        <label className="w-36">
          <span className="text-sm font-medium">Unit</span>
          <select
            value={effectiveUnit}
            onChange={(e) => {
              setUnit(e.target.value as AmountUnit);
            }}
            className={`${inputClass} mt-1`}
          >
            {choices.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" disabled={busy} className={secondaryButton}>
          Save alert
        </button>
        <button
          type="button"
          onClick={() => {
            setEditing(false);
          }}
          className={secondaryButton}
        >
          Cancel
        </button>
      </div>
      {problem ? (
        <p role="alert" className="text-sm text-danger">
          {problem}
        </p>
      ) : null}
      <ErrorText error={set.error} />
    </form>
  );
}

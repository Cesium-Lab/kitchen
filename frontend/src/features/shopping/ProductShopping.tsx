import type { ReactElement } from "react";

import { ApiRequestError } from "../../api/errors";
import { ErrorText } from "../../components/ErrorText";
import { secondaryButton } from "../../components/Section";
import type { Product } from "../inventory/api";
import { useAddItem, useDefaultListId, useThreshold, type Amount } from "./api";
import { ThresholdEditor } from "./ThresholdEditor";

/** The product page's low-stock alert. Keyed by the threshold so edits start fresh. */
export function ProductThreshold({
  householdId,
  product,
}: {
  householdId: string;
  product: Product;
}): ReactElement {
  const state = useThreshold(householdId, product.id);
  if (state.isPending) return <p role="status">Loading…</p>;
  if (state.isError) return <ErrorText error={state.error} />;
  return (
    <ThresholdEditor
      key={state.data.threshold?.updated_at ?? "none"}
      householdId={householdId}
      product={product}
      state={state.data}
    />
  );
}

/** "Add to list" for a product, optionally with an amount. Never adds twice: an
 * already-listed product shows as such. */
export function AddToListButton({
  householdId,
  productId,
  productName,
  amount,
  label = "Add to shopping list",
}: {
  householdId: string;
  productId: string;
  productName: string;
  amount?: Amount | null;
  label?: string;
}): ReactElement {
  const listId = useDefaultListId(householdId);
  const add = useAddItem(householdId);
  const duplicate = add.error instanceof ApiRequestError && add.error.code === "ALREADY_EXISTS";
  if (add.isSuccess || duplicate) {
    return (
      <p role="status" className="text-sm text-text-muted">
        On your list
      </p>
    );
  }
  return (
    <>
      <button
        type="button"
        disabled={!listId || add.isPending}
        aria-label={`${label}: ${productName}`}
        onClick={() => {
          if (!listId) return;
          add.mutate({
            listId,
            body: {
              product_id: productId,
              ...(amount ? { quantity: amount.display_quantity, unit: amount.display_unit } : {}),
            },
          });
        }}
        className={secondaryButton}
      >
        {label}
      </button>
      <ErrorText error={add.error} />
    </>
  );
}

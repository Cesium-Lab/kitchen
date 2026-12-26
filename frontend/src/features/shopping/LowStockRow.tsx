import type { ReactElement } from "react";
import { Link } from "react-router";

import { formatAmount, stockText } from "./amounts";
import type { LowStockItem } from "./api";
import { AddToListButton } from "./ProductShopping";

/** One low-stock product: what you have, the alert level, and an explicit "Add to list"
 * with the suggested amount (never added automatically). */
export function LowStockRow({
  householdId,
  item,
}: {
  householdId: string;
  item: LowStockItem;
}): ReactElement {
  const packageLabel = item.package_label;
  return (
    <li className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-bg p-2">
      <span className="min-w-0 flex-1">
        <Link
          to={`/inventory/products/${item.product_id}`}
          className="font-semibold underline-offset-2 hover:underline"
        >
          {item.product_name}
        </Link>
        <span className="block text-sm text-text-muted">
          Have {stockText(item.stock.measured_total, item.stock.unit, item.min, packageLabel)} ·
          keep {formatAmount(item.min, packageLabel)}
        </span>
        {item.confidence === "incomplete" ? (
          <span className="block text-sm text-warning">
            Some packages have no amount, so you may already have enough.
          </span>
        ) : null}
      </span>
      {item.on_list ? (
        <span className="text-sm text-text-muted">
          On your list
          {item.suggested ? ` · needs ${formatAmount(item.suggested, packageLabel)} more` : ""}
        </span>
      ) : (
        <AddToListButton
          householdId={householdId}
          productId={item.product_id}
          productName={item.product_name}
          amount={item.suggested}
          label={
            item.suggested ? `Add ${formatAmount(item.suggested, packageLabel)}` : "Add to list"
          }
        />
      )}
    </li>
  );
}

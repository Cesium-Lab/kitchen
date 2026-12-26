import type { StockEvent } from "./api";
import { trim } from "./decimal";
import { formatAmount, type BaseUnit } from "./format";

function amount(e: StockEvent): string {
  if (e.delta === null || e.unit === null) return "";
  const value = e.delta.startsWith("-") ? e.delta.slice(1) : e.delta;
  return formatAmount(trim(value), e.unit as BaseUnit);
}

export function describeEvent(e: StockEvent): string {
  const a = amount(e);
  switch (e.event_type) {
    case "stock_in":
      return a ? `Added ${a}` : "Added (amount unknown)";
    case "consume":
      return `Used ${a}`;
    case "waste":
      return `Discarded ${a}${e.reason ? ` (${e.reason})` : ""}`;
    case "correct": {
      const before = e.previous_quantity
        ? formatAmount(trim(e.previous_quantity), e.unit as BaseUnit)
        : "";
      const after = e.resulting_quantity
        ? formatAmount(trim(e.resulting_quantity), e.unit as BaseUnit)
        : "";
      const why = e.reason === "estimate_update" ? "updated estimate" : (e.reason ?? "");
      return `Amount ${before} → ${after}${why ? ` (${why})` : ""}`;
    }
    case "move_out":
      return a ? `Moved out ${a}` : "Moved out";
    case "move_in":
      return a ? `Moved in ${a}` : "Moved in";
    case "unknown_close":
      return e.reason?.startsWith("discarded") ? `Discarded${e.reason.slice(9)}` : "Marked used up";
  }
}

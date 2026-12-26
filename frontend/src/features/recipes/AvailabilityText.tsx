import type { ReactElement } from "react";

import type { Availability } from "./api";

const TONE: Record<Availability["tier"], string> = {
  can_make_now: "text-accent",
  almost: "text-warning",
  needs_more: "text-text-muted",
};

/** Feasibility in words (never colour alone). */
export function availabilityLabel(a: Availability): string {
  if (a.mapped_count === 0) return "No ingredients linked to stock";
  if (a.tier === "can_make_now") return a.probably ? "Probably can make now" : "Can make now";
  if (a.tier === "almost") return `Almost: need ${a.missing[0] ?? "one thing"}`;
  return `Needs ${String(a.missing.length)} more: ${a.missing.slice(0, 3).join(", ")}${
    a.missing.length > 3 ? "…" : ""
  }`;
}

export function AvailabilityText({ availability }: { availability: Availability }): ReactElement {
  return (
    <span
      className={`block text-sm font-medium ${
        availability.mapped_count === 0 ? "text-text-muted" : TONE[availability.tier]
      }`}
    >
      {availabilityLabel(availability)}
    </span>
  );
}

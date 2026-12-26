import type { ReactElement } from "react";

import type { Availability } from "./api";
import { availabilityLabel } from "./availability";

const TONE: Record<Availability["tier"], string> = {
  can_make_now: "text-accent",
  almost: "text-warning",
  needs_more: "text-text-muted",
};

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

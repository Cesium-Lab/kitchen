import type { Trip } from "./api";

const DAY = new Intl.DateTimeFormat(undefined, {
  weekday: "short",
  month: "short",
  day: "numeric",
  year: "numeric",
});

export function tripDate(trip: Trip): string {
  return DAY.format(new Date(trip.occurred_at));
}

/** "4.99 USD recorded (1 of 2 priced)" — recorded spend, not necessarily the full bill. */
export function totalText(trip: Trip): string {
  if (!trip.recorded_total) return "No prices recorded";
  const coverage =
    trip.priced_line_count < trip.line_count
      ? ` (${String(trip.priced_line_count)} of ${String(trip.line_count)} priced)`
      : "";
  return `${trip.recorded_total} ${trip.currency ?? ""} recorded${coverage}`;
}

import type { ReactElement } from "react";
import { Link } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { useHousehold } from "../auth/householdContext";
import { useTrips } from "./api";
import { totalText, tripDate } from "./format";

export function TripsPage(): ReactElement {
  const { householdId } = useHousehold();
  const trips = useTrips(householdId);
  return (
    <>
      <PageHeader title="Shopping trips" />
      {trips.isPending ? <p role="status">Loading…</p> : null}
      <ErrorText error={trips.error} />
      {trips.data?.length === 0 ? (
        <p className="rounded-xl border border-dashed border-border bg-surface p-6 text-text-muted">
          No trips yet. Each checkout on the{" "}
          <Link to="/shopping" className="text-accent underline">
            shopping list
          </Link>{" "}
          becomes a trip.
        </p>
      ) : null}
      <ul aria-label="Shopping trips" className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
        {trips.data?.map((trip) => {
          const names = [...new Set(trip.lines.map((l) => l.label))];
          return (
            <li key={trip.id}>
              <Link
                to={`/shopping/trips/${trip.id}`}
                className="block h-full rounded-xl border border-border bg-surface p-3 hover:bg-surface-muted"
              >
                <span className="block font-semibold">
                  {tripDate(trip)}
                  {trip.merchant ? ` · ${trip.merchant}` : ""}
                </span>
                <span className="block text-sm text-text-muted">
                  {names.length} item{names.length === 1 ? "" : "s"} · {totalText(trip)}
                  {trip.images.length
                    ? ` · ${String(trip.images.length)} receipt photo${trip.images.length === 1 ? "" : "s"}`
                    : ""}
                </span>
                <span className="block truncate text-sm text-text-muted">{names.join(", ")}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </>
  );
}

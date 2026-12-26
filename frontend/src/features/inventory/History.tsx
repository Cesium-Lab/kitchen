import type { ReactElement } from "react";

import type { StockEvent } from "./api";
import { describeEvent } from "./events";

const TIME_FORMAT = new Intl.DateTimeFormat(undefined, {
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
});

export function History({ events }: { events: StockEvent[] }): ReactElement {
  if (events.length === 0) return <p className="text-text-muted">No activity yet.</p>;
  return (
    <ol aria-label="Activity history" className="space-y-1">
      {events.map((e) => (
        <li
          key={e.id}
          className="flex flex-wrap justify-between gap-x-3 border-b border-border py-2 text-sm last:border-b-0"
        >
          <span>{describeEvent(e)}</span>
          <span className="text-text-muted">
            {e.actor_display_name} ·{" "}
            <time dateTime={e.occurred_at}>{TIME_FORMAT.format(new Date(e.occurred_at))}</time>
          </span>
        </li>
      ))}
    </ol>
  );
}

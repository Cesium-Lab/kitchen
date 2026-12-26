import type { ReactElement } from "react";

/** Honest placeholder for routes whose feature lands in a later checkpoint. */
export function NotYetAvailable({
  what,
  checkpoint,
}: {
  what: string;
  checkpoint: number;
}): ReactElement {
  return (
    <section className="rounded-xl border border-dashed border-border bg-surface p-6 text-text-muted">
      <p>
        {what} is not built yet. It is planned for implementation checkpoint {checkpoint}.
      </p>
    </section>
  );
}

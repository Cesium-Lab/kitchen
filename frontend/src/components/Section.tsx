import { useId, type ReactElement, type ReactNode } from "react";

export function Section({
  title,
  description,
  children,
}: {
  title: string;
  description?: string | undefined;
  children: ReactNode;
}): ReactElement {
  const id = useId();
  return (
    <section aria-labelledby={id} className="rounded-xl border border-border bg-surface p-4">
      <h2 id={id} className="text-lg font-semibold">
        {title}
      </h2>
      {description ? <p className="mt-1 text-sm text-text-muted">{description}</p> : null}
      <div className="mt-3">{children}</div>
    </section>
  );
}

export const inputClass =
  "block min-h-11 w-full rounded-lg border border-border bg-surface px-3 disabled:opacity-70";
export const primaryButton =
  "min-h-11 rounded-lg bg-accent px-4 font-semibold text-accent-contrast disabled:opacity-60";
export const secondaryButton =
  "min-h-11 rounded-lg border border-border px-4 font-medium hover:bg-surface-muted disabled:opacity-60";
export const dangerButton =
  "min-h-11 rounded-lg border border-danger/50 px-4 font-medium text-danger hover:bg-surface-muted disabled:opacity-60";

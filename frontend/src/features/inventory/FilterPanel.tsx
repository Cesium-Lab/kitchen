import { useId, useState, type ReactElement } from "react";

export type FilterOption = { value: string; label: string };
export type FilterSection = {
  id: string;
  title: string;
  options: FilterOption[];
  selected: string[];
  onToggle: (value: string) => void;
};

function Section({ section }: { section: FilterSection }): ReactElement {
  // Sections with an active choice start open, like the rest stay tucked away.
  const [open, setOpen] = useState(section.selected.length > 0);
  const bodyId = useId();
  // React Router applies URL changes as a deferred update, so a controlled checkbox
  // would flicker back for a moment after a click. Show the click immediately, and
  // fall back to the URL's selection as soon as it changes.
  const basis = section.selected.join("|");
  const [optimistic, setOptimistic] = useState<{ basis: string; values: string[] } | null>(null);
  const shown = optimistic?.basis === basis ? optimistic.values : section.selected;
  const toggle = (value: string): void => {
    setOptimistic({
      basis,
      values: shown.includes(value) ? shown.filter((v) => v !== value) : [...shown, value],
    });
    section.onToggle(value);
  };
  const count = shown.length;
  return (
    <div className="border-b border-border last:border-b-0">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={bodyId}
        aria-label={count > 0 ? `${section.title} (${String(count)})` : section.title}
        onClick={() => {
          setOpen((v) => !v);
        }}
        className="flex min-h-11 w-full items-center justify-between gap-2 bg-surface-muted px-3 text-left font-medium hover:brightness-95"
      >
        <span>
          {section.title}
          {count > 0 ? (
            <span className="text-sm text-text-muted">{` (${String(count)})`}</span>
          ) : null}
        </span>
        <span aria-hidden="true" className="text-text-muted">
          {open ? "▾" : "▸"}
        </span>
      </button>
      <fieldset id={bodyId} hidden={!open} className="bg-surface px-3 py-2">
        <legend className="sr-only">{section.title}</legend>
        {section.options.length === 0 ? (
          <p className="py-1 text-sm text-text-muted">Nothing to filter by yet.</p>
        ) : (
          section.options.map((option) => (
            <label key={option.value} className="flex min-h-9 items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={shown.includes(option.value)}
                onChange={() => {
                  toggle(option.value);
                }}
                className="size-4 accent-[var(--cs-accent)]"
              />
              {option.label}
            </label>
          ))
        )}
      </fieldset>
    </div>
  );
}

/** Collapsible checkbox groups (multi-select within each group). */
export function FilterPanel({
  sections,
  onClearAll,
}: {
  sections: FilterSection[];
  onClearAll: () => void;
}): ReactElement {
  const active = sections.reduce((n, s) => n + s.selected.length, 0);
  return (
    <section aria-label="Filter results" className="rounded-xl border border-border bg-surface">
      <div className="flex items-center justify-between px-3 py-2">
        <h2 className="font-semibold">Filter results</h2>
        {active > 0 ? (
          <button
            type="button"
            onClick={onClearAll}
            className="min-h-9 text-sm font-medium text-accent underline"
          >
            Clear all ({active})
          </button>
        ) : null}
      </div>
      <div className="overflow-hidden rounded-b-xl border-t border-border">
        {sections.map((s) => (
          <Section key={s.id} section={s} />
        ))}
      </div>
    </section>
  );
}

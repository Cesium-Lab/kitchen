import { useId, useState, type ReactElement, type ReactNode } from "react";

const STORE_KEY = "kitchen-collapsed-sections";

function readCollapsed(): string[] {
  try {
    const raw = localStorage.getItem(STORE_KEY);
    const value: unknown = raw ? JSON.parse(raw) : [];
    return Array.isArray(value) ? value.filter((v): v is string => typeof v === "string") : [];
  } catch {
    return [];
  }
}

function writeCollapsed(ids: string[]): void {
  try {
    localStorage.setItem(STORE_KEY, JSON.stringify(ids));
  } catch {
    // Private mode or blocked storage: the section still toggles, it just isn't remembered.
  }
}

/** A Section whose header collapses it. The choice is remembered on this device. */
export function CollapsibleSection({
  id,
  title,
  description,
  children,
}: {
  id: string;
  title: string;
  description?: string | undefined;
  children: ReactNode;
}): ReactElement {
  const bodyId = useId();
  const [open, setOpen] = useState(() => !readCollapsed().includes(id));
  const toggle = (): void => {
    const next = !open;
    setOpen(next);
    const others = readCollapsed().filter((x) => x !== id);
    writeCollapsed(next ? others : [...others, id]);
  };
  return (
    <section
      id={id}
      aria-label={title}
      className="scroll-mt-20 rounded-xl border border-border bg-surface p-4"
    >
      <h2 className="text-lg font-semibold">
        <button
          type="button"
          aria-expanded={open}
          aria-controls={bodyId}
          onClick={toggle}
          className="-m-1 flex min-h-11 w-full items-center gap-2 rounded-lg p-1 text-left hover:bg-surface-muted"
        >
          <span
            aria-hidden="true"
            className={`text-sm transition-transform ${open ? "rotate-90" : ""}`}
          >
            ▶
          </span>
          <span className="flex-1">{title}</span>
        </button>
      </h2>
      <div id={bodyId} hidden={!open}>
        {description ? <p className="mt-1 text-sm text-text-muted">{description}</p> : null}
        <div className="mt-3">{children}</div>
      </div>
    </section>
  );
}

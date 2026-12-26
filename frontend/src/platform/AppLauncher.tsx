import { useEffect, useId, useRef, useState, type ReactElement } from "react";

import { safeLinkUrl } from "./catalog";
import { Icon } from "./icons";
import type { CesiumApp } from "./types";

type Props = { apps: CesiumApp[]; currentAppId: string };

/** Disclosure popover of app links. Escape/outside click close it; focus returns to the button. */
export function AppLauncher({ apps, currentAppId }: Props): ReactElement {
  const [open, setOpen] = useState(false);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const panelId = useId();

  useEffect(() => {
    if (!open) return;
    panelRef.current?.querySelector<HTMLElement>("a")?.focus();

    const onKey = (event: KeyboardEvent): void => {
      if (event.key === "Escape") {
        setOpen(false);
        buttonRef.current?.focus();
      }
    };
    const onPointer = (event: PointerEvent): void => {
      const target = event.target as Node;
      if (!panelRef.current?.contains(target) && !buttonRef.current?.contains(target)) {
        setOpen(false);
      }
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointer);
    };
  }, [open]);

  return (
    <div className="relative">
      <button
        ref={buttonRef}
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        aria-label="Cesium apps"
        onClick={() => {
          setOpen((v) => !v);
        }}
        className="flex size-11 items-center justify-center rounded-lg text-text-muted hover:bg-surface-muted hover:text-text"
      >
        <Icon name="grid" />
      </button>
      <div
        ref={panelRef}
        id={panelId}
        hidden={!open}
        className="absolute right-0 z-30 mt-2 w-64 rounded-xl border border-border bg-surface p-2 shadow-lg"
      >
        <p className="px-2 pb-1 pt-1 text-xs font-medium uppercase tracking-wide text-text-muted">
          Apps
        </p>
        <ul>
          {apps.map((app) => {
            const href = safeLinkUrl(app.url);
            if (href === null) return null;
            const current = app.id === currentAppId;
            return (
              <li key={app.id}>
                <a
                  href={href}
                  aria-current={current ? "page" : undefined}
                  onClick={() => {
                    setOpen(false);
                  }}
                  className="flex min-h-11 items-center gap-3 rounded-lg px-2 py-2 hover:bg-surface-muted aria-[current=page]:font-semibold"
                >
                  <Icon name={app.icon} className="shrink-0 text-accent" />
                  <span className="min-w-0">
                    <span className="block truncate">{app.name}</span>
                    {app.description ? (
                      <span className="block truncate text-xs text-text-muted">
                        {app.description}
                      </span>
                    ) : null}
                  </span>
                </a>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}

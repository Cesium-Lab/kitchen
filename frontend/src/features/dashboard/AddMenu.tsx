import { useEffect, useId, useRef, useState, type ReactElement } from "react";
import { Link } from "react-router";

import { primaryButton } from "../../components/Section";

const ACTIONS: { to: string; label: string }[] = [
  { to: "/inventory/scan", label: "Scan groceries" },
  { to: "/inventory/new", label: "Add groceries" },
  { to: "/leftovers/new", label: "Add a leftover" },
  { to: "/food-finds", label: "Food find" },
];

/** One "+ Add" button with the quick actions in a small menu (owner choice). */
export function AddMenu(): ReactElement {
  const [open, setOpen] = useState(false);
  const menuId = useId();
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent): void => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent): void => {
      if (e.key === "Escape") {
        setOpen(false);
        button.current?.focus();
      }
    };
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={root} className="relative">
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-controls={menuId}
        onClick={() => {
          setOpen((v) => !v);
        }}
        className={primaryButton}
      >
        + Add
      </button>
      {open ? (
        <ul
          id={menuId}
          aria-label="Add"
          className="absolute right-0 z-30 mt-1 w-56 rounded-xl border border-border bg-surface p-1 shadow-lg"
        >
          {ACTIONS.map((a) => (
            <li key={a.to}>
              <Link
                to={a.to}
                className="flex min-h-11 items-center rounded-lg px-3 font-medium hover:bg-surface-muted"
              >
                {a.label}
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

import { useState, type SubmitEvent, type ReactElement, type ReactNode } from "react";

import { ErrorText } from "../../components/ErrorText";
import { dangerButton, inputClass, primaryButton, secondaryButton } from "../../components/Section";

type Props = {
  name: string;
  detail?: ReactNode;
  onRename: (name: string) => Promise<unknown>;
  onArchive: () => Promise<unknown>;
};

/** One catalog entry: rename inline, archive behind an explicit confirmation. */
export function EditableRow({ name, detail, onRename, onArchive }: Props): ReactElement {
  const [mode, setMode] = useState<"view" | "rename" | "confirm-archive">("view");
  const [draft, setDraft] = useState(name);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const run = async (action: () => Promise<unknown>): Promise<void> => {
    setBusy(true);
    setError(null);
    try {
      await action();
      setMode("view");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  const submitRename = (event: SubmitEvent<HTMLFormElement>): void => {
    event.preventDefault();
    const trimmed = draft.trim();
    if (!trimmed || trimmed === name) {
      setMode("view");
      return;
    }
    void run(() => onRename(trimmed));
  };

  return (
    <li className="border-b border-border py-3 last:border-b-0">
      {mode === "rename" ? (
        <form onSubmit={submitRename} className="flex flex-wrap items-end gap-2">
          <label className="min-w-0 flex-1">
            <span className="sr-only">New name for {name}</span>
            <input
              value={draft}
              maxLength={80}
              autoFocus
              onChange={(e) => {
                setDraft(e.target.value);
              }}
              className={inputClass}
            />
          </label>
          <button type="submit" disabled={busy} className={primaryButton}>
            Save
          </button>
          <button
            type="button"
            onClick={() => {
              setDraft(name);
              setMode("view");
            }}
            className={secondaryButton}
          >
            Cancel
          </button>
        </form>
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          <div className="min-w-0 flex-1">
            <span className="font-medium">{name}</span>
            {detail ? <span className="ml-2 text-sm text-text-muted">{detail}</span> : null}
          </div>
          {mode === "confirm-archive" ? (
            <>
              <span className="text-sm">Archive {name}?</span>
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(onArchive)}
                className={dangerButton}
              >
                Archive
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode("view");
                }}
                className={secondaryButton}
              >
                Keep
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                aria-label={`Rename ${name}`}
                onClick={() => {
                  setDraft(name);
                  setMode("rename");
                }}
                className={secondaryButton}
              >
                Rename
              </button>
              <button
                type="button"
                aria-label={`Archive ${name}`}
                onClick={() => {
                  setMode("confirm-archive");
                }}
                className={secondaryButton}
              >
                Archive
              </button>
            </>
          )}
        </div>
      )}
      <ErrorText error={error} />
    </li>
  );
}

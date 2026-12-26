import { useEffect, useMemo, useState, type ReactElement, type SubmitEvent } from "react";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { inputClass, primaryButton, secondaryButton, Section } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import {
  uploadFindImage,
  useArchiveFind,
  useCreateFind,
  useFoodFinds,
  useUpdateFind,
  type FoodFind,
} from "./api";
import { toLocalInput } from "./dates";
import { FindLine } from "./FindLine";
import { FindPhotos } from "./FindPhotos";
import { ACCEPTED_TYPES, prepareForUpload } from "./photo";

function FindItem({ find, upcoming }: { find: FoodFind; upcoming: boolean }): ReactElement {
  const { householdId } = useHousehold();
  const update = useUpdateFind(householdId);
  const archive = useArchiveFind(householdId);
  return (
    <li className="flex flex-wrap items-center gap-2 border-b border-border py-2 last:border-b-0">
      <span className="min-w-0 flex-1">
        <FindLine find={find} />
        {!upcoming && find.status !== "upcoming" ? (
          <span className="ml-2 text-sm text-text-muted">({find.status})</span>
        ) : null}
        {find.notes ? <span className="block text-sm text-text-muted">{find.notes}</span> : null}
        <FindPhotos find={find} editable />
      </span>
      {upcoming ? (
        <>
          <button
            type="button"
            onClick={() => {
              update.mutate({ id: find.id, body: { status: "attended" } });
            }}
            className={secondaryButton}
          >
            Went
          </button>
          <button
            type="button"
            onClick={() => {
              update.mutate({ id: find.id, body: { status: "dismissed" } });
            }}
            className={secondaryButton}
          >
            Skip
          </button>
        </>
      ) : (
        <button
          type="button"
          onClick={() => {
            archive.mutate(find.id);
          }}
          className={secondaryButton}
        >
          Remove
        </button>
      )}
    </li>
  );
}

export function FoodFindsPage(): ReactElement {
  const { householdId } = useHousehold();
  const upcoming = useFoodFinds(householdId, "upcoming");
  const recent = useFoodFinds(householdId, "recent");
  const create = useCreateFind(householdId);
  const [title, setTitle] = useState("");
  const [where, setWhere] = useState("");
  const [starts, setStarts] = useState(() => toLocalInput(new Date()));
  const [ends, setEnds] = useState("");
  const [notes, setNotes] = useState("");
  const [photo, setPhoto] = useState<File | null>(null);

  const [photoError, setPhotoError] = useState<unknown>(null);
  const [uploading, setUploading] = useState(false);
  const [fileInputKey, setFileInputKey] = useState(0); // remount to clear the picker

  // Local preview of the picked photo; the object URL is released when it changes.
  const preview = useMemo(() => (photo ? URL.createObjectURL(photo) : null), [photo]);
  useEffect(
    () => () => {
      if (preview) URL.revokeObjectURL(preview);
    },
    [preview],
  );

  const afterCreate = async (created: FoodFind): Promise<void> => {
    if (photo) {
      setUploading(true);
      try {
        await uploadFindImage(householdId, created.id, await prepareForUpload(photo));
      } catch (err) {
        setPhotoError(err); // the find itself was saved; the photo can be re-added
      } finally {
        setUploading(false);
      }
    }
    setTitle("");
    setWhere("");
    setEnds("");
    setNotes("");
    setPhoto(null);
    setFileInputKey((k) => k + 1);
    await Promise.all([upcoming.refetch(), recent.refetch()]);
  };

  const onSubmit = (e: SubmitEvent<HTMLFormElement>): void => {
    e.preventDefault();
    if (!title.trim() || !where.trim() || !starts) return;
    setPhotoError(null);
    create.mutate(
      {
        title: title.trim(),
        location_text: where.trim(),
        starts_at: new Date(starts).toISOString(),
        ends_at: ends ? new Date(ends).toISOString() : null,
        notes: notes.trim() || null,
      },
      {
        onSuccess: (created) => {
          void afterCreate(created);
        },
      },
    );
  };

  return (
    <>
      <PageHeader title="Food finds" />
      <div className="space-y-4">
        <Section title="Quick add" description="Free food on campus: what, where, when.">
          <form onSubmit={onSubmit} className="grid gap-2 sm:grid-cols-2">
            <label className="block">
              <span className="text-sm font-medium">What</span>
              <input
                value={title}
                maxLength={120}
                placeholder="e.g. Pizza after the talk"
                onChange={(e) => {
                  setTitle(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
            <label className="block">
              <span className="text-sm font-medium">Where</span>
              <input
                value={where}
                maxLength={200}
                placeholder="e.g. Gates lobby"
                onChange={(e) => {
                  setWhere(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
            <label className="block">
              <span className="text-sm font-medium">When</span>
              <input
                type="datetime-local"
                value={starts}
                onChange={(e) => {
                  setStarts(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
            <div>
              <label className="block">
                <span className="text-sm font-medium">Photo (optional)</span>
                <input
                  key={fileInputKey}
                  type="file"
                  accept={ACCEPTED_TYPES}
                  aria-describedby="find-photo-help"
                  onChange={(e) => {
                    setPhoto(e.target.files?.[0] ?? null);
                  }}
                  className="mt-1 block min-h-11 w-full cursor-pointer rounded-lg border border-border bg-bg px-2 py-1.5 text-sm file:mr-3 file:min-h-8 file:cursor-pointer file:rounded-md file:border file:border-border file:bg-surface file:px-3 file:font-medium file:text-text hover:file:bg-surface-muted"
                />
              </label>
              <p id="find-photo-help" className="mt-1 text-xs text-text-muted">
                Anyone signed in to Kitchen can view this photo. Location data is removed.
              </p>
              {preview ? (
                <img
                  src={preview}
                  alt="Selected photo preview"
                  className="mt-2 size-24 rounded-lg border border-border object-cover"
                />
              ) : null}
            </div>
            <details className="rounded-lg border border-border p-2 sm:col-span-2">
              <summary className="min-h-11 cursor-pointer py-2 font-medium">
                More details (optional)
              </summary>
              <div className="grid gap-2 pt-2 sm:grid-cols-2">
                <label className="block">
                  <span className="text-sm font-medium">Ends</span>
                  <input
                    type="datetime-local"
                    value={ends}
                    onChange={(e) => {
                      setEnds(e.target.value);
                    }}
                    className={`${inputClass} mt-1`}
                  />
                </label>
                <label className="block">
                  <span className="text-sm font-medium">Notes</span>
                  <input
                    value={notes}
                    maxLength={2000}
                    placeholder="e.g. vegetarian options, bring a container"
                    onChange={(e) => {
                      setNotes(e.target.value);
                    }}
                    className={`${inputClass} mt-1`}
                  />
                </label>
              </div>
            </details>
            <div>
              <button
                type="submit"
                disabled={create.isPending || uploading || !title.trim() || !where.trim()}
                className={primaryButton}
              >
                {uploading ? "Uploading photo…" : "Save find"}
              </button>
            </div>
          </form>
          <ErrorText error={create.error ?? photoError} />
        </Section>
        <Section title="Coming up">
          {upcoming.data?.length === 0 ? (
            <p className="text-text-muted">Nothing coming up.</p>
          ) : null}
          <ul aria-label="Upcoming food finds">
            {upcoming.data?.map((f) => (
              <FindItem key={f.id} find={f} upcoming />
            ))}
          </ul>
        </Section>
        <Section title="Recent">
          {recent.data?.length === 0 ? <p className="text-text-muted">No recent finds.</p> : null}
          <ul aria-label="Recent food finds">
            {recent.data?.map((f) => (
              <FindItem key={f.id} find={f} upcoming={false} />
            ))}
          </ul>
        </Section>
      </div>
    </>
  );
}

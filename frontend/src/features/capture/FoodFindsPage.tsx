import { useState, type ReactElement, type SubmitEvent } from "react";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { inputClass, primaryButton, secondaryButton, Section } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useArchiveFind, useCreateFind, useFoodFinds, useUpdateFind, type FoodFind } from "./api";
import { toLocalInput } from "./dates";
import { FindLine } from "./FindLine";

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

  const onSubmit = (e: SubmitEvent<HTMLFormElement>): void => {
    e.preventDefault();
    if (!title.trim() || !where.trim() || !starts) return;
    create.mutate(
      {
        title: title.trim(),
        location_text: where.trim(),
        starts_at: new Date(starts).toISOString(),
        ends_at: ends ? new Date(ends).toISOString() : null,
      },
      {
        onSuccess: () => {
          setTitle("");
          setWhere("");
          setEnds("");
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
              <span className="text-sm font-medium">Starts</span>
              <input
                type="datetime-local"
                value={starts}
                onChange={(e) => {
                  setStarts(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
            <label className="block">
              <span className="text-sm font-medium">Ends (optional)</span>
              <input
                type="datetime-local"
                value={ends}
                onChange={(e) => {
                  setEnds(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
            <div>
              <button
                type="submit"
                disabled={create.isPending || !title.trim() || !where.trim()}
                className={primaryButton}
              >
                Save find
              </button>
            </div>
          </form>
          <ErrorText error={create.error} />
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

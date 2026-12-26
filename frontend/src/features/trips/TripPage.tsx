import { useState, type ReactElement, type SubmitEvent } from "react";
import { Link, useParams, useSearchParams } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { inputClass, primaryButton, secondaryButton, Section } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { ACCEPTED_TYPES, prepareForUpload } from "../capture/photo";
import { formatAmount } from "../inventory/format";
import {
  RECEIPT_MAX_EDGE,
  useDeleteReceipt,
  useTrip,
  useUpdateTrip,
  useUploadReceipt,
  type Trip,
} from "./api";
import { totalText, tripDate } from "./format";

const MAX_PHOTOS = 6;

function localDay(iso: string): string {
  const d = new Date(iso);
  const pad = (n: number): string => String(n).padStart(2, "0");
  return `${String(d.getFullYear())}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function EditTrip({ trip, onDone }: { trip: Trip; onDone: () => void }): ReactElement {
  const { householdId } = useHousehold();
  const update = useUpdateTrip(householdId);
  const [merchant, setMerchant] = useState(trip.merchant ?? "");
  const [day, setDay] = useState(localDay(trip.occurred_at));
  const today = localDay(new Date().toISOString());
  const submit = (event: SubmitEvent<HTMLFormElement>): void => {
    event.preventDefault();
    const [y, m, d] = day.split("-").map(Number);
    const changedDay = day !== localDay(trip.occurred_at);
    update.mutate(
      {
        id: trip.id,
        body: {
          merchant: merchant.trim() || null,
          // Keep the original time of day; noon for a new date avoids time-zone edges.
          ...(changedDay
            ? { occurred_at: new Date(y ?? 1970, (m ?? 1) - 1, d ?? 1, 12).toISOString() }
            : {}),
        },
      },
      { onSuccess: onDone },
    );
  };
  return (
    <form onSubmit={submit} noValidate className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block">
          <span className="text-sm font-medium">Store</span>
          <input
            maxLength={120}
            value={merchant}
            onChange={(e) => {
              setMerchant(e.target.value);
            }}
            className={`${inputClass} mt-1`}
          />
        </label>
        <label className="block">
          <span className="text-sm font-medium">Date</span>
          <input
            type="date"
            max={today}
            value={day}
            onChange={(e) => {
              setDay(e.target.value);
            }}
            className={`${inputClass} mt-1`}
          />
        </label>
      </div>
      <ErrorText error={update.error} />
      <div className="flex gap-2">
        <button type="submit" disabled={update.isPending || !day} className={primaryButton}>
          Save
        </button>
        <button type="button" onClick={onDone} className={secondaryButton}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function ReceiptPhotos({ trip }: { trip: Trip }): ReactElement {
  const { householdId } = useHousehold();
  const upload = useUploadReceipt(householdId);
  const remove = useDeleteReceipt(householdId);
  const [busy, setBusy] = useState(false);
  const full = trip.images.length >= MAX_PHOTOS;
  return (
    <Section
      title="Receipt photos"
      description="Only people in your household can see these. Prices aren't read from them."
    >
      {trip.images.length ? (
        <ul
          aria-label="Receipt photos"
          className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4"
        >
          {trip.images.map((image, index) => (
            <li key={image.id} className="space-y-1">
              <a href={image.url} target="_blank" rel="noopener noreferrer" className="block">
                <img
                  src={image.url}
                  alt={`Receipt photo ${String(index + 1)}`}
                  loading="lazy"
                  className="h-48 w-full rounded-lg border border-border bg-bg object-cover object-top"
                />
              </a>
              <button
                type="button"
                disabled={remove.isPending}
                aria-label={`Remove receipt photo ${String(index + 1)}`}
                onClick={() => {
                  remove.mutate({ tripId: trip.id, imageId: image.id });
                }}
                className={secondaryButton}
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-text-muted">No receipt photos yet.</p>
      )}
      {full ? (
        <p className="mt-2 text-sm text-text-muted">That's the maximum of {MAX_PHOTOS} photos.</p>
      ) : (
        <label className="mt-3 inline-flex min-h-11 cursor-pointer items-center rounded-lg border border-border px-4 font-medium hover:bg-surface-muted">
          {busy || upload.isPending ? "Uploading…" : "Add a receipt photo"}
          <input
            type="file"
            accept={ACCEPTED_TYPES}
            className="sr-only"
            disabled={busy || upload.isPending}
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (!file) return;
              setBusy(true);
              void prepareForUpload(file, RECEIPT_MAX_EDGE)
                .then((photo) => upload.mutateAsync({ tripId: trip.id, photo }))
                .catch(() => undefined) // shown by ErrorText
                .finally(() => {
                  setBusy(false);
                });
            }}
          />
        </label>
      )}
      <ErrorText error={upload.error ?? remove.error} />
    </Section>
  );
}

export function TripPage(): ReactElement {
  const { tripId = "" } = useParams();
  const { householdId } = useHousehold();
  const trip = useTrip(householdId, tripId);
  const [params] = useSearchParams();
  const [editing, setEditing] = useState(false);
  if (trip.isPending) return <p role="status">Loading…</p>;
  if (trip.isError) return <ErrorText error={trip.error} />;
  const t = trip.data;
  return (
    <>
      <PageHeader title={t.merchant ?? "Shopping trip"}>
        <Link to="/shopping/trips" className={`${secondaryButton} inline-flex items-center`}>
          All trips
        </Link>
      </PageHeader>
      <div className="space-y-4">
        {params.get("photo") === "failed" ? (
          <p role="alert" className="rounded-lg border border-warning/50 p-3">
            Checked out. The receipt photo couldn't be saved; add it again below.
          </p>
        ) : null}
        <Section title="Trip">
          {editing ? (
            <EditTrip
              key={t.updated_at}
              trip={t}
              onDone={() => {
                setEditing(false);
              }}
            />
          ) : (
            <>
              <p>
                {tripDate(t)}
                {t.merchant ? ` · ${t.merchant}` : " · no store recorded"}
              </p>
              <p className="text-sm text-text-muted">
                {totalText(t)} · checked out by {t.actor_display_name}
              </p>
              <button
                type="button"
                onClick={() => {
                  setEditing(true);
                }}
                className={`${secondaryButton} mt-2`}
              >
                Edit store or date
              </button>
            </>
          )}
        </Section>
        <ReceiptPhotos trip={t} />
        <Section title="Items">
          <ul aria-label="Items" className="divide-y divide-border">
            {t.lines.map((line) => (
              <li key={line.id} className="flex flex-wrap items-baseline gap-2 py-2">
                <span className="min-w-0 flex-1">
                  {line.product_id ? (
                    <Link
                      to={`/inventory/products/${line.product_id}`}
                      className="font-medium underline-offset-2 hover:underline"
                    >
                      {line.label}
                    </Link>
                  ) : (
                    <span className="font-medium">{line.label}</span>
                  )}
                  <span className="text-sm text-text-muted">
                    {line.quantity && line.unit
                      ? ` · ${formatAmount(line.quantity, line.unit)}`
                      : ""}
                    {line.stocked ? "" : " · not tracked in inventory"}
                  </span>
                </span>
                <span className="text-sm">
                  {line.recorded_total
                    ? `${line.recorded_total} ${line.currency ?? ""}`
                    : "no price"}
                </span>
              </li>
            ))}
          </ul>
        </Section>
      </div>
    </>
  );
}

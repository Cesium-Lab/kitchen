import type { ReactElement } from "react";
import { Link } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { secondaryButton, Section } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useDashboard, type Reminder } from "../capture/api";
import { addDays } from "../capture/dates";
import { FindLine } from "../capture/FindLine";
import { FindPhotos } from "../capture/FindPhotos";
import { useConsume, useDiscard, useUpdateBatch } from "../inventory/api";
import { EXPIRY_TONE, expiryLabel, formatQuantity } from "../inventory/format";
import { MakeSomethingNow, UseSomethingUp } from "../recipes/HomeMenus";
import { LowStockRow } from "../shopping/LowStockRow";
import { SystemStatus } from "./SystemStatus";

function ReminderRow({ reminder, today }: { reminder: Reminder; today: string }): ReactElement {
  const { householdId } = useHousehold();
  const consume = useConsume(householdId);
  const discard = useDiscard(householdId);
  const update = useUpdateBatch(householdId);
  const { batch } = reminder;
  const whole =
    batch.quantity_mode === "unknown" ? { close_unknown: true } : { all_remaining: true };
  const busy = consume.isPending || discard.isPending || update.isPending;
  return (
    <li className="flex flex-wrap items-center gap-2 border-b border-border py-2 last:border-b-0">
      <span className="min-w-0 flex-1">
        <Link
          to={`/inventory/products/${reminder.product_id}`}
          className="font-semibold underline-offset-2 hover:underline"
        >
          {reminder.product_name}
        </Link>
        <span className="text-sm text-text-muted"> · {reminder.location_name}</span>
      </span>
      <button
        type="button"
        disabled={busy}
        onClick={() => {
          consume.mutate({
            batchId: batch.id,
            body: { expected_version: batch.version, ...whole },
          });
        }}
        className={secondaryButton}
      >
        Used it
      </button>
      <button
        type="button"
        disabled={busy}
        onClick={() => {
          update.mutate({
            batchId: batch.id,
            body: { expected_version: batch.version, remind_on: addDays(today, 1) },
          });
        }}
        className={secondaryButton}
      >
        Snooze a day
      </button>
      <button
        type="button"
        disabled={busy}
        onClick={() => {
          discard.mutate({
            batchId: batch.id,
            body: { expected_version: batch.version, ...whole, reason: "Leftover not eaten" },
          });
        }}
        className={secondaryButton}
      >
        Discard
      </button>
      <ErrorText error={consume.error ?? discard.error ?? update.error} />
    </li>
  );
}

const QUICK_ACTIONS: { to: string; label: string }[] = [
  { to: "/inventory/scan", label: "Scan groceries" },
  { to: "/inventory/new", label: "Add groceries" },
  { to: "/leftovers/new", label: "Add a leftover" },
  { to: "/food-finds", label: "Food finds" },
];

export function DashboardPage(): ReactElement {
  const { householdId } = useHousehold();
  const dashboard = useDashboard(householdId);
  const d = dashboard.data;
  return (
    <>
      <PageHeader title="Home" />
      <div className="space-y-4">
        <nav aria-label="Quick actions" className="flex flex-wrap gap-2">
          {QUICK_ACTIONS.map((a) => (
            <Link key={a.to} to={a.to} className={`${secondaryButton} inline-flex items-center`}>
              {a.label}
            </Link>
          ))}
        </nav>
        {dashboard.isPending ? <p role="status">Loading…</p> : null}
        <ErrorText error={dashboard.error} />
        {d ? (
          <>
            <MakeSomethingNow householdId={householdId} />
            <UseSomethingUp
              householdId={householdId}
              suggested={[
                ...new Map(
                  [
                    ...d.reminders_due.map((r) => [r.product_id, r.product_name] as const),
                    ...d.expiring_soon.map((e) => [e.product_id, e.product_name] as const),
                  ].map(([id, name]) => [id, { id, name }]),
                ).values(),
              ]}
            />
            {d.reminders_due_count > 0 ? (
              <Section title={`Leftover reminders (${String(d.reminders_due_count)})`}>
                <ul aria-label="Leftover reminders">
                  {d.reminders_due.map((r) => (
                    <ReminderRow key={r.batch.id} reminder={r} today={d.today} />
                  ))}
                </ul>
              </Section>
            ) : null}
            {d.food_finds_today.length > 0 ? (
              <Section title="Free food today">
                <ul aria-label="Food finds today" className="space-y-1">
                  {d.food_finds_today.map((f) => (
                    <li key={f.id}>
                      <FindLine find={f} />
                      <FindPhotos find={f} editable={false} />
                    </li>
                  ))}
                </ul>
              </Section>
            ) : null}
            {d.low_stock_count > 0 ? (
              <Section title={`Running low (${String(d.low_stock_count)})`}>
                <ul aria-label="Running low" className="space-y-2">
                  {d.low_stock.map((item) => (
                    <LowStockRow key={item.product_id} householdId={householdId} item={item} />
                  ))}
                </ul>
                <Link
                  to="/shopping"
                  className="mt-2 inline-block font-medium text-accent underline"
                >
                  Open the shopping list
                </Link>
              </Section>
            ) : null}
            <Section title="Use soon">
              {d.expiring_soon.length === 0 ? (
                <p className="text-text-muted">Nothing is close to its date.</p>
              ) : null}
              <ul
                aria-label="Use soon"
                className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4"
              >
                {d.expiring_soon.map((e) => (
                  <li key={e.batch.id}>
                    <Link
                      to={`/inventory/products/${e.product_id}`}
                      className="block h-full rounded-lg border border-border bg-bg p-2 text-sm hover:bg-surface-muted"
                    >
                      <span className="block truncate font-medium">{e.product_name}</span>
                      <span className="block text-text-muted">
                        {formatQuantity(
                          e.batch.quantity_remaining,
                          e.batch.unit,
                          e.batch.quantity_estimated,
                        )}
                      </span>
                      <span className={`block ${EXPIRY_TONE[e.batch.expiry_bucket]}`}>
                        {expiryLabel(
                          e.batch.expiry_bucket,
                          e.batch.days_until_expiry,
                          e.batch.expires_on,
                        )}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </Section>
            <Section title="In stock">
              <p>
                {d.products_in_stock} products in {d.active_packages} packages
                {d.unknown_amount_packages
                  ? ` (${String(d.unknown_amount_packages)} without an amount)`
                  : ""}
                .{" "}
                <Link to="/inventory" className="font-medium text-accent underline">
                  See inventory
                </Link>
              </p>
            </Section>
          </>
        ) : null}
        <SystemStatus />
      </div>
    </>
  );
}

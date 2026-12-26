import { useState, type SubmitEvent, type ReactElement } from "react";

import { ErrorText } from "../../components/ErrorText";
import { inputClass, primaryButton, Section } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useHouseholdSettings, useUpdateHousehold, type Household } from "./api";

function timezoneOptions(current: string): string[] {
  const zones = Intl.supportedValuesOf("timeZone");
  return zones.includes(current) ? zones : [current, ...zones];
}

function HouseholdForm({
  household,
  canEdit,
}: {
  household: Household;
  canEdit: boolean;
}): ReactElement {
  const { householdId } = useHousehold();
  const update = useUpdateHousehold(householdId);
  const [name, setName] = useState(household.name);
  const [timezone, setTimezone] = useState(household.timezone);
  const [warningDays, setWarningDays] = useState(String(household.expiry_warning_days));
  const [saved, setSaved] = useState(false);

  const onSubmit = (event: SubmitEvent<HTMLFormElement>): void => {
    event.preventDefault();
    setSaved(false);
    update.mutate(
      { name: name.trim(), timezone, expiry_warning_days: Number(warningDays) },
      {
        onSuccess: () => {
          setSaved(true);
        },
      },
    );
  };

  return (
    <form onSubmit={onSubmit}>
      <fieldset disabled={!canEdit || update.isPending} className="grid gap-4 sm:grid-cols-2">
        <label className="block sm:col-span-2">
          <span className="text-sm font-medium">Household name</span>
          <input
            value={name}
            required
            maxLength={80}
            onChange={(e) => {
              setName(e.target.value);
            }}
            className={`${inputClass} mt-1`}
          />
        </label>
        <label className="block">
          <span className="text-sm font-medium">Time zone</span>
          <select
            value={timezone}
            onChange={(e) => {
              setTimezone(e.target.value);
            }}
            className={`${inputClass} mt-1`}
          >
            {timezoneOptions(household.timezone).map((zone) => (
              <option key={zone} value={zone}>
                {zone}
              </option>
            ))}
          </select>
          <span className="mt-1 block text-xs text-text-muted">
            Expiry dates are counted in this time zone.
          </span>
        </label>
        <label className="block">
          <span className="text-sm font-medium">Warn about expiry (days ahead)</span>
          <input
            type="number"
            inputMode="numeric"
            min={0}
            max={60}
            required
            value={warningDays}
            onChange={(e) => {
              setWarningDays(e.target.value);
            }}
            className={`${inputClass} mt-1`}
          />
        </label>
      </fieldset>
      {canEdit ? (
        <div className="mt-4 flex items-center gap-3">
          <button type="submit" disabled={update.isPending} className={primaryButton}>
            {update.isPending ? "Saving…" : "Save household"}
          </button>
          {saved ? (
            <span role="status" className="text-sm text-accent">
              Saved
            </span>
          ) : null}
        </div>
      ) : (
        <p className="mt-3 text-sm text-text-muted">
          Only household owners can change these settings.
        </p>
      )}
      <ErrorText error={update.error} />
    </form>
  );
}

export function HouseholdSection(): ReactElement {
  const { householdId, isOwner } = useHousehold();
  const query = useHouseholdSettings(householdId);
  return (
    <Section title="Household">
      {query.isPending ? <p role="status">Loading…</p> : null}
      <ErrorText error={query.error} />
      {query.data ? (
        <HouseholdForm key={query.data.id} household={query.data} canEdit={isOwner} />
      ) : null}
    </Section>
  );
}

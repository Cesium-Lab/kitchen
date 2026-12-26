import { useState, type SubmitEvent, type ReactElement } from "react";

import { ErrorText } from "../../components/ErrorText";
import { inputClass, primaryButton, Section } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import {
  LOCATION_KINDS,
  useArchiveLocation,
  useCreateLocation,
  useLocations,
  useUpdateLocation,
  type LocationKind,
} from "./api";
import { EditableRow } from "./EditableRow";

const kindLabel = (kind: LocationKind): string =>
  LOCATION_KINDS.find((k) => k.value === kind)?.label ?? kind;

export function LocationsSection(): ReactElement {
  const { householdId } = useHousehold();
  const locations = useLocations(householdId);
  const create = useCreateLocation(householdId);
  const update = useUpdateLocation(householdId);
  const archive = useArchiveLocation(householdId);
  const [name, setName] = useState("");
  const [kind, setKind] = useState<LocationKind>("pantry");

  const onSubmit = (event: SubmitEvent<HTMLFormElement>): void => {
    event.preventDefault();
    create.mutate(
      { name: name.trim(), kind },
      {
        onSuccess: () => {
          setName("");
        },
      },
    );
  };

  return (
    <Section
      title="Storage locations"
      description="Where food is kept: fridge shelves, pantry, freezer."
    >
      {locations.isPending ? <p role="status">Loading…</p> : null}
      <ErrorText error={locations.error} />
      {locations.data?.length === 0 ? (
        <p className="text-text-muted">No locations yet. Add the places you store food.</p>
      ) : null}
      <ul aria-label="Locations">
        {locations.data?.map((location) => (
          <EditableRow
            key={location.id}
            name={location.name}
            detail={kindLabel(location.kind)}
            onRename={(newName) => update.mutateAsync({ id: location.id, name: newName })}
            onArchive={() => archive.mutateAsync(location.id)}
          />
        ))}
      </ul>
      <form onSubmit={onSubmit} className="mt-4 flex flex-wrap items-end gap-2">
        <label className="min-w-40 flex-1">
          <span className="text-sm font-medium">New location</span>
          <input
            value={name}
            required
            maxLength={80}
            placeholder="e.g. Fridge door"
            onChange={(e) => {
              setName(e.target.value);
            }}
            className={`${inputClass} mt-1`}
          />
        </label>
        <label>
          <span className="text-sm font-medium">Type</span>
          <select
            value={kind}
            onChange={(e) => {
              setKind(e.target.value as LocationKind);
            }}
            className={`${inputClass} mt-1`}
          >
            {LOCATION_KINDS.map((k) => (
              <option key={k.value} value={k.value}>
                {k.label}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" disabled={create.isPending || !name.trim()} className={primaryButton}>
          Add location
        </button>
      </form>
      <ErrorText error={create.error} />
    </Section>
  );
}

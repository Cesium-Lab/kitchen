import { useState, type SubmitEvent, type ReactElement } from "react";

import { ErrorText } from "../../components/ErrorText";
import { inputClass, primaryButton, Section } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { useArchiveCategory, useCategories, useCreateCategory, useUpdateCategory } from "./api";
import { EditableRow } from "./EditableRow";

export function CategoriesSection(): ReactElement {
  const { householdId } = useHousehold();
  const categories = useCategories(householdId);
  const create = useCreateCategory(householdId);
  const update = useUpdateCategory(householdId);
  const archive = useArchiveCategory(householdId);
  const [name, setName] = useState("");

  const onSubmit = (event: SubmitEvent<HTMLFormElement>): void => {
    event.preventDefault();
    create.mutate(
      { name: name.trim() },
      {
        onSuccess: () => {
          setName("");
        },
      },
    );
  };

  return (
    <Section title="Categories" description="Group products for filtering and waste reports.">
      {categories.isPending ? <p role="status">Loading…</p> : null}
      <ErrorText error={categories.error} />
      {categories.data?.length === 0 ? <p className="text-text-muted">No categories yet.</p> : null}
      <ul aria-label="Categories">
        {categories.data?.map((category) => (
          <EditableRow
            key={category.id}
            name={category.name}
            onRename={(newName) => update.mutateAsync({ id: category.id, name: newName })}
            onArchive={() => archive.mutateAsync(category.id)}
          />
        ))}
      </ul>
      <form onSubmit={onSubmit} className="mt-4 flex flex-wrap items-end gap-2">
        <label className="min-w-40 flex-1">
          <span className="text-sm font-medium">New category</span>
          <input
            value={name}
            required
            maxLength={80}
            placeholder="e.g. Dairy"
            onChange={(e) => {
              setName(e.target.value);
            }}
            className={`${inputClass} mt-1`}
          />
        </label>
        <button type="submit" disabled={create.isPending || !name.trim()} className={primaryButton}>
          Add category
        </button>
      </form>
      <ErrorText error={create.error} />
    </Section>
  );
}

import { useState, type ReactElement, type SubmitEvent } from "react";
import { useNavigate, useSearchParams } from "react-router";

import { ErrorText } from "../../components/ErrorText";
import { PageHeader } from "../../components/PageHeader";
import { inputClass, primaryButton, Section } from "../../components/Section";
import { useHousehold } from "../auth/householdContext";
import { isValidQuantity } from "../inventory/decimal";
import { UNIT_OPTIONS, type InputUnit } from "../inventory/format";
import { useLocations } from "../settings/api";
import { useAddLeftover, useReminders } from "./api";
import { addDays } from "./dates";

const AMOUNT_UNITS: InputUnit[] = [...UNIT_OPTIONS.each, ...UNIT_OPTIONS.g, ...UNIT_OPTIONS.ml].map(
  (u) => u.value,
);

export function LeftoverPage(): ReactElement {
  const { householdId } = useHousehold();
  const navigate = useNavigate();
  const locations = useLocations(householdId);
  const reminders = useReminders(householdId);
  const add = useAddLeftover(householdId);
  const [params] = useSearchParams();
  // From the post-cook review: the recipe title and the cook it came from (spec §3.6).
  const cookId = params.get("cook");
  const [name, setName] = useState(params.get("name") ?? "");
  const [measured, setMeasured] = useState(false);
  const [amount, setAmount] = useState("");
  const [unit, setUnit] = useState<InputUnit>("g");
  const [chosenLocation, setLocation] = useState("");
  const [useBy, setUseBy] = useState("");
  const [remind, setRemind] = useState<"none" | "1" | "3" | "custom">("1");
  const [customRemind, setCustomRemind] = useState("");
  const [error, setError] = useState<string | null>(null);

  const fridge = locations.data?.find((l) => l.kind === "fridge") ?? locations.data?.[0];
  const location = chosenLocation || (fridge?.id ?? "");
  const today = reminders.data?.today;

  const remindOn = (): string | null => {
    if (remind === "none" || !today) return null;
    if (remind === "custom") return customRemind || null;
    return addDays(today, Number(remind));
  };

  const onSubmit = (e: SubmitEvent<HTMLFormElement>): void => {
    e.preventDefault();
    setError(null);
    if (!name.trim()) {
      setError("What's the leftover called?");
      return;
    }
    if (measured && !isValidQuantity(amount)) {
      setError("Enter an amount greater than zero, or untick the amount.");
      return;
    }
    add.mutate(
      {
        name: name.trim(),
        location_id: location,
        expires_on: useBy || null,
        remind_on: remindOn(),
        ...(cookId ? { recipe_cook_id: cookId } : {}),
        ...(measured
          ? { quantity_mode: "measured", quantity: amount.trim(), unit }
          : { quantity_mode: "unknown" }),
      },
      {
        onSuccess: () => {
          void navigate("/");
        },
      },
    );
  };

  return (
    <>
      <PageHeader title="Add a leftover" />
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <Section title="Leftover">
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block sm:col-span-2">
              <span className="text-sm font-medium">What is it?</span>
              <input
                value={name}
                maxLength={120}
                placeholder="e.g. Chicken tinga"
                onChange={(e) => {
                  setName(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
            <label className="block">
              <span className="text-sm font-medium">Stored in</span>
              <select
                value={location}
                onChange={(e) => {
                  setLocation(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              >
                {locations.data?.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="text-sm font-medium">Use by (optional)</span>
              <input
                type="date"
                value={useBy}
                onChange={(e) => {
                  setUseBy(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
          </div>
          <label className="mt-3 flex min-h-11 items-center gap-2">
            <input
              type="checkbox"
              checked={measured}
              onChange={(e) => {
                setMeasured(e.target.checked);
              }}
            />
            Record roughly how much
          </label>
          {measured ? (
            <div className="flex flex-wrap items-end gap-2">
              <label className="w-28">
                <span className="text-sm font-medium">Amount</span>
                <input
                  inputMode="decimal"
                  value={amount}
                  onChange={(e) => {
                    setAmount(e.target.value);
                  }}
                  className={`${inputClass} mt-1`}
                />
              </label>
              <label>
                <span className="sr-only">Unit</span>
                <select
                  value={unit}
                  onChange={(e) => {
                    setUnit(e.target.value as InputUnit);
                  }}
                  className={inputClass}
                >
                  {AMOUNT_UNITS.map((u) => (
                    <option key={u} value={u}>
                      {u === "each" ? "portions" : u}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          ) : null}
        </Section>
        <Section
          title="Remind me"
          description="Shows on Home when it's due. A planning aid, not a food-safety check."
        >
          <fieldset className="flex flex-wrap gap-3">
            <legend className="sr-only">Reminder</legend>
            {(
              [
                ["none", "No reminder"],
                ["1", "Tomorrow"],
                ["3", "In 3 days"],
                ["custom", "Pick a date"],
              ] as const
            ).map(([value, label]) => (
              <label key={value} className="flex min-h-11 items-center gap-2">
                <input
                  type="radio"
                  name="remind"
                  checked={remind === value}
                  onChange={() => {
                    setRemind(value);
                  }}
                />
                {label}
              </label>
            ))}
          </fieldset>
          {remind === "custom" ? (
            <label className="mt-2 block max-w-48">
              <span className="text-sm font-medium">Reminder date</span>
              <input
                type="date"
                value={customRemind}
                onChange={(e) => {
                  setCustomRemind(e.target.value);
                }}
                className={`${inputClass} mt-1`}
              />
            </label>
          ) : null}
        </Section>
        {error ? (
          <p role="alert" className="text-danger">
            {error}
          </p>
        ) : null}
        <ErrorText error={add.error} />
        <button type="submit" disabled={add.isPending || !location} className={primaryButton}>
          {add.isPending ? "Saving…" : "Save leftover"}
        </button>
      </form>
    </>
  );
}

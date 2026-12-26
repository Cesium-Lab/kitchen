import type { ReactElement } from "react";

import { NotYetAvailable } from "../../components/NotYetAvailable";
import { PageHeader } from "../../components/PageHeader";
import { useTheme, type ThemePreference } from "../../platform";

const THEME_OPTIONS: { value: ThemePreference; label: string }[] = [
  { value: "system", label: "Match device" },
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
];

export function SettingsPage(): ReactElement {
  const [theme, setTheme] = useTheme();
  return (
    <>
      <PageHeader title="Settings" />
      <div className="space-y-4">
        <fieldset className="rounded-xl border border-border bg-surface p-4">
          <legend className="px-1 font-medium">Theme</legend>
          <div className="mt-1 flex flex-wrap gap-2">
            {THEME_OPTIONS.map((option) => (
              <label
                key={option.value}
                className="flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border border-border px-3 has-[:checked]:border-accent has-[:checked]:font-semibold"
              >
                <input
                  type="radio"
                  name="theme"
                  value={option.value}
                  checked={theme === option.value}
                  onChange={() => {
                    setTheme(option.value);
                  }}
                  className="accent-[var(--cs-accent)]"
                />
                {option.label}
              </label>
            ))}
          </div>
        </fieldset>
        <NotYetAvailable what="Household, location, category and profile settings" checkpoint={1} />
      </div>
    </>
  );
}

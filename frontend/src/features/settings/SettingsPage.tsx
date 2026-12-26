import type { ReactElement } from "react";

import { PageHeader } from "../../components/PageHeader";
import { Section } from "../../components/Section";
import { useTheme, type ThemePreference } from "../../platform";
import { SystemStatus } from "../dashboard/SystemStatus";
import { CategoriesSection } from "./CategoriesSection";
import { HouseholdSection } from "./HouseholdSection";
import { LocationsSection } from "./LocationsSection";
import { ProfileSection } from "./ProfileSection";
import { ThresholdsSection } from "./ThresholdsSection";

const THEME_OPTIONS: { value: ThemePreference; label: string }[] = [
  { value: "system", label: "Match device" },
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
];

function ThemeSection(): ReactElement {
  const [theme, setTheme] = useTheme();
  return (
    <Section title="Appearance">
      <fieldset>
        <legend className="sr-only">Theme</legend>
        <div className="flex flex-wrap gap-2">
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
    </Section>
  );
}

export function SettingsPage(): ReactElement {
  return (
    <>
      <PageHeader title="Settings" />
      <div className="space-y-4">
        <HouseholdSection />
        <LocationsSection />
        <CategoriesSection />
        <ThresholdsSection />
        <ProfileSection />
        <ThemeSection />
        <SystemStatus />
      </div>
    </>
  );
}

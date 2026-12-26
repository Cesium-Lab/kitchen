import type { ReactElement } from "react";
import { Outlet } from "react-router";

import { useHousehold } from "../features/auth/householdContext";
import { useReminders } from "../features/capture/api";
import { AppShell, DEFAULT_PLATFORM_CONFIG, type NavItem } from "../platform";
import { RequireAuth } from "./RequireAuth";

const SIDEBAR_EXTRA: NavItem[] = [{ to: "/food-finds", label: "Food finds", icon: "food" }];

const NAV_ITEMS: NavItem[] = [
  { to: "/", label: "Home", icon: "home", end: true },
  { to: "/inventory", label: "Inventory", icon: "inventory" },
  { to: "/shopping", label: "Shopping", icon: "shopping" },
  { to: "/recipes", label: "Recipes", icon: "recipes" },
  // Insights is hidden until analytics exist (after the MVP, D46); /insights still works.
];

/** Inside the household context: Home shows a count of due leftover reminders (D28). */
function ShellWithNav(): ReactElement {
  const { householdId } = useHousehold();
  const reminders = useReminders(householdId);
  const due = reminders.data?.due_count ?? 0;
  const nav = NAV_ITEMS.map((item) =>
    item.to === "/" && due > 0
      ? { ...item, badge: due, badgeLabel: `${String(due)} reminder${due === 1 ? "" : "s"} due` }
      : item,
  );
  return (
    <AppShell
      config={DEFAULT_PLATFORM_CONFIG}
      appName="Kitchen"
      nav={nav}
      sidebarExtra={SIDEBAR_EXTRA}
      settingsPath="/settings"
    >
      <Outlet />
    </AppShell>
  );
}

export function ShellLayout(): ReactElement {
  return (
    <RequireAuth>
      <ShellWithNav />
    </RequireAuth>
  );
}

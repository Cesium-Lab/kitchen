import type { ReactElement } from "react";
import { Outlet } from "react-router";

import { AppShell, DEFAULT_PLATFORM_CONFIG, type NavItem } from "../platform";

const NAV_ITEMS: NavItem[] = [
  { to: "/", label: "Home", icon: "home", end: true },
  { to: "/inventory", label: "Inventory", icon: "inventory" },
  { to: "/shopping", label: "Shopping", icon: "shopping" },
  { to: "/recipes", label: "Recipes", icon: "recipes" },
  { to: "/insights", label: "Insights", icon: "insights" },
];

export function ShellLayout(): ReactElement {
  return (
    <AppShell
      config={DEFAULT_PLATFORM_CONFIG}
      appName="Kitchen"
      nav={NAV_ITEMS}
      settingsPath="/settings"
    >
      <Outlet />
    </AppShell>
  );
}

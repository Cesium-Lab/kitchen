import type { ReactElement, ReactNode } from "react";
import { NavLink } from "react-router";

import { Icon } from "./icons";

function Badge({ item }: { item: NavItem }): ReactElement | null {
  if (!item.badge) return null;
  return (
    <span
      aria-hidden="true"
      className="ml-1 min-w-5 rounded-full bg-danger px-1.5 text-center text-xs font-bold leading-5 text-white"
    >
      {item.badge > 99 ? "99+" : item.badge}
    </span>
  );
}

function accessibleName(item: NavItem): string | undefined {
  return item.badge ? `${item.label}, ${item.badgeLabel ?? String(item.badge)}` : undefined;
}
import { Toolbar } from "./Toolbar";
import type { NavItem, PlatformConfig } from "./types";

type Props = {
  config: PlatformConfig;
  appName: string;
  nav: NavItem[];
  /** Extra sidebar-only links (desktop), shown above Settings. */
  sidebarExtra?: NavItem[];
  settingsPath: string;
  children: ReactNode;
};

const linkBase = "flex items-center rounded-lg font-medium text-text-muted hover:text-text";

/** Shell: toolbar, sidebar nav on wide screens, bottom nav on phones (spec §3.1). */
export function AppShell({
  config,
  appName,
  nav,
  sidebarExtra = [],
  settingsPath,
  children,
}: Props): ReactElement {
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="sr-only z-50 rounded bg-surface px-3 py-2 focus:not-sr-only focus:fixed focus:left-2 focus:top-2"
      >
        Skip to content
      </a>
      <Toolbar config={config} appName={appName} settingsPath={settingsPath} />
      <div className="flex w-full flex-1">
        <nav aria-label="Primary" className="hidden w-48 shrink-0 py-3 pl-2 pr-1 md:block">
          <ul className="space-y-1">
            {nav.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.end ?? false}
                  aria-label={accessibleName(item)}
                  className={({ isActive }) =>
                    `${linkBase} min-h-11 gap-3 px-3 ${isActive ? "bg-surface-muted text-text" : ""}`
                  }
                >
                  <Icon name={item.icon} />
                  {item.label}
                  <Badge item={item} />
                </NavLink>
              </li>
            ))}
          </ul>
          <div className="mt-3 space-y-1 border-t border-border pt-3">
            {sidebarExtra.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end ?? false}
                className={({ isActive }) =>
                  `${linkBase} min-h-11 gap-3 px-3 ${isActive ? "bg-surface-muted text-text" : ""}`
                }
              >
                <Icon name={item.icon} />
                {item.label}
              </NavLink>
            ))}
            <NavLink
              to={settingsPath}
              className={({ isActive }) =>
                `${linkBase} min-h-11 gap-3 px-3 ${isActive ? "bg-surface-muted text-text" : ""}`
              }
            >
              <Icon name="settings" />
              Settings
            </NavLink>
          </div>
        </nav>
        <main
          id="main"
          tabIndex={-1}
          className="min-w-0 flex-1 px-4 pb-[calc(5rem+env(safe-area-inset-bottom))] pt-4 md:pb-8"
        >
          {children}
        </main>
      </div>
      <nav
        aria-label="Primary mobile"
        className="fixed inset-x-0 bottom-0 z-20 border-t border-border bg-surface pb-[env(safe-area-inset-bottom)] md:hidden"
      >
        {/* One column per item, so hiding an entry never leaves an empty slot. Set
            through React's style object (CSSOM), which the CSP allows. */}
        <ul
          className="grid"
          style={{
            gridTemplateColumns: `repeat(${String(Math.max(nav.length, 1))}, minmax(0, 1fr))`,
          }}
        >
          {nav.map((item) => (
            <li key={item.to}>
              <NavLink
                to={item.to}
                end={item.end ?? false}
                aria-label={accessibleName(item)}
                className={({ isActive }) =>
                  `${linkBase} min-h-14 flex-col justify-center gap-0.5 text-xs ${isActive ? "text-accent" : ""}`
                }
              >
                <span className="flex items-center">
                  <Icon name={item.icon} />
                  <Badge item={item} />
                </span>
                {item.label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  );
}

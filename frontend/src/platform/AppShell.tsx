import type { ReactElement, ReactNode } from "react";
import { NavLink } from "react-router";

import { Icon } from "./icons";
import { Toolbar } from "./Toolbar";
import type { NavItem, PlatformConfig } from "./types";

type Props = {
  config: PlatformConfig;
  appName: string;
  nav: NavItem[];
  settingsPath: string;
  children: ReactNode;
};

const linkBase = "flex items-center rounded-lg font-medium text-text-muted hover:text-text";

/** Shell: toolbar, sidebar nav on wide screens, bottom nav on phones (spec §3.1). */
export function AppShell({ config, appName, nav, settingsPath, children }: Props): ReactElement {
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="sr-only z-50 rounded bg-surface px-3 py-2 focus:not-sr-only focus:fixed focus:left-2 focus:top-2"
      >
        Skip to content
      </a>
      <Toolbar config={config} appName={appName} settingsPath={settingsPath} />
      <div className="mx-auto flex w-full max-w-6xl flex-1">
        <nav aria-label="Primary" className="hidden w-52 shrink-0 p-3 md:block">
          <ul className="space-y-1">
            {nav.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.end ?? false}
                  className={({ isActive }) =>
                    `${linkBase} min-h-11 gap-3 px-3 ${isActive ? "bg-surface-muted text-text" : ""}`
                  }
                >
                  <Icon name={item.icon} />
                  {item.label}
                </NavLink>
              </li>
            ))}
          </ul>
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
        <ul className="grid grid-cols-5">
          {nav.map((item) => (
            <li key={item.to}>
              <NavLink
                to={item.to}
                end={item.end ?? false}
                className={({ isActive }) =>
                  `${linkBase} min-h-14 flex-col justify-center gap-0.5 text-xs ${isActive ? "text-accent" : ""}`
                }
              >
                <Icon name={item.icon} />
                {item.label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  );
}

import type { ReactElement } from "react";
import { Link } from "react-router";

import { AppLauncher } from "./AppLauncher";
import { launcherApps, safeLinkUrl } from "./catalog";
import { CesiumMark, Icon } from "./icons";
import type { PlatformConfig } from "./types";

type Props = { config: PlatformConfig; appName: string; settingsPath: string };

export function Toolbar({ config, appName, settingsPath }: Props): ReactElement {
  const homeHref = config.homeUrl ? safeLinkUrl(config.homeUrl) : null;
  const mark = <CesiumMark />;
  return (
    <header className="sticky top-0 z-20 border-b border-border bg-surface/95 pt-[env(safe-area-inset-top)] backdrop-blur">
      <div className="mx-auto flex h-14 max-w-6xl items-center gap-2 px-3">
        {homeHref ? (
          <a
            href={homeHref}
            aria-label="Cesium home"
            className="flex size-11 items-center justify-center rounded-lg"
          >
            {mark}
          </a>
        ) : (
          <Link
            to="/"
            aria-label="Kitchen home"
            className="flex size-11 items-center justify-center rounded-lg"
          >
            {mark}
          </Link>
        )}
        <span className="text-lg font-semibold tracking-tight">{appName}</span>
        <div className="ml-auto flex items-center gap-1">
          <AppLauncher apps={launcherApps(config)} currentAppId={config.currentAppId} />
          <Link
            to={settingsPath}
            className="flex min-h-11 items-center gap-1.5 rounded-lg px-2 text-sm font-medium text-text-muted hover:bg-surface-muted hover:text-text"
          >
            <Icon name="settings" />
            Settings
          </Link>
        </div>
      </div>
    </header>
  );
}

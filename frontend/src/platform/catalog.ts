import type { CesiumApp, PlatformConfig } from "./types";

export const KITCHEN_APP: CesiumApp = {
  id: "kitchen",
  name: "Kitchen",
  url: "/",
  icon: "refrigerator",
  description: "Inventory, shopping, recipes and food waste",
};

/** Used until runtime config / the Heart catalog adapter arrive (Checkpoint 7). */
export const DEFAULT_PLATFORM_CONFIG: PlatformConfig = {
  currentAppId: "kitchen",
  homeUrl: null,
  catalogUrl: null,
  fallbackApps: [KITCHEN_APP],
};

/**
 * Only same-origin paths and http(s) URLs may become links. Rejects javascript:, data:
 * and protocol-relative URLs so catalog data can never inject script.
 */
export function safeLinkUrl(url: string): string | null {
  if (url.startsWith("/") && !url.startsWith("//")) return url;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" || parsed.protocol === "http:" ? parsed.href : null;
  } catch {
    return null;
  }
}

/** Launcher entries: always includes the current app, drops entries with unsafe URLs. */
export function launcherApps(config: PlatformConfig): CesiumApp[] {
  const apps = config.fallbackApps.filter((app) => safeLinkUrl(app.url) !== null);
  if (!apps.some((app) => app.id === config.currentAppId)) apps.unshift(KITCHEN_APP);
  return apps;
}

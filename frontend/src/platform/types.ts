/** Platform contract (spec §9.1). Swappable for a future shared @cesium-lab/ui package. */
export type CesiumApp = {
  id: string;
  name: string;
  url: string;
  icon: string; // key from approved icon map, not raw HTML
  description?: string;
};

export interface PlatformConfig {
  currentAppId: "kitchen";
  homeUrl: string | null;
  catalogUrl: string | null;
  fallbackApps: CesiumApp[];
}

export type NavItem = {
  to: string;
  label: string;
  icon: string;
  end?: boolean;
  /** Count badge, hidden at 0. badgeLabel completes the accessible name, e.g. "2 reminders due". */
  badge?: number;
  badgeLabel?: string;
};

/** Public platform API. Feature code imports only from here (enforced by ESLint). */
export { AppShell } from "./AppShell";
export { DEFAULT_PLATFORM_CONFIG, KITCHEN_APP } from "./catalog";
export { CesiumMark, Icon } from "./icons";
export { useTheme, applyTheme, readThemePreference, type ThemePreference } from "./theme";
export type { CesiumApp, NavItem, PlatformConfig } from "./types";

import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { THEME_STORAGE_KEY } from "../src/platform/theme";
import { renderApp } from "./render";

function mockPrefersDark(dark: boolean): void {
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockImplementation((query: string) => ({
      matches: dark && query.includes("dark"),
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  );
}

describe("theme preference", () => {
  beforeEach(() => {
    delete document.documentElement.dataset.theme;
  });

  it("follows the device by default", () => {
    mockPrefersDark(true);
    renderApp("/settings");
    expect(screen.getByRole("radio", { name: "Match device" })).toBeChecked();
    expect(document.documentElement.dataset.theme).toBe("dark");
  });

  it("persists an explicit choice and can return to device setting", async () => {
    mockPrefersDark(false);
    const user = userEvent.setup();
    renderApp("/settings");
    await user.click(screen.getByRole("radio", { name: "Dark" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");

    await user.click(screen.getByRole("radio", { name: "Match device" }));
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBeNull();
  });
});

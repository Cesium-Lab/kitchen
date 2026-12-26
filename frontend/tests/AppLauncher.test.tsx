import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { AppLauncher } from "../src/platform/AppLauncher";
import { launcherApps, safeLinkUrl } from "../src/platform/catalog";
import type { CesiumApp, PlatformConfig } from "../src/platform/types";

const APPS: CesiumApp[] = [
  { id: "kitchen", name: "Kitchen", url: "/", icon: "refrigerator" },
  { id: "notes", name: "Notes", url: "https://notes.example.net", icon: "unknown-icon" },
];

describe("AppLauncher", () => {
  it("opens, focuses the first app, and closes on Escape returning focus", async () => {
    const user = userEvent.setup();
    render(<AppLauncher apps={APPS} currentAppId="kitchen" />);
    const button = screen.getByRole("button", { name: "Cesium apps" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("link", { name: "Kitchen" })).not.toBeInTheDocument();

    await user.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    const kitchen = screen.getByRole("link", { name: "Kitchen" });
    expect(kitchen).toHaveFocus();
    expect(kitchen).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Notes" })).toHaveAttribute(
      "href",
      "https://notes.example.net/",
    );

    await user.keyboard("{Escape}");
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(button).toHaveFocus();
  });

  it("closes when clicking outside", async () => {
    const user = userEvent.setup();
    render(
      <div>
        <p>outside</p>
        <AppLauncher apps={APPS} currentAppId="kitchen" />
      </div>,
    );
    await user.click(screen.getByRole("button", { name: "Cesium apps" }));
    await user.click(screen.getByText("outside"));
    expect(screen.getByRole("button", { name: "Cesium apps" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
  });

  it("renders untrusted names as text and drops unsafe URLs", async () => {
    const user = userEvent.setup();
    const hostile: CesiumApp[] = [
      { id: "x", name: '<img src=x onerror="alert(1)">', url: "https://ok.example", icon: "app" },
      { id: "js", name: "Evil", url: "javascript:alert(1)", icon: "app" },
    ];
    const { container } = render(<AppLauncher apps={hostile} currentAppId="kitchen" />);
    await user.click(screen.getByRole("button", { name: "Cesium apps" }));
    expect(screen.getByText('<img src=x onerror="alert(1)">')).toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
    expect(screen.queryByRole("link", { name: "Evil" })).not.toBeInTheDocument();
  });
});

describe("catalog helpers", () => {
  it.each([
    ["/", "/"],
    ["/inventory", "/inventory"],
    ["https://heart.example.net", "https://heart.example.net/"],
    ["http://localhost:8080/x", "http://localhost:8080/x"],
    ["//evil.example", null],
    ["javascript:alert(1)", null],
    ["data:text/html,hi", null],
    ["not a url", null],
  ])("safeLinkUrl(%s) -> %s", (input, expected) => {
    expect(safeLinkUrl(input)).toBe(expected);
  });

  it("always includes Kitchen in the launcher", () => {
    const config: PlatformConfig = {
      currentAppId: "kitchen",
      homeUrl: null,
      catalogUrl: null,
      fallbackApps: [{ id: "notes", name: "Notes", url: "https://n.example", icon: "app" }],
    };
    expect(launcherApps(config).map((a) => a.id)).toEqual(["kitchen", "notes"]);
  });
});

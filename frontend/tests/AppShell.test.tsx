import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { jsonResponse, renderApp } from "./render";

const READY = { status: "ready", database: "ok", schema_current: true };

describe("app shell", () => {
  it("renders both navigation landmarks with the five primary sections", () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(200, READY)));
    renderApp("/");
    for (const name of ["Primary", "Primary mobile"]) {
      const nav = screen.getByRole("navigation", { name });
      const labels = within(nav)
        .getAllByRole("link")
        .map((link) => link.textContent);
      expect(labels).toEqual(["Home", "Inventory", "Shopping", "Recipes", "Insights"]);
    }
  });

  it("marks the current section and navigates between routes", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(200, READY)));
    renderApp("/");
    const nav = screen.getByRole("navigation", { name: "Primary" });
    expect(within(nav).getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");

    await userEvent.click(within(nav).getByRole("link", { name: "Shopping" }));
    expect(screen.getByRole("heading", { level: 1, name: "Shopping" })).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: "Shopping" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("links the Cesium mark to the Kitchen dashboard when no Heart URL is configured", () => {
    renderApp("/inventory");
    expect(screen.getByRole("link", { name: "Kitchen home" })).toHaveAttribute("href", "/");
  });

  it("shows a not-found page for unknown routes", () => {
    renderApp("/nope");
    expect(screen.getByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  });

  it("provides a skip link to the main content", () => {
    renderApp("/recipes");
    expect(screen.getByRole("link", { name: "Skip to content" })).toHaveAttribute("href", "#main");
    expect(screen.getByRole("main")).toHaveAttribute("id", "main");
  });
});

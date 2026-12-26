import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { fakeApi, signedInRoutes } from "./fakeApi";
import { renderApp } from "./render";

describe("app shell", () => {
  beforeEach(() => {
    fakeApi(signedInRoutes());
  });

  it("renders both navigation landmarks with the five primary sections", async () => {
    renderApp("/");
    for (const name of ["Primary", "Primary mobile"]) {
      const nav = await screen.findByRole("navigation", { name });
      const labels = within(nav)
        .getAllByRole("link")
        .map((link) => link.textContent);
      expect(labels).toEqual(["Home", "Inventory", "Shopping", "Recipes", "Insights"]);
    }
  });

  it("marks the current section and navigates between routes", async () => {
    renderApp("/");
    const nav = await screen.findByRole("navigation", { name: "Primary" });
    expect(within(nav).getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");

    await userEvent.click(within(nav).getByRole("link", { name: "Shopping" }));
    expect(screen.getByRole("heading", { level: 1, name: "Shopping" })).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: "Shopping" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("links the Cesium mark to the Kitchen dashboard when no Heart URL is configured", async () => {
    renderApp("/inventory");
    expect(await screen.findByRole("link", { name: "Kitchen home" })).toHaveAttribute("href", "/");
  });

  it("shows a not-found page for unknown routes", async () => {
    renderApp("/nope");
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  });

  it("provides a skip link to the main content", async () => {
    renderApp("/recipes");
    expect(await screen.findByRole("link", { name: "Skip to content" })).toHaveAttribute(
      "href",
      "#main",
    );
    expect(screen.getByRole("main")).toHaveAttribute("id", "main");
  });
});

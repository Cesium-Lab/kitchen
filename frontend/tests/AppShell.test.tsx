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
    const sections = ["Home", "Inventory", "Shopping", "Recipes", "Insights"];
    const labels = async (name: string): Promise<(string | null)[]> =>
      within(await screen.findByRole("navigation", { name }))
        .getAllByRole("link")
        .map((link) => link.textContent);
    expect(await labels("Primary")).toEqual([...sections, "Food finds", "Settings"]); // sidebar
    expect(await labels("Primary mobile")).toEqual(sections); // bottom bar stays at five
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

  it("links Food finds from the sidebar", async () => {
    renderApp("/");
    const sidebar = await screen.findByRole("navigation", { name: "Primary" });
    expect(within(sidebar).getByRole("link", { name: "Food finds" })).toHaveAttribute(
      "href",
      "/food-finds",
    );
  });

  it("shows a labelled Settings button in the top bar", async () => {
    renderApp("/");
    const banner = await screen.findByRole("banner");
    expect(within(banner).getByRole("link", { name: "Settings" })).toHaveAttribute(
      "href",
      "/settings",
    );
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

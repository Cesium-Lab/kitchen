import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { fakeApi, json, READY, signedInRoutes } from "./fakeApi";
import { renderApp } from "./render";

describe("dashboard system status", () => {
  it("reports a ready server in Settings and stays quiet on Home", async () => {
    const { calls } = fakeApi(signedInRoutes());
    renderApp("/settings");
    expect(await screen.findByText(/Server ready/)).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/api/v1/health/ready")).toBe(true);
  });

  it("explains a pending migration (503)", async () => {
    fakeApi({
      ...signedInRoutes(),
      "GET /api/v1/health/ready": () =>
        json(503, { status: "not_ready", database: "ok", schema_current: false }),
    });
    renderApp("/");
    expect(await screen.findByText(/schema needs migrating/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });

  it("explains an unreachable server and retries", async () => {
    let attempts = 0;
    fakeApi({
      ...signedInRoutes(),
      "GET /api/v1/health/ready": () => {
        attempts += 1;
        if (attempts === 1) throw new TypeError("Failed to fetch");
        return json(200, READY);
      },
    });
    renderApp("/");
    expect(await screen.findByText(/Can't reach the Kitchen server/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    // On Home the warning simply disappears once the server is back.
    await waitFor(() => {
      expect(screen.queryByText(/Can't reach the Kitchen server/)).not.toBeInTheDocument();
    });
  });
});

describe("home layout", () => {
  it("hides the status box when all is well and collapses sections, remembered", async () => {
    fakeApi(signedInRoutes());
    const first = renderApp("/");
    const toggle = await screen.findByRole("button", { name: "In stock" });
    expect(screen.queryByText(/Server ready/)).not.toBeInTheDocument();
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    first.unmount();
    renderApp("/");
    expect(await screen.findByRole("button", { name: "In stock" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
    localStorage.clear();
  });

  it("puts the quick actions in one Add menu", async () => {
    fakeApi(signedInRoutes());
    renderApp("/");
    const add = await screen.findByRole("button", { name: "+ Add" });
    expect(screen.queryByRole("link", { name: "Scan groceries" })).not.toBeInTheDocument();
    await userEvent.click(add);
    expect(add).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("link", { name: "Add a leftover" })).toHaveAttribute(
      "href",
      "/leftovers/new",
    );
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("link", { name: "Add a leftover" })).not.toBeInTheDocument();
    expect(add).toHaveFocus();
  });
});

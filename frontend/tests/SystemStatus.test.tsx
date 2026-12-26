import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { fakeApi, json, READY, signedInRoutes } from "./fakeApi";
import { renderApp } from "./render";

describe("dashboard system status", () => {
  it("reports a ready server", async () => {
    const { calls } = fakeApi(signedInRoutes());
    renderApp("/");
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
    expect(await screen.findByText(/Server ready/)).toBeInTheDocument();
  });
});

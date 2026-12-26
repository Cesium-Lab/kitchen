import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { jsonResponse, renderApp } from "./render";

describe("dashboard system status", () => {
  it("reports a ready server", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        jsonResponse(200, { status: "ready", database: "ok", schema_current: true }),
      );
    vi.stubGlobal("fetch", fetchMock);
    renderApp("/");
    expect(await screen.findByText(/Server ready/)).toBeInTheDocument();
    const request = fetchMock.mock.calls[0]?.[0] as Request;
    expect(new URL(request.url).pathname).toBe("/api/v1/health/ready");
  });

  it("explains a pending migration (503)", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          jsonResponse(503, { status: "not_ready", database: "ok", schema_current: false }),
        ),
    );
    renderApp("/");
    expect(await screen.findByText(/schema needs migrating/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });

  it("explains an unreachable server and retries", async () => {
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValue(
        jsonResponse(200, { status: "ready", database: "ok", schema_current: true }),
      );
    vi.stubGlobal("fetch", fetchMock);
    renderApp("/");
    expect(await screen.findByText(/Can't reach the Kitchen server/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText(/Server ready/)).toBeInTheDocument();
  });
});

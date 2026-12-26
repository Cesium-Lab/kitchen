import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { apiError, fakeApi, HID, json, OWNER_ME, signedInRoutes, type Handler } from "./fakeApi";
import { renderApp } from "./render";

type Loc = { id: string; name: string; kind: string; archived_at: string | null };

/** Stateful fake for the locations endpoints. */
function locationRoutes(initial: Loc[] = []): Record<string, Handler> {
  const rows = [...initial];
  return {
    "GET /api/v1/households/:hid/locations": () =>
      json(200, { items: rows.filter((r) => r.archived_at === null), next_cursor: null }),
    "POST /api/v1/households/:hid/locations": ({ body }) => {
      const { name, kind } = body as { name: string; kind: string };
      if (rows.some((r) => r.name.toLowerCase() === name.toLowerCase())) {
        return apiError(409, "ALREADY_EXISTS", "A location with this name already exists.");
      }
      const row = { id: `loc-${String(rows.length + 1)}`, name, kind, archived_at: null };
      rows.push(row);
      return json(201, row);
    },
    "PATCH /api/v1/households/:hid/locations/:id": ({ body, params }) => {
      const row = rows.find((r) => r.id === params.id);
      if (!row) return apiError(404, "NOT_FOUND", "Location not found.");
      Object.assign(row, body);
      return json(200, row);
    },
    "DELETE /api/v1/households/:hid/locations/:id": ({ params }) => {
      const row = rows.find((r) => r.id === params.id);
      if (row) row.archived_at = "2026-12-26T12:00:00Z";
      return new Response(null, { status: 204 });
    },
  };
}

describe("settings", () => {
  it("lets an owner update household settings", async () => {
    const { calls } = fakeApi({
      ...signedInRoutes(),
      "PATCH /api/v1/households/:hid": ({ body }) =>
        json(200, {
          id: HID,
          name: "Test Household",
          timezone: "America/Los_Angeles",
          currency: "USD",
          expiry_warning_days: 3,
          role: "owner",
          ...(body as object),
        }),
    });
    const user = userEvent.setup();
    renderApp("/settings");
    const days = await screen.findByLabelText("Warn about expiry (days ahead)");
    await user.clear(days);
    await user.type(days, "3");
    await user.click(screen.getByRole("button", { name: "Save household" }));
    expect(await screen.findByText("Saved")).toBeInTheDocument();
    const patch = calls.find((c) => c.method === "PATCH");
    expect(patch?.path).toBe(`/api/v1/households/${HID}`);
    expect(patch?.body).toEqual({
      name: "Test Household",
      timezone: "America/Los_Angeles",
      expiry_warning_days: 3,
    });
    expect(patch?.headers.get("X-CSRF-Token")).toBe("csrf-token-1");
  });

  it("shows household settings read-only to members", async () => {
    const memberMe = {
      ...OWNER_ME,
      memberships: [
        { household_id: HID, household_name: "Test Household", role: "member" as const },
      ],
    };
    fakeApi(signedInRoutes(memberMe));
    renderApp("/settings");
    expect(await screen.findByLabelText("Household name")).toBeDisabled();
    expect(
      screen.getByText("Only household owners can change these settings."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save household" })).not.toBeInTheDocument();
    // Members still manage locations.
    expect(screen.getByRole("button", { name: "Add location" })).toBeInTheDocument();
  });

  it("adds a location with the CSRF header and shows it", async () => {
    const { calls } = fakeApi({ ...signedInRoutes(), ...locationRoutes() });
    const user = userEvent.setup();
    renderApp("/settings");
    expect(
      await screen.findByText("No locations yet. Add the places you store food."),
    ).toBeInTheDocument();
    await user.type(screen.getByLabelText("New location"), "  Fridge door ");
    await user.selectOptions(screen.getByLabelText("Type"), "fridge");
    await user.click(screen.getByRole("button", { name: "Add location" }));
    const list = screen.getByRole("list", { name: "Locations" });
    expect(await within(list).findByText("Fridge door")).toBeInTheDocument();
    expect(within(list).getByText("Fridge")).toBeInTheDocument(); // kind label
    expect(screen.getByLabelText("New location")).toHaveValue("");
    const post = calls.find((c) => c.method === "POST");
    expect(post?.body).toEqual({ name: "Fridge door", kind: "fridge" });
    expect(post?.headers.get("X-CSRF-Token")).toBe("csrf-token-1");
  });

  it("shows the server's message for a duplicate name", async () => {
    fakeApi({
      ...signedInRoutes(),
      ...locationRoutes([{ id: "loc-1", name: "Pantry", kind: "pantry", archived_at: null }]),
    });
    const user = userEvent.setup();
    renderApp("/settings");
    await user.type(await screen.findByLabelText("New location"), "pantry");
    await user.click(screen.getByRole("button", { name: "Add location" }));
    expect(
      await screen.findByText("A location with this name already exists."),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("New location")).toHaveValue("pantry"); // input kept for fixing
  });

  it("renames and archives a location after confirmation", async () => {
    const { calls } = fakeApi({
      ...signedInRoutes(),
      ...locationRoutes([{ id: "loc-1", name: "Pantry", kind: "pantry", archived_at: null }]),
    });
    const user = userEvent.setup();
    renderApp("/settings");
    await user.click(await screen.findByRole("button", { name: "Rename Pantry" }));
    const input = screen.getByLabelText("New name for Pantry");
    await user.clear(input);
    await user.type(input, "Dry pantry");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Dry pantry")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ name: "Dry pantry" });

    await user.click(screen.getByRole("button", { name: "Archive Dry pantry" }));
    expect(calls.some((c) => c.method === "DELETE")).toBe(false); // nothing happens before confirm
    await user.click(screen.getByRole("button", { name: "Keep" }));
    await user.click(screen.getByRole("button", { name: "Archive Dry pantry" }));
    await user.click(screen.getByRole("button", { name: "Archive" }));
    await waitFor(() => {
      expect(screen.queryByText("Dry pantry")).not.toBeInTheDocument();
    });
    expect(calls.filter((c) => c.method === "DELETE")).toHaveLength(1);
  });
});

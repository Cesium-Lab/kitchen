import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { safeNextPath } from "../src/features/auth/nextPath";
import { apiError, fakeApi, json, OWNER_ME, signedInRoutes, signedOutRoutes } from "./fakeApi";
import { renderApp } from "./render";

async function fillLogin(email: string, password: string): Promise<void> {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("Email"), email);
  await user.type(screen.getByLabelText("Password"), password);
  await user.click(screen.getByRole("button", { name: "Sign in" }));
}

describe("sign-in", () => {
  it("redirects signed-out visitors to login and returns them after sign-in", async () => {
    let signedIn = false;
    const { calls } = fakeApi({
      ...signedInRoutes(),
      "GET /api/v1/auth/me": () =>
        signedIn ? json(200, OWNER_ME) : apiError(401, "NOT_AUTHENTICATED", "Sign in."),
      "POST /api/v1/auth/login": () => {
        signedIn = true;
        return json(200, OWNER_ME);
      },
    });
    const { router } = renderApp("/inventory?filter=fridge");
    expect(await screen.findByRole("heading", { name: "Sign in to Kitchen" })).toBeInTheDocument();
    expect(router.state.location.search).toBe("?next=%2Finventory%3Ffilter%3Dfridge");

    await fillLogin("owner@example.test", "correct horse battery staple");
    expect(await screen.findByRole("heading", { level: 1, name: "Inventory" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/inventory");
    expect(router.state.location.search).toBe("?filter=fridge");
    const login = calls.find((c) => c.path === "/api/v1/auth/login");
    expect(login?.body).toEqual({
      email: "owner@example.test",
      password: "correct horse battery staple",
    });
  });

  it("shows a generic message for bad credentials and clears the password", async () => {
    fakeApi({
      ...signedOutRoutes,
      "POST /api/v1/auth/login": () =>
        apiError(401, "NOT_AUTHENTICATED", "Email or password is incorrect."),
    });
    renderApp("/login");
    await fillLogin("owner@example.test", "wrong password");
    expect(await screen.findByRole("alert")).toHaveTextContent("Email or password is incorrect.");
    expect(screen.getByLabelText("Password")).toHaveValue("");
    expect(screen.getByLabelText("Email")).toHaveValue("owner@example.test");
  });

  it("explains throttling with the retry time", async () => {
    fakeApi({
      ...signedOutRoutes,
      "POST /api/v1/auth/login": () =>
        apiError(429, "RATE_LIMITED", "Too many sign-in attempts.", { retry_after_seconds: 400 }),
    });
    renderApp("/login");
    await fillLogin("owner@example.test", "whatever password");
    expect(await screen.findByRole("alert")).toHaveTextContent("Try again in about 7 minutes.");
  });

  it("returns to the sign-in page when the session ends mid-use", async () => {
    let expired = false;
    fakeApi({
      ...signedInRoutes(),
      "GET /api/v1/auth/me": () =>
        expired ? apiError(401, "NOT_AUTHENTICATED", "Sign in.") : json(200, OWNER_ME),
      "GET /api/v1/households/:hid/locations": () => {
        expired = true;
        return apiError(401, "NOT_AUTHENTICATED", "Sign in to continue.");
      },
    });
    const { router } = renderApp("/settings");
    expect(await screen.findByRole("heading", { name: "Sign in to Kitchen" })).toBeInTheDocument();
    expect(router.state.location.search).toBe("?next=%2Fsettings");
  });

  it("signs out with the CSRF token and forgets the user", async () => {
    let signedIn = true;
    const { calls } = fakeApi({
      ...signedInRoutes(),
      "GET /api/v1/auth/me": () =>
        signedIn ? json(200, OWNER_ME) : apiError(401, "NOT_AUTHENTICATED", "Sign in."),
      "POST /api/v1/auth/logout": () => {
        signedIn = false;
        return new Response(null, { status: 204 });
      },
    });
    renderApp("/settings");
    await userEvent.click(await screen.findByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { name: "Sign in to Kitchen" })).toBeInTheDocument();
    const logout = calls.find((c) => c.path === "/api/v1/auth/logout");
    expect(logout?.headers.get("X-CSRF-Token")).toBe("csrf-token-1");
    expect(screen.queryByText("Test Owner")).not.toBeInTheDocument();
  });

  it("explains an account without a household", async () => {
    fakeApi({ ...signedInRoutes({ ...OWNER_ME, memberships: [] }) });
    renderApp("/");
    expect(await screen.findByRole("heading", { name: "No household yet" })).toBeInTheDocument();
  });

  it("sends already signed-in users away from the login page", async () => {
    fakeApi(signedInRoutes());
    const { router } = renderApp("/login?next=/recipes");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/recipes");
    });
  });
});

describe("safeNextPath", () => {
  it.each([
    [null, "/"],
    ["/inventory?x=1", "/inventory?x=1"],
    ["//evil.example/path", "/"],
    ["/\\evil.example", "/"],
    ["https://evil.example", "/"],
    ["javascript:alert(1)", "/"],
    ["", "/"],
  ])("safeNextPath(%s) -> %s", (input, expected) => {
    expect(safeNextPath(input)).toBe(expected);
  });
});

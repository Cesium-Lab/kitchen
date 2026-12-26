import { vi } from "vitest";

import type { MeResponse } from "../src/api/client";

export type Call = { method: string; path: string; headers: Headers; body: unknown };
type Ctx = { body: unknown; params: Record<string, string>; url: URL; request: Request };
export type Handler = (ctx: Ctx) => Response | Promise<Response>;

export const HID = "11111111-1111-4111-8111-111111111111";

export const OWNER_ME: MeResponse = {
  user: { id: "u1", display_name: "Test Owner", login_email: "owner@example.test" },
  memberships: [{ household_id: HID, household_name: "Test Household", role: "owner" }],
  csrf_token: "csrf-token-1",
};

export function json(status: number, body: unknown): Response {
  return new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

export function apiError(status: number, code: string, message: string, details = {}): Response {
  return json(status, { error: { code, message, details, request_id: "req-1" } });
}

/** Routes like "GET /api/v1/households/:hid". Unmatched requests get a 404 envelope. */
export function fakeApi(routes: Record<string, Handler>): { calls: Call[] } {
  const calls: Call[] = [];
  const compiled = Object.entries(routes).map(([key, handler]) => {
    const [method = "", pattern = ""] = key.split(" ");
    const names: string[] = [];
    const regex = new RegExp(
      "^" +
        pattern.replace(/:[a-z_]+/g, (m) => {
          names.push(m.slice(1));
          return "([^/]+)";
        }) +
        "$",
    );
    return { method, regex, names, handler };
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      const isJson = (request.headers.get("content-type") ?? "").includes("json");
      let body: unknown = undefined;
      if (request.method !== "GET" && isJson) {
        const text = await request.clone().text();
        body = text ? JSON.parse(text) : undefined;
      } else if (request.method !== "GET" && request.body) {
        body = await request
          .clone()
          .formData()
          .catch(() => undefined);
      }
      calls.push({ method: request.method, path: url.pathname, headers: request.headers, body });
      for (const route of compiled) {
        const match = route.method === request.method ? route.regex.exec(url.pathname) : null;
        if (match) {
          const params = Object.fromEntries(route.names.map((n, i) => [n, match[i + 1] ?? ""]));
          return route.handler({ body, params, url, request });
        }
      }
      return apiError(404, "NOT_FOUND", `No fake route for ${request.method} ${url.pathname}`);
    }),
  );
  return { calls };
}

export const READY = { status: "ready", database: "ok", schema_current: true };

/** Signed-in defaults: me, health and an empty catalog. Override by spreading. */
export function signedInRoutes(me: MeResponse = OWNER_ME): Record<string, Handler> {
  return {
    "GET /api/v1/auth/me": () => json(200, me),
    "GET /api/v1/health/ready": () => json(200, READY),
    "GET /api/v1/households/:hid": ({ params }) =>
      json(200, {
        id: params.hid,
        name: "Test Household",
        timezone: "America/Los_Angeles",
        currency: "USD",
        expiry_warning_days: 7,
        role: me.memberships[0]?.role ?? "owner",
      }),
    "GET /api/v1/households/:hid/locations": () => json(200, { items: [], next_cursor: null }),
    "GET /api/v1/households/:hid/categories": () => json(200, { items: [], next_cursor: null }),
    "GET /api/v1/households/:hid/reminders": () =>
      json(200, { today: TODAY, due_count: 0, due: [], upcoming: [] }),
    "GET /api/v1/households/:hid/dashboard": () => json(200, EMPTY_DASHBOARD),
    "GET /api/v1/households/:hid/shopping-lists": () => json(200, { items: [], next_cursor: null }),
    "GET /api/v1/households/:hid/products/:pid/threshold": ({ params }) =>
      json(200, {
        product_id: params.pid,
        product_name: "",
        threshold: null,
        stock: { measured_total: "0.000000", unit: "each", unknown_package_count: 0 },
        low: false,
      }),
    "GET /api/v1/households/:hid/thresholds": () => json(200, { items: [] }),
    "GET /api/v1/households/:hid/recipe-suggestions": () =>
      json(200, { mode: "make_now", can_make_now: [], almost: [], ranked: [], unlocks: [] }),
  };
}

export const TODAY = "2026-12-26";

export const EMPTY_DASHBOARD = {
  today: TODAY,
  products_in_stock: 0,
  active_packages: 0,
  unknown_amount_packages: 0,
  expiry_counts: {},
  expiring_soon: [],
  reminders_due: [],
  reminders_due_count: 0,
  food_finds_today: [],
  low_stock: [],
  low_stock_count: 0,
};

export const signedOutRoutes: Record<string, Handler> = {
  "GET /api/v1/auth/me": () => apiError(401, "NOT_AUTHENTICATED", "Sign in to continue."),
};

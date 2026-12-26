import createClient, { type Middleware } from "openapi-fetch";

import type { components, paths } from "./schema";

export type Schemas = components["schemas"];
export type ReadyStatus = Schemas["ReadyStatus"];
export type MeResponse = Schemas["MeResponse"];
export type ErrorEnvelope = Schemas["ErrorEnvelope"];

const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

// Session-bound CSRF token from /auth/me or /auth/login. Kept in memory only.
let csrfToken: string | null = null;

export function setCsrfToken(token: string | null): void {
  csrfToken = token;
}

const csrfMiddleware: Middleware = {
  onRequest({ request }) {
    if (csrfToken && UNSAFE_METHODS.has(request.method)) {
      request.headers.set("X-CSRF-Token", csrfToken);
    }
    return request;
  },
};

/**
 * Typed client generated from backend/openapi.json (`npm run generate:api`).
 * Always same-origin: Vite proxies /api in development, nginx in production.
 */
export const api = createClient<paths>({
  baseUrl: window.location.origin,
  credentials: "same-origin",
  // Resolve fetch per call (not at import) so tests and future wrappers can replace it.
  fetch: (request: Request) => globalThis.fetch(request),
});
api.use(csrfMiddleware);

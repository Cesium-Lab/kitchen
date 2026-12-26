import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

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

export type ReadyStatus = components["schemas"]["ReadyStatus"];

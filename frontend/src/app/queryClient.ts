import { MutationCache, QueryCache, QueryClient } from "@tanstack/react-query";

import { ApiRequestError, isUnauthenticated } from "../api/errors";
import { markSignedOut, ME_QUERY_KEY } from "../features/auth/session";

/** Server state is authoritative; nothing is persisted client-side (spec §8). */
export function createQueryClient(): QueryClient {
  // A 401 while we believe we're signed in means the session ended (expired, revoked,
  // logged out elsewhere): drop all cached data and let the router show the login page.
  const onError = (error: unknown): void => {
    if (isUnauthenticated(error) && client.getQueryData(ME_QUERY_KEY)) {
      markSignedOut(client);
    }
  };
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({ onError }),
    mutationCache: new MutationCache({ onError }),
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: true,
        // Retry once for network/5xx only; 4xx answers are final.
        retry: (count, error) =>
          count < 1 && !(error instanceof ApiRequestError && error.status < 500),
      },
      mutations: { retry: false },
    },
  });
  return client;
}

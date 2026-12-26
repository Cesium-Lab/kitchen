import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { api, setCsrfToken, type MeResponse } from "../../api/client";
import { unwrap } from "../../api/errors";

export const ME_QUERY_KEY = ["auth", "me"] as const;

/** Current user, or null when signed out (401). Other failures throw. */
export async function fetchMe(): Promise<MeResponse | null> {
  const result = await api.GET("/api/v1/auth/me");
  if (result.response.status === 401) {
    setCsrfToken(null);
    return null;
  }
  const me = unwrap(result);
  setCsrfToken(me.csrf_token);
  return me;
}

export function useMe() {
  return useQuery({ queryKey: ME_QUERY_KEY, queryFn: fetchMe, staleTime: 5 * 60_000 });
}

/** Forget everything about the previous user; the router then shows the login page.
 *
 * Order matters: update the observed `me` query first (so RequireAuth re-renders into
 * the redirect), then drop every other cached query. `client.clear()` would remove the
 * `me` query out from under its observer and nothing would re-render. */
export function markSignedOut(client: QueryClient): void {
  setCsrfToken(null);
  client.setQueryData(ME_QUERY_KEY, null);
  client.removeQueries({
    predicate: (query) => query.queryKey[0] !== ME_QUERY_KEY[0],
  });
}

export function useLogin() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (credentials: { email: string; password: string }) =>
      unwrap(await api.POST("/api/v1/auth/login", { body: credentials })),
    onSuccess: (me) => {
      // Never show a previous user's cached data.
      client.removeQueries({ predicate: (query) => query.queryKey[0] !== ME_QUERY_KEY[0] });
      setCsrfToken(me.csrf_token);
      client.setQueryData(ME_QUERY_KEY, me);
    },
  });
}

export function useLogout() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      unwrap(await api.POST("/api/v1/auth/logout"));
    },
    onSettled: () => {
      markSignedOut(client);
    },
  });
}

import { QueryClient } from "@tanstack/react-query";

/** Server state is authoritative; nothing is persisted client-side (spec §8). */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { staleTime: 30_000, refetchOnWindowFocus: true, retry: 1 },
      mutations: { retry: false },
    },
  });
}

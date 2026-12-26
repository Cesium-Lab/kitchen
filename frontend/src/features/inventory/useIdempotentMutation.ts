import { useMutation, type UseMutationResult } from "@tanstack/react-query";
import { useRef } from "react";

import { ApiRequestError } from "../../api/errors";

/**
 * Stock mutations need an Idempotency-Key (spec §4.3, §8). A key is created per user
 * action. If the request fails without a definite server answer (network error), the
 * next attempt with the same variables reuses the key, so a request that actually
 * reached the server is never applied twice. Any definite answer retires the key.
 */
export function useIdempotentMutation<TVars, TData>(
  run: (vars: TVars, idempotencyKey: string) => Promise<TData>,
  onSuccess?: (data: TData, vars: TVars) => unknown,
): UseMutationResult<TData, Error, TVars> & { uncertain: boolean } {
  const pending = useRef<{ fingerprint: string; key: string } | null>(null);
  const mutation = useMutation<TData, Error, TVars>({
    mutationFn: (vars) => {
      const fingerprint = JSON.stringify(vars);
      if (pending.current?.fingerprint !== fingerprint) {
        pending.current = { fingerprint, key: crypto.randomUUID() };
      }
      return run(vars, pending.current.key);
    },
    onSuccess: (data, vars) => {
      pending.current = null;
      return onSuccess?.(data, vars);
    },
    onError: (error) => {
      if (error instanceof ApiRequestError) pending.current = null; // definite answer
    },
  });
  const uncertain = mutation.isError && !(mutation.error instanceof ApiRequestError);
  return Object.assign(mutation, { uncertain });
}

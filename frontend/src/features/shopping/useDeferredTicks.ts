import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "../../api/client";
import { unwrap } from "../../api/errors";
import { refreshInventory } from "../inventory/api";
import { shoppingKeys, type ShoppingItem, type ShoppingList } from "./api";

/** How long a tick must stay unchanged before it is sent (owner's idea, 2026-12-26). */
export const TICK_DELAY_MS = 1000;

type Status = ShoppingItem["status"];

/**
 * Ticking shows at once but is sent only after the box has stayed unchanged for
 * `delayMs`. A tick-untick never reaches the server, and every send uses the latest
 * server version of the item, so quick toggling can't hit a stale version. Pending
 * ticks are sent straight away when leaving the page (`flush`), and with `keepalive`
 * when the tab is hidden or closed.
 */
export function useDeferredTicks(
  householdId: string,
  listId: string | null,
  delayMs: number = TICK_DELAY_MS,
): {
  statusOf: (item: ShoppingItem) => Status;
  toggle: (item: ShoppingItem, checked: boolean) => void;
  flush: () => Promise<void>;
  error: unknown;
} {
  const client = useQueryClient();
  const [overrides, setOverrides] = useState<Record<string, boolean>>({});
  const [error, setError] = useState<unknown>(null);
  const timers = useRef(new Map<string, ReturnType<typeof setTimeout>>());
  const wanted = useRef(new Map<string, boolean>());
  const inflight = useRef(new Map<string, Promise<void>>());

  const latest = useCallback(
    (itemId: string): ShoppingItem | undefined =>
      listId
        ? client
            .getQueryData<ShoppingList>(shoppingKeys.list(householdId, listId))
            ?.items.find((i) => i.id === itemId)
        : undefined,
    [client, householdId, listId],
  );

  const send = useCallback(
    (itemId: string, keepalive = false): Promise<void> => {
      const checked = wanted.current.get(itemId);
      wanted.current.delete(itemId);
      if (checked === undefined) return inflight.current.get(itemId) ?? Promise.resolve();
      const previous = inflight.current.get(itemId) ?? Promise.resolve();
      const run: Promise<void> = previous
        .then(async () => {
          const item = latest(itemId);
          if (!item || (item.status === "checked") === checked) return; // nothing to change
          unwrap(
            await api.PATCH(
              "/api/v1/households/{household_id}/shopping-lists/{list_id}/items/{item_id}",
              {
                params: {
                  path: { household_id: householdId, list_id: item.list_id, item_id: item.id },
                },
                body: { expected_version: item.version, checked },
                ...(keepalive ? { keepalive: true } : {}),
              },
            ),
          );
        })
        .catch((err: unknown) => {
          setError(err);
        })
        .finally(async () => {
          await refreshInventory(client, householdId);
          if (inflight.current.get(itemId) === run) inflight.current.delete(itemId);
          // Keep showing the user's choice while another change for it is pending.
          if (!timers.current.has(itemId) && !wanted.current.has(itemId)) {
            setOverrides((o) =>
              Object.fromEntries(Object.entries(o).filter(([id]) => id !== itemId)),
            );
          }
        });
      inflight.current.set(itemId, run);
      return run;
    },
    [client, householdId, latest],
  );

  const toggle = useCallback(
    (item: ShoppingItem, checked: boolean): void => {
      setError(null);
      setOverrides((o) => ({ ...o, [item.id]: checked }));
      wanted.current.set(item.id, checked);
      clearTimeout(timers.current.get(item.id));
      timers.current.set(
        item.id,
        setTimeout(() => {
          timers.current.delete(item.id);
          void send(item.id);
        }, delayMs),
      );
    },
    [delayMs, send],
  );

  const flushAll = useCallback(
    (keepalive: boolean): Promise<void> => {
      for (const [itemId, timer] of timers.current) {
        clearTimeout(timer);
        timers.current.delete(itemId);
        void send(itemId, keepalive);
      }
      return Promise.all([...inflight.current.values()]).then(() => undefined);
    },
    [send],
  );

  useEffect(() => {
    const onHide = (): void => {
      void flushAll(true);
    };
    window.addEventListener("pagehide", onHide);
    return () => {
      window.removeEventListener("pagehide", onHide);
      void flushAll(false); // leaving the page: send what's pending now
    };
  }, [flushAll]);

  const statusOf = (item: ShoppingItem): Status => {
    const override = overrides[item.id];
    if (override === undefined) return item.status;
    return override ? "checked" : "open";
  };

  return { statusOf, toggle, flush: () => flushAll(false), error };
}

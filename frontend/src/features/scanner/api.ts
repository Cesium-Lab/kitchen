import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schemas } from "../../api/client";
import { unwrap } from "../../api/errors";
import { refreshInventory } from "../inventory/api";
import { useIdempotentMutation } from "../inventory/useIdempotentMutation";

export type ScanSession = Schemas["ScanSessionOut"];
export type ScanItem = Schemas["ScanItemOut"];
export type ScanItemUpdate = Schemas["ScanItemUpdate"];
export type BarcodeLookup = Schemas["BarcodeLookupOut"];

const sessionKey = (hid: string, sid: string) => ["households", hid, "scan-session", sid] as const;

export async function lookupBarcode(
  hid: string,
  code: string,
  format?: Schemas["ScanItemAdd"]["format"],
): Promise<BarcodeLookup> {
  return unwrap(
    await api.GET("/api/v1/households/{household_id}/barcodes/{barcode}", {
      params: { path: { household_id: hid, barcode: code }, query: format ? { format } : {} },
    }),
  );
}

export function useOpenSession(hid: string) {
  return useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/scan-sessions", {
          params: { path: { household_id: hid } },
        }),
      ),
  });
}

export function useScanSession(hid: string, sid: string | null) {
  return useQuery({
    queryKey: sessionKey(hid, sid ?? ""),
    enabled: Boolean(sid),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/scan-sessions/{session_id}", {
          params: { path: { household_id: hid, session_id: sid ?? "" } },
        }),
      ),
  });
}

export function useAddScan(hid: string, sid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (body: Schemas["ScanItemAdd"]) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/scan-sessions/{session_id}/items", {
          params: { path: { household_id: hid, session_id: sid } },
          body,
        }),
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: sessionKey(hid, sid) }),
  });
}

export function useUpdateScan(hid: string, sid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ itemId, body }: { itemId: string; body: ScanItemUpdate }) =>
      unwrap(
        await api.PATCH(
          "/api/v1/households/{household_id}/scan-sessions/{session_id}/items/{item_id}",
          {
            params: { path: { household_id: hid, session_id: sid, item_id: itemId } },
            body,
          },
        ),
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: sessionKey(hid, sid) }),
  });
}

export function useRemoveScan(hid: string, sid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (itemId: string) => {
      unwrap(
        await api.DELETE(
          "/api/v1/households/{household_id}/scan-sessions/{session_id}/items/{item_id}",
          {
            params: { path: { household_id: hid, session_id: sid, item_id: itemId } },
          },
        ),
      );
    },
    onSuccess: () => client.invalidateQueries({ queryKey: sessionKey(hid, sid) }),
  });
}

export function useCommitSession(hid: string, sid: string) {
  const client = useQueryClient();
  return useIdempotentMutation(
    async (_: null, key: string) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/scan-sessions/{session_id}/commit", {
          params: {
            path: { household_id: hid, session_id: sid },
            header: { "Idempotency-Key": key },
          },
        }),
      ),
    async () => {
      await refreshInventory(client, hid);
      await client.invalidateQueries({ queryKey: sessionKey(hid, sid) });
    },
  );
}

export function useAbandonSession(hid: string, sid: string) {
  return useMutation({
    mutationFn: async () => {
      unwrap(
        await api.DELETE("/api/v1/households/{household_id}/scan-sessions/{session_id}", {
          params: { path: { household_id: hid, session_id: sid } },
        }),
      );
    },
  });
}

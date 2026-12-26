import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schemas } from "../../api/client";
import { unwrap } from "../../api/errors";
import { refreshInventory } from "../inventory/api";
import { useIdempotentMutation } from "../inventory/useIdempotentMutation";

export type ShoppingList = Schemas["ShoppingListOut"];
export type ShoppingListSummary = Schemas["ShoppingListSummary"];
export type ShoppingItem = Schemas["ShoppingItemOut"];
export type ItemCreate = Schemas["ItemCreate"];
export type ItemUpdate = Schemas["ItemUpdate"];
export type LowStockItem = Schemas["LowStockItem"];
export type Amount = Schemas["Amount"];
export type AmountUnit = Amount["display_unit"];
export type CheckoutRequest = Schemas["CheckoutRequest"];
export type CheckoutLine = Schemas["CheckoutLine"];
export type CheckoutResponse = Schemas["CheckoutResponse"];
export type Receipt = Schemas["ReceiptOut"];
export type ProductThreshold = Schemas["ProductThresholdOut"];
export type ThresholdSet = Schemas["ThresholdSet"];

/** Under the inventory prefix: any stock change can change low stock and suggestions,
 * and every shopping change refreshes inventory (checkout stocks packages). */
const keys = {
  all: (hid: string) => ["households", hid, "inventory-data", "shopping"] as const,
  lists: (hid: string) => [...keys.all(hid), "lists"] as const,
  list: (hid: string, id: string) => [...keys.all(hid), "list", id] as const,
  suggestions: (hid: string, id: string) => [...keys.all(hid), "suggestions", id] as const,
  purchases: (hid: string) => [...keys.all(hid), "purchases"] as const,
  threshold: (hid: string, productId: string) =>
    [...keys.all(hid), "threshold", productId] as const,
  thresholds: (hid: string) => [...keys.all(hid), "thresholds"] as const,
};

export function useShoppingLists(hid: string) {
  return useQuery({
    queryKey: keys.lists(hid),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/shopping-lists", {
          params: { path: { household_id: hid } },
        }),
      ).items,
  });
}

/** The household's default (first active) list. */
export function useDefaultListId(hid: string): string | null {
  const lists = useShoppingLists(hid);
  return lists.data?.[0]?.id ?? null;
}

export function useCreateList(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (name: string) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/shopping-lists", {
          params: { path: { household_id: hid } },
          body: { name },
        }),
      ),
    onSuccess: () => refreshInventory(client, hid),
  });
}

export function useShoppingList(hid: string, listId: string | null) {
  return useQuery({
    queryKey: keys.list(hid, listId ?? ""),
    enabled: Boolean(listId),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/shopping-lists/{list_id}", {
          params: { path: { household_id: hid, list_id: listId ?? "" } },
        }),
      ),
  });
}

export function useSuggestions(hid: string, listId: string | null) {
  return useQuery({
    queryKey: keys.suggestions(hid, listId ?? ""),
    enabled: Boolean(listId),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/shopping-lists/{list_id}/suggestions", {
          params: { path: { household_id: hid, list_id: listId ?? "" } },
        }),
      ).items,
  });
}

export function useAddItem(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ listId, body }: { listId: string; body: ItemCreate }) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/shopping-lists/{list_id}/items", {
          params: { path: { household_id: hid, list_id: listId } },
          body,
        }),
      ),
    onSuccess: () => refreshInventory(client, hid),
  });
}

export function useUpdateItem(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({
      item,
      body,
    }: {
      item: ShoppingItem;
      body: Omit<ItemUpdate, "expected_version">;
    }) =>
      unwrap(
        await api.PATCH(
          "/api/v1/households/{household_id}/shopping-lists/{list_id}/items/{item_id}",
          {
            params: { path: { household_id: hid, list_id: item.list_id, item_id: item.id } },
            body: { expected_version: item.version, ...body },
          },
        ),
      ),
    // Ticking moves the row at once; a failure restores the previous list.
    onMutate: async ({ item, body }) => {
      if (body.checked === undefined || body.checked === null) return undefined;
      const key = keys.list(hid, item.list_id);
      await client.cancelQueries({ queryKey: key });
      const previous = client.getQueryData<ShoppingList>(key);
      const status: ShoppingItem["status"] = body.checked ? "checked" : "open";
      if (previous) {
        client.setQueryData<ShoppingList>(key, {
          ...previous,
          items: previous.items.map((i) => (i.id === item.id ? { ...i, status } : i)),
        });
      }
      return { key, previous };
    },
    onError: (_error, _vars, context) => {
      if (context?.previous) client.setQueryData(context.key, context.previous);
    },
    // Refresh even on failure: a stale version means someone else changed the list.
    onSettled: () => refreshInventory(client, hid),
  });
}

export function useRemoveItem(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (item: ShoppingItem) => {
      const result = await api.DELETE(
        "/api/v1/households/{household_id}/shopping-lists/{list_id}/items/{item_id}",
        { params: { path: { household_id: hid, list_id: item.list_id, item_id: item.id } } },
      );
      unwrap(result);
    },
    onSettled: () => refreshInventory(client, hid),
  });
}

export function useCheckout(hid: string) {
  const client = useQueryClient();
  return useIdempotentMutation(
    async ({ listId, body }: { listId: string; body: CheckoutRequest }, key: string) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/shopping-lists/{list_id}/checkout", {
          params: {
            path: { household_id: hid, list_id: listId },
            header: { "Idempotency-Key": key },
          },
          body,
        }),
      ),
    () => refreshInventory(client, hid),
  );
}

export function usePurchases(hid: string) {
  return useQuery({
    queryKey: keys.purchases(hid),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/purchases", {
          params: { path: { household_id: hid }, query: { limit: 10 } },
        }),
      ).items,
  });
}

export function useThreshold(hid: string, productId: string) {
  return useQuery({
    queryKey: keys.threshold(hid, productId),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/products/{product_id}/threshold", {
          params: { path: { household_id: hid, product_id: productId } },
        }),
      ),
  });
}

export function useThresholds(hid: string) {
  return useQuery({
    queryKey: keys.thresholds(hid),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/thresholds", {
          params: { path: { household_id: hid } },
        }),
      ).items,
  });
}

export function useSetThreshold(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ productId, body }: { productId: string; body: ThresholdSet }) =>
      unwrap(
        await api.PUT("/api/v1/households/{household_id}/products/{product_id}/threshold", {
          params: { path: { household_id: hid, product_id: productId } },
          body,
        }),
      ),
    onSuccess: () => refreshInventory(client, hid),
  });
}

export function useDeleteThreshold(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (productId: string) => {
      unwrap(
        await api.DELETE("/api/v1/households/{household_id}/products/{product_id}/threshold", {
          params: { path: { household_id: hid, product_id: productId } },
        }),
      );
    },
    onSuccess: () => refreshInventory(client, hid),
  });
}

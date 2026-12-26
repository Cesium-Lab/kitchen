import { useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { api, type Schemas } from "../../api/client";
import type { paths } from "../../api/schema";
import { unwrap } from "../../api/errors";
import { useIdempotentMutation } from "./useIdempotentMutation";

export type Product = Schemas["ProductOut"];
export type ProductCreate = Schemas["ProductCreate"];
export type ProductUpdate = Schemas["ProductUpdate"];
export type Batch = Schemas["BatchOut"];
export type InventoryRow = Schemas["InventoryRow"];
export type StockEvent = Schemas["EventOut"];
export type StockInRequest = Schemas["StockInRequest"];
export type RemoveRequest = Schemas["RemoveRequest"];
export type MoveRequest = Schemas["MoveRequest"];
export type CorrectRequest = Schemas["CorrectRequest"];
export type BatchUpdate = Schemas["BatchUpdate"];

export type InventorySort = NonNullable<
  NonNullable<
    NonNullable<
      paths["/api/v1/households/{household_id}/inventory"]["get"]["parameters"]["query"]
    >["sort"]
  >
>;

export type InventoryFilters = {
  search?: string;
  location_id?: string[];
  category_id?: string[];
  expiry?: Batch["expiry_bucket"][];
  sort?: InventorySort;
};

const keys = {
  all: (hid: string) => ["households", hid, "inventory-data"] as const,
  inventory: (hid: string, f: InventoryFilters) => [...keys.all(hid), "rows", f] as const,
  product: (hid: string, id: string) => [...keys.all(hid), "product", id] as const,
  products: (hid: string, search: string) => [...keys.all(hid), "products", search] as const,
  batches: (hid: string, productId: string) => [...keys.all(hid), "batches", productId] as const,
  events: (hid: string, productId: string) => [...keys.all(hid), "events", productId] as const,
};

/** Any stock change can affect rows, packages and history: refresh them all. */
function invalidateInventory(client: QueryClient, hid: string): Promise<void> {
  return client.invalidateQueries({ queryKey: keys.all(hid) });
}

export function useInventory(hid: string, filters: InventoryFilters) {
  return useQuery({
    queryKey: keys.inventory(hid, filters),
    queryFn: async () => {
      const rows: InventoryRow[] = [];
      let cursor: string | null = null;
      for (;;) {
        const page: Schemas["InventoryPage"] = unwrap(
          await api.GET("/api/v1/households/{household_id}/inventory", {
            params: {
              path: { household_id: hid },
              query: {
                ...(filters.search ? { search: filters.search } : {}),
                ...(filters.location_id?.length ? { location_id: filters.location_id } : {}),
                ...(filters.category_id?.length ? { category_id: filters.category_id } : {}),
                ...(filters.expiry?.length ? { expiry: filters.expiry } : {}),
                sort: filters.sort ?? "expiry",
                limit: 100,
                cursor,
              },
            },
          }),
        );
        rows.push(...page.items);
        if (page.next_cursor === null) return { rows, today: page.today };
        cursor = page.next_cursor;
      }
    },
  });
}

export function useProduct(hid: string, productId: string | null) {
  return useQuery({
    queryKey: keys.product(hid, productId ?? ""),
    enabled: Boolean(productId),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/products/{product_id}", {
          params: { path: { household_id: hid, product_id: productId ?? "" } },
        }),
      ),
  });
}

/** Every saved (non-archived) product, A–Z, for the add-groceries dropdown. */
export function useAllProducts(hid: string) {
  return useQuery({
    queryKey: [...keys.all(hid), "all-products"] as const,
    queryFn: async () => {
      const products: Product[] = [];
      let cursor: string | null = null;
      for (;;) {
        const page: Schemas["ProductPage"] = unwrap(
          await api.GET("/api/v1/households/{household_id}/products", {
            params: { path: { household_id: hid }, query: { limit: 100, cursor } },
          }),
        );
        products.push(...page.items);
        if (page.next_cursor === null) return products;
        cursor = page.next_cursor;
      }
    },
  });
}

export function useProductSearch(hid: string, search: string) {
  return useQuery({
    queryKey: keys.products(hid, search),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/products", {
          params: {
            path: { household_id: hid },
            query: { limit: 20, ...(search ? { search } : {}) },
          },
        }),
      ).items,
  });
}

export function useProductBatches(hid: string, productId: string) {
  return useQuery({
    queryKey: keys.batches(hid, productId),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/batches", {
          params: { path: { household_id: hid }, query: { product_id: productId, limit: 100 } },
        }),
      ).items,
  });
}

export function useProductEvents(hid: string, productId: string) {
  return useQuery({
    queryKey: keys.events(hid, productId),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/events", {
          params: { path: { household_id: hid }, query: { product_id: productId, limit: 50 } },
        }),
      ).items,
  });
}

export function useCreateProduct(hid: string) {
  const client = useQueryClient();
  return useIdempotentMutation(
    async (body: ProductCreate) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/products", {
          params: { path: { household_id: hid } },
          body,
        }),
      ),
    () => invalidateInventory(client, hid),
  );
}

export function useUpdateProduct(hid: string, productId: string) {
  const client = useQueryClient();
  return useIdempotentMutation(
    async (body: ProductUpdate) =>
      unwrap(
        await api.PATCH("/api/v1/households/{household_id}/products/{product_id}", {
          params: { path: { household_id: hid, product_id: productId } },
          body,
        }),
      ),
    () => invalidateInventory(client, hid),
  );
}

export function useStockIn(hid: string) {
  const client = useQueryClient();
  return useIdempotentMutation(
    async (body: StockInRequest, key: string) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/batches", {
          params: { path: { household_id: hid }, header: { "Idempotency-Key": key } },
          body,
        }),
      ),
    () => invalidateInventory(client, hid),
  );
}

type BatchVars<T> = { batchId: string; body: T };

export function useConsume(hid: string) {
  const client = useQueryClient();
  return useIdempotentMutation(
    async ({ batchId, body }: BatchVars<RemoveRequest>, key: string) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/batches/{batch_id}/consume", {
          params: {
            path: { household_id: hid, batch_id: batchId },
            header: { "Idempotency-Key": key },
          },
          body,
        }),
      ),
    () => invalidateInventory(client, hid),
  );
}

export function useDiscard(hid: string) {
  const client = useQueryClient();
  return useIdempotentMutation(
    async ({ batchId, body }: BatchVars<RemoveRequest>, key: string) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/batches/{batch_id}/discard", {
          params: {
            path: { household_id: hid, batch_id: batchId },
            header: { "Idempotency-Key": key },
          },
          body,
        }),
      ),
    () => invalidateInventory(client, hid),
  );
}

export function useMove(hid: string) {
  const client = useQueryClient();
  return useIdempotentMutation(
    async ({ batchId, body }: BatchVars<MoveRequest>, key: string) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/batches/{batch_id}/move", {
          params: {
            path: { household_id: hid, batch_id: batchId },
            header: { "Idempotency-Key": key },
          },
          body,
        }),
      ),
    () => invalidateInventory(client, hid),
  );
}

export function useCorrect(hid: string) {
  const client = useQueryClient();
  return useIdempotentMutation(
    async ({ batchId, body }: BatchVars<CorrectRequest>, key: string) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/batches/{batch_id}/correct", {
          params: {
            path: { household_id: hid, batch_id: batchId },
            header: { "Idempotency-Key": key },
          },
          body,
        }),
      ),
    () => invalidateInventory(client, hid),
  );
}

export function useUpdateBatch(hid: string) {
  const client = useQueryClient();
  return useIdempotentMutation(
    async ({ batchId, body }: BatchVars<BatchUpdate>) =>
      unwrap(
        await api.PATCH("/api/v1/households/{household_id}/batches/{batch_id}", {
          params: { path: { household_id: hid, batch_id: batchId } },
          body,
        }),
      ),
    () => invalidateInventory(client, hid),
  );
}

export function refreshInventory(client: QueryClient, hid: string): Promise<void> {
  return invalidateInventory(client, hid);
}

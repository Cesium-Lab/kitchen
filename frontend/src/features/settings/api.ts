import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schemas } from "../../api/client";
import { unwrap } from "../../api/errors";
import { ME_QUERY_KEY } from "../auth/session";

export type Household = Schemas["HouseholdOut"];
export type HouseholdUpdate = Schemas["HouseholdUpdate"];
export type Location = Schemas["LocationOut"];
export type LocationKind = Location["kind"];
export type Category = Schemas["CategoryOut"];

export const LOCATION_KINDS: { value: LocationKind; label: string }[] = [
  { value: "fridge", label: "Fridge" },
  { value: "freezer", label: "Freezer" },
  { value: "pantry", label: "Pantry" },
  { value: "counter", label: "Counter" },
  { value: "other", label: "Other" },
];

const keys = {
  household: (hid: string) => ["households", hid] as const,
  locations: (hid: string) => ["households", hid, "locations"] as const,
  categories: (hid: string) => ["households", hid, "categories"] as const,
};

/** Follow next_cursor until exhausted (catalog lists are small; 100 per page). */
async function fetchAll<T>(
  page: (cursor: string | undefined) => Promise<{ items: T[]; next_cursor: string | null }>,
): Promise<T[]> {
  const items: T[] = [];
  let cursor: string | undefined;
  for (;;) {
    const result = await page(cursor);
    items.push(...result.items);
    if (result.next_cursor === null) return items;
    cursor = result.next_cursor;
  }
}

// ---- household ---------------------------------------------------------------------

export function useHouseholdSettings(hid: string) {
  return useQuery({
    queryKey: keys.household(hid),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}", {
          params: { path: { household_id: hid } },
        }),
      ),
  });
}

export function useUpdateHousehold(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (body: HouseholdUpdate) =>
      unwrap(
        await api.PATCH("/api/v1/households/{household_id}", {
          params: { path: { household_id: hid } },
          body,
        }),
      ),
    onSuccess: (household) => {
      client.setQueryData(keys.household(hid), household);
      // The household name also appears in the membership list.
      void client.invalidateQueries({ queryKey: ME_QUERY_KEY });
    },
  });
}

// ---- locations ---------------------------------------------------------------------

export function useLocations(hid: string) {
  return useQuery({
    queryKey: keys.locations(hid),
    queryFn: () =>
      fetchAll(async (cursor) =>
        unwrap(
          await api.GET("/api/v1/households/{household_id}/locations", {
            params: { path: { household_id: hid }, query: { limit: 100, cursor: cursor ?? null } },
          }),
        ),
      ),
  });
}

export function useCreateLocation(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (body: { name: string; kind: LocationKind }) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/locations", {
          params: { path: { household_id: hid } },
          body,
        }),
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.locations(hid) }),
  });
}

export function useUpdateLocation(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, ...body }: { id: string; name?: string; kind?: LocationKind }) =>
      unwrap(
        await api.PATCH("/api/v1/households/{household_id}/locations/{location_id}", {
          params: { path: { household_id: hid, location_id: id } },
          body,
        }),
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.locations(hid) }),
  });
}

export function useArchiveLocation(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      unwrap(
        await api.DELETE("/api/v1/households/{household_id}/locations/{location_id}", {
          params: { path: { household_id: hid, location_id: id } },
        }),
      );
    },
    onSuccess: () => client.invalidateQueries({ queryKey: keys.locations(hid) }),
  });
}

// ---- categories --------------------------------------------------------------------

export function useCategories(hid: string) {
  return useQuery({
    queryKey: keys.categories(hid),
    queryFn: () =>
      fetchAll(async (cursor) =>
        unwrap(
          await api.GET("/api/v1/households/{household_id}/categories", {
            params: { path: { household_id: hid }, query: { limit: 100, cursor: cursor ?? null } },
          }),
        ),
      ),
  });
}

export function useCreateCategory(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (body: { name: string }) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/categories", {
          params: { path: { household_id: hid } },
          body,
        }),
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.categories(hid) }),
  });
}

export function useUpdateCategory(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, name }: { id: string; name: string }) =>
      unwrap(
        await api.PATCH("/api/v1/households/{household_id}/categories/{category_id}", {
          params: { path: { household_id: hid, category_id: id } },
          body: { name },
        }),
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.categories(hid) }),
  });
}

export function useArchiveCategory(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      unwrap(
        await api.DELETE("/api/v1/households/{household_id}/categories/{category_id}", {
          params: { path: { household_id: hid, category_id: id } },
        }),
      );
    },
    onSuccess: () => client.invalidateQueries({ queryKey: keys.categories(hid) }),
  });
}

import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { api, type Schemas } from "../../api/client";
import { unwrap } from "../../api/errors";
import { refreshInventory } from "../inventory/api";
import { useIdempotentMutation } from "../inventory/useIdempotentMutation";

export type Dashboard = Schemas["DashboardOut"];
export type Reminder = Schemas["ReminderOut"];
export type FoodFind = Schemas["FoodFindOut"];
export type LeftoverCreate = Schemas["LeftoverCreate"];
export type FoodFindCreate = Schemas["FoodFindCreate"];

export const captureKeys = {
  dashboard: (hid: string) => ["households", hid, "inventory-data", "dashboard"] as const,
  reminders: (hid: string) => ["households", hid, "inventory-data", "reminders"] as const,
  finds: (hid: string, scope: string) => ["households", hid, "food-finds", scope] as const,
};

export function useDashboard(hid: string) {
  return useQuery({
    queryKey: captureKeys.dashboard(hid),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/dashboard", {
          params: { path: { household_id: hid } },
        }),
      ),
  });
}

/** Due-reminder count for the Home nav badge. Shares the inventory cache prefix, so any
 * stock change refreshes it. */
export function useReminders(hid: string) {
  return useQuery({
    queryKey: captureKeys.reminders(hid),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/reminders", {
          params: { path: { household_id: hid } },
        }),
      ),
    refetchInterval: 5 * 60_000, // the date can roll over while the app is open
  });
}

export function useAddLeftover(hid: string) {
  const client = useQueryClient();
  return useIdempotentMutation(
    async (body: LeftoverCreate, key: string) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/leftovers", {
          params: { path: { household_id: hid }, header: { "Idempotency-Key": key } },
          body,
        }),
      ),
    () => refreshInventory(client, hid),
  );
}

export function useFoodFinds(hid: string, scope: "upcoming" | "recent") {
  return useQuery({
    queryKey: captureKeys.finds(hid, scope),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/food-finds", {
          params: { path: { household_id: hid }, query: { scope } },
        }),
      ).items,
  });
}

function refreshFinds(client: QueryClient, hid: string): Promise<void> {
  return Promise.all([
    client.invalidateQueries({ queryKey: ["households", hid, "food-finds"] }),
    client.invalidateQueries({ queryKey: captureKeys.dashboard(hid) }),
  ]).then(() => undefined);
}

export function useCreateFind(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (body: FoodFindCreate) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/food-finds", {
          params: { path: { household_id: hid } },
          body,
        }),
      ),
    onSuccess: () => refreshFinds(client, hid),
  });
}

export function useUpdateFind(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id: string; body: Schemas["FoodFindUpdate"] }) =>
      unwrap(
        await api.PATCH("/api/v1/households/{household_id}/food-finds/{find_id}", {
          params: { path: { household_id: hid, find_id: id } },
          body,
        }),
      ),
    onSuccess: () => refreshFinds(client, hid),
  });
}

export function useArchiveFind(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      unwrap(
        await api.DELETE("/api/v1/households/{household_id}/food-finds/{find_id}", {
          params: { path: { household_id: hid, find_id: id } },
        }),
      );
    },
    onSuccess: () => refreshFinds(client, hid),
  });
}

export type FoodFindImage = Schemas["FoodFindImageOut"];

export async function uploadFindImage(
  hid: string,
  findId: string,
  photo: Blob,
): Promise<FoodFindImage> {
  return unwrap(
    await api.POST("/api/v1/households/{household_id}/food-finds/{find_id}/images", {
      params: { path: { household_id: hid, find_id: findId } },
      // The generated type models the multipart file as a string; send the Blob.
      body: { file: photo as unknown as string },
      bodySerializer: (body) => {
        const form = new FormData();
        form.append("file", body.file as unknown as Blob, "photo.jpg");
        return form;
      },
    }),
  );
}

export function useUploadFindImage(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ findId, photo }: { findId: string; photo: Blob }) =>
      uploadFindImage(hid, findId, photo),
    onSuccess: () => refreshFinds(client, hid),
  });
}

export function useDeleteFindImage(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ findId, imageId }: { findId: string; imageId: string }) => {
      unwrap(
        await api.DELETE(
          "/api/v1/households/{household_id}/food-finds/{find_id}/images/{image_id}",
          {
            params: { path: { household_id: hid, find_id: findId, image_id: imageId } },
          },
        ),
      );
    },
    onSuccess: () => refreshFinds(client, hid),
  });
}

import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { api, type Schemas } from "../../api/client";
import { unwrap } from "../../api/errors";

export type Trip = Schemas["ReceiptOut"];
export type TripImage = Schemas["ReceiptImageOut"];
export type TripUpdate = Schemas["ReceiptUpdate"];

/** Receipts keep more pixels than food photos so small print stays legible. */
export const RECEIPT_MAX_EDGE = 2400;

/** Under the shopping prefix, so a checkout (which creates a trip) refreshes them too. */
const keys = {
  all: (hid: string) => ["households", hid, "inventory-data", "shopping", "trips"] as const,
  list: (hid: string) => [...keys.all(hid), "list"] as const,
  trip: (hid: string, id: string) => [...keys.all(hid), "trip", id] as const,
};

function refreshTrips(client: QueryClient, hid: string): Promise<void> {
  // Also the shopping page's recent-trips list.
  return client.invalidateQueries({ queryKey: ["households", hid, "inventory-data", "shopping"] });
}

export function useTrips(hid: string) {
  return useQuery({
    queryKey: keys.list(hid),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/purchases", {
          params: { path: { household_id: hid }, query: { limit: 50 } },
        }),
      ).items,
  });
}

export function useTrip(hid: string, id: string) {
  return useQuery({
    queryKey: keys.trip(hid, id),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/households/{household_id}/purchases/{receipt_id}", {
          params: { path: { household_id: hid, receipt_id: id } },
        }),
      ),
  });
}

export function useUpdateTrip(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id: string; body: TripUpdate }) =>
      unwrap(
        await api.PATCH("/api/v1/households/{household_id}/purchases/{receipt_id}", {
          params: { path: { household_id: hid, receipt_id: id } },
          body,
        }),
      ),
    onSuccess: () => refreshTrips(client, hid),
  });
}

export async function uploadReceiptImage(
  hid: string,
  tripId: string,
  photo: Blob,
): Promise<TripImage> {
  return unwrap(
    await api.POST("/api/v1/households/{household_id}/purchases/{receipt_id}/images", {
      params: { path: { household_id: hid, receipt_id: tripId } },
      // The generated type models the multipart file as a string; send the Blob.
      body: { file: photo as unknown as string },
      bodySerializer: (body) => {
        const form = new FormData();
        form.append("file", body.file as unknown as Blob, "receipt.jpg");
        return form;
      },
    }),
  );
}

export function useUploadReceipt(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ tripId, photo }: { tripId: string; photo: Blob }) =>
      uploadReceiptImage(hid, tripId, photo),
    onSuccess: () => refreshTrips(client, hid),
  });
}

export function useDeleteReceipt(hid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ tripId, imageId }: { tripId: string; imageId: string }) => {
      unwrap(
        await api.DELETE(
          "/api/v1/households/{household_id}/purchases/{receipt_id}/images/{image_id}",
          { params: { path: { household_id: hid, receipt_id: tripId, image_id: imageId } } },
        ),
      );
    },
    onSuccess: () => refreshTrips(client, hid),
  });
}

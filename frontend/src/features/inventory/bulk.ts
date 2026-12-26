import { api } from "../../api/client";
import { ApiRequestError, unwrap } from "../../api/errors";
import type { Batch } from "./api";

export type BulkResult = { done: number; failed: number; messages: string[] };

/** Run one stock action per package with its own idempotency key. Each package change
 * is atomic on the server; a package that changed meanwhile (stale version) is skipped
 * and reported instead of overwritten. */
async function each(
  packages: Batch[],
  run: (pkg: Batch, key: string) => Promise<unknown>,
): Promise<BulkResult> {
  const result: BulkResult = { done: 0, failed: 0, messages: [] };
  for (const pkg of packages) {
    try {
      await run(pkg, crypto.randomUUID());
      result.done += 1;
    } catch (error) {
      result.failed += 1;
      const message =
        error instanceof ApiRequestError ? error.message : "Couldn't reach the Kitchen server.";
      if (!result.messages.includes(message)) result.messages.push(message);
    }
  }
  return result;
}

function whole(pkg: Batch): { all_remaining: true } | { close_unknown: true } {
  return pkg.quantity_mode === "unknown" ? { close_unknown: true } : { all_remaining: true };
}

export function markUsedUp(hid: string, packages: Batch[]): Promise<BulkResult> {
  return each(packages, async (pkg, key) =>
    unwrap(
      await api.POST("/api/v1/households/{household_id}/batches/{batch_id}/consume", {
        params: {
          path: { household_id: hid, batch_id: pkg.id },
          header: { "Idempotency-Key": key },
        },
        body: { expected_version: pkg.version, ...whole(pkg) },
      }),
    ),
  );
}

export function discardAll(hid: string, packages: Batch[], reason: string): Promise<BulkResult> {
  return each(packages, async (pkg, key) =>
    unwrap(
      await api.POST("/api/v1/households/{household_id}/batches/{batch_id}/discard", {
        params: {
          path: { household_id: hid, batch_id: pkg.id },
          header: { "Idempotency-Key": key },
        },
        body: { expected_version: pkg.version, ...whole(pkg), reason },
      }),
    ),
  );
}

/** Packages already in the destination are left alone (not counted as failures). */
export function moveAll(hid: string, packages: Batch[], destination: string): Promise<BulkResult> {
  return each(
    packages.filter((p) => p.location_id !== destination),
    async (pkg, key) =>
      unwrap(
        await api.POST("/api/v1/households/{household_id}/batches/{batch_id}/move", {
          params: {
            path: { household_id: hid, batch_id: pkg.id },
            header: { "Idempotency-Key": key },
          },
          body: {
            expected_version: pkg.version,
            destination_location_id: destination,
            all_remaining: true,
          },
        }),
      ),
  );
}

/** Add each product to the list; ones already on it count as done. */
export function addAllToList(
  hid: string,
  listId: string,
  productIds: string[],
): Promise<BulkResult & { already: number }> {
  let already = 0;
  return each(
    productIds.map((id) => ({ id }) as Batch),
    async (p) => {
      try {
        return unwrap(
          await api.POST("/api/v1/households/{household_id}/shopping-lists/{list_id}/items", {
            params: { path: { household_id: hid, list_id: listId } },
            body: { product_id: p.id },
          }),
        );
      } catch (error) {
        if (error instanceof ApiRequestError && error.code === "ALREADY_EXISTS") {
          already += 1;
          return null;
        }
        throw error;
      }
    },
  ).then((r) => ({ ...r, already }));
}

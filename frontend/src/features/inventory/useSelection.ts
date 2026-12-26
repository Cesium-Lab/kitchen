import { useCallback, useMemo, useRef, useState } from "react";

import type { InventoryRow } from "./api";

/** Selection like the Heart inbox: products are entries, packages are their attachments.
 * Selecting a product ticks all its packages; packages can then be unticked one by one. */
export type Selection = {
  /** product id -> ticked package ids (a product with none ticked is not in the map). */
  picked: Map<string, Set<string>>;
  state: (row: InventoryRow) => "all" | "some" | "none";
  isPackagePicked: (productId: string, packageId: string) => boolean;
  toggleProduct: (row: InventoryRow) => void;
  setProduct: (row: InventoryRow, on: boolean) => void;
  togglePackage: (row: InventoryRow, packageId: string) => void;
  /** Shift-click: select every row between the last clicked one and this one. */
  range: (rows: InventoryRow[], to: InventoryRow) => void;
  selectAll: (rows: InventoryRow[]) => void;
  clear: () => void;
  productCount: number;
  packageCount: number;
  any: boolean;
};

export function useSelection(): Selection {
  const [picked, setPicked] = useState<Map<string, Set<string>>>(() => new Map());
  const last = useRef<string | null>(null);

  const update = useCallback((fn: (next: Map<string, Set<string>>) => void): void => {
    setPicked((current) => {
      const next = new Map([...current].map(([k, v]) => [k, new Set(v)]));
      fn(next);
      for (const [k, v] of next) if (v.size === 0) next.delete(k);
      return next;
    });
  }, []);

  const state = useCallback(
    (row: InventoryRow): "all" | "some" | "none" => {
      const set = picked.get(row.product.id);
      if (!set?.size) return "none";
      return set.size >= row.packages.length ? "all" : "some";
    },
    [picked],
  );

  const setProduct = useCallback(
    (row: InventoryRow, on: boolean): void => {
      last.current = row.product.id;
      update((next) => {
        if (on) next.set(row.product.id, new Set(row.packages.map((p) => p.id)));
        else next.delete(row.product.id);
      });
    },
    [update],
  );

  const toggleProduct = useCallback(
    (row: InventoryRow): void => {
      // A partly ticked product (some packages unticked) is cleared, like the inbox.
      setProduct(row, state(row) === "none");
    },
    [setProduct, state],
  );

  const togglePackage = useCallback(
    (row: InventoryRow, packageId: string): void => {
      last.current = row.product.id;
      update((next) => {
        const set = next.get(row.product.id) ?? new Set<string>();
        if (set.has(packageId)) set.delete(packageId);
        else set.add(packageId);
        next.set(row.product.id, set);
      });
    },
    [update],
  );

  const range = useCallback(
    (rows: InventoryRow[], to: InventoryRow): void => {
      const from = rows.findIndex((r) => r.product.id === last.current);
      const end = rows.findIndex((r) => r.product.id === to.product.id);
      if (from < 0 || end < 0) {
        setProduct(to, true);
        return;
      }
      const [a, b] = from < end ? [from, end] : [end, from];
      update((next) => {
        for (const r of rows.slice(a, b + 1)) {
          next.set(r.product.id, new Set(r.packages.map((p) => p.id)));
        }
      });
      last.current = to.product.id;
    },
    [setProduct, update],
  );

  const selectAll = useCallback(
    (rows: InventoryRow[]): void => {
      update((next) => {
        for (const r of rows) next.set(r.product.id, new Set(r.packages.map((p) => p.id)));
      });
    },
    [update],
  );

  const clear = useCallback((): void => {
    last.current = null;
    setPicked(new Map());
  }, []);

  return useMemo(() => {
    let packageCount = 0;
    for (const set of picked.values()) packageCount += set.size;
    return {
      picked,
      state,
      isPackagePicked: (productId: string, packageId: string) =>
        picked.get(productId)?.has(packageId) ?? false,
      toggleProduct,
      setProduct,
      togglePackage,
      range,
      selectAll,
      clear,
      productCount: picked.size,
      packageCount,
      any: picked.size > 0,
    };
  }, [picked, state, toggleProduct, setProduct, togglePackage, range, selectAll, clear]);
}

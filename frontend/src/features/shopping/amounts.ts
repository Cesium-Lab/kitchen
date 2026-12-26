import type { Product } from "../inventory/api";
import { fromMicro, toMicro, trim } from "../inventory/decimal";
import {
  formatAmount as formatBaseAmount,
  formatFraction,
  pluralize,
  UNIT_OPTIONS,
  type BaseUnit,
  type InputUnit,
} from "../inventory/format";
import type { Amount, AmountUnit, ShoppingItem } from "./api";

export type UnitChoice = { value: AmountUnit; label: string };

const ALL_UNITS: UnitChoice[] = [
  ...UNIT_OPTIONS.each,
  ...UNIT_OPTIONS.g.filter((u) => u.value !== "mg"),
  ...UNIT_OPTIONS.ml,
];

/** Units offered for an amount: packages first when the product has a size, then the
 * units of its dimension. Free-text items can use any unit. */
export function unitChoices(product: Product | null | undefined): UnitChoice[] {
  if (!product) return ALL_UNITS;
  const own = UNIT_OPTIONS[product.base_unit];
  if (!product.package_quantity) return own;
  return [{ value: "package", label: pluralize(product.package_label ?? "package", 2) }, ...own];
}

export function defaultUnit(product: Product | null | undefined): AmountUnit {
  if (!product) return "each";
  return product.package_quantity ? "package" : product.base_unit;
}

const UNIT_TEXT: Partial<Record<AmountUnit, string>> = { l: "L" };

/** "2 cartons", "1.5 L", "6" (counts have no unit word). */
export function formatAmount(amount: Amount, packageLabel?: string | null): string {
  const n = amount.display_quantity;
  if (amount.display_unit === "package") {
    return `${n} ${pluralize(packageLabel ?? "package", Number(n))}`;
  }
  if (amount.display_unit === "each") return n;
  return `${n} ${UNIT_TEXT[amount.display_unit] ?? amount.display_unit}`;
}

/** Text for an item's amount, including partial progress ("6 of 12 left"). */
export function itemAmountText(item: ShoppingItem, packageLabel?: string | null): string | null {
  if (!item.target) return null;
  const target = formatAmount(item.target, packageLabel);
  if (item.purchased && item.remaining) {
    return `${formatAmount(item.remaining, packageLabel)} of ${target} left`;
  }
  return target;
}

export type LinePrefill = {
  quantity: string;
  unit: InputUnit;
  packageCount: number;
};

function ceilDiv(a: bigint, b: bigint): bigint {
  return (a + b - 1n) / b;
}

/** What the checkout form starts with for an item: what's left to buy, as whole
 * packages when the product has a size, else in the base unit. */
export function linePrefill(item: ShoppingItem, product: Product | null | undefined): LinePrefill {
  const base: BaseUnit = product?.base_unit ?? item.target?.unit ?? "each";
  const left = item.remaining ?? (item.purchased ? null : item.target);
  const size = product?.package_quantity ?? null;
  if (size && toMicro(size) > 0n) {
    const count = left && left.unit === base ? ceilDiv(toMicro(left.quantity), toMicro(size)) : 1n;
    return { quantity: trim(size), unit: base, packageCount: Number(count > 0n ? count : 1n) };
  }
  if (left && left.unit === base) {
    return { quantity: fromMicro(toMicro(left.quantity)), unit: base, packageCount: 1 };
  }
  return { quantity: base === "each" ? "1" : "", unit: base, packageCount: 1 };
}

/** "have" text for a stock level: in packages when the threshold is, else in a sensible
 * base-unit format ("1.5 kg"). */
export function stockText(
  measured: string,
  unit: BaseUnit,
  min: Amount,
  label?: string | null,
): string {
  const shown = Number(min.display_quantity);
  if (min.display_unit === "package" && shown > 0) {
    const perPackage = Number(min.quantity) / shown;
    const packages = Math.round((Number(measured) / perPackage) * 4) / 4;
    return `${formatFraction(String(packages))} ${pluralize(label ?? "package", packages)}`;
  }
  return formatBaseAmount(measured, unit);
}

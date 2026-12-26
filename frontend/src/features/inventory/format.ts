import type { Schemas } from "../../api/client";
import { trim } from "./decimal";

export type BaseUnit = "each" | "g" | "ml";
export type InputUnit = NonNullable<Schemas["StockInRequest"]["unit"]>;
export type ExpiryBucket = Schemas["BatchOut"]["expiry_bucket"];

export const UNIT_OPTIONS: Record<BaseUnit, { value: InputUnit; label: string }[]> = {
  each: [{ value: "each", label: "count" }],
  g: [
    { value: "g", label: "g" },
    { value: "kg", label: "kg" },
    { value: "oz", label: "oz" },
    { value: "lb", label: "lb" },
    { value: "mg", label: "mg" },
  ],
  ml: [
    { value: "ml", label: "ml" },
    { value: "l", label: "L" },
    { value: "cup", label: "cup" },
    { value: "tbsp", label: "tbsp" },
    { value: "tsp", label: "tsp" },
  ],
};

export const BASE_UNIT_LABELS: Record<BaseUnit, string> = {
  each: "Count (each)",
  g: "Weight (grams)",
  ml: "Volume (millilitres)",
};

function round(value: number, digits: number): string {
  return Number(value.toFixed(digits)).toString();
}

/** Human amount in a sensible unit: 1500 g -> "1.5 kg", 250 ml -> "250 ml", 3 each -> "3". */
export function formatAmount(quantity: string, unit: BaseUnit): string {
  const value = Number(quantity);
  if (unit === "each") return trim(quantity);
  const big = unit === "g" ? "kg" : "L";
  if (value >= 1000) return `${round(value / 1000, 2)} ${big}`;
  return `${round(value, value < 10 ? 2 : 0)} ${unit}`;
}

export function formatQuantity(
  quantity: string | null,
  unit: BaseUnit,
  estimated: boolean,
): string {
  if (quantity === null) return "Amount unknown";
  const amount = formatAmount(quantity, unit);
  return estimated ? `about ${amount}` : amount;
}

const FRACTIONS: Record<string, string> = { "25": "¼", "5": "½", "75": "¾" };

/** "1.5" -> "1½", "0.25" -> "¼", "2" -> "2". */
export function formatFraction(value: string): string {
  const [whole = "0", frac = ""] = value.split(".");
  const glyph = FRACTIONS[frac] ?? "";
  if (!glyph) return whole;
  return whole === "0" ? glyph : `${whole}${glyph}`;
}

export function pluralize(label: string, count: number): string {
  if (count === 1) return label;
  return /(s|x|z|ch|sh)$/i.test(label) ? `${label}es` : `${label}s`;
}

/** "about 1½ bags" from approx_packages "1.5" and label "bag". */
export function formatPackages(approx: string, label: string | null): string {
  const count = Number(approx);
  const noun = pluralize(label ?? "package", count);
  return `about ${formatFraction(approx)} ${noun}`;
}

const DATE_FORMAT = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" });

export function formatDate(isoDate: string): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  return DATE_FORMAT.format(new Date(y ?? 1970, (m ?? 1) - 1, d ?? 1));
}

/** Text label for expiry (never colour alone). Planning aid, not a safety statement. */
export function expiryLabel(
  bucket: ExpiryBucket,
  days: number | null,
  expiresOn: string | null,
): string {
  if (bucket === "unknown" || days === null || expiresOn === null) return "No expiry date";
  if (days < 0) {
    const ago = -days;
    return `Past date (${String(ago)} day${ago === 1 ? "" : "s"} ago)`;
  }
  if (days === 0) return "Date is today";
  if (days === 1) return "Date is tomorrow";
  if (bucket === "within_3_days" || bucket === "within_warning")
    return `Date in ${String(days)} days`;
  return `Date ${formatDate(expiresOn)}`;
}

export const EXPIRY_TONE: Record<ExpiryBucket, string> = {
  past: "text-danger",
  today: "text-danger",
  within_3_days: "text-warning",
  within_warning: "text-warning",
  later: "text-text-muted",
  unknown: "text-text-muted",
};

export const EXPIRY_FILTERS: { value: ExpiryBucket; label: string }[] = [
  { value: "past", label: "Past date" },
  { value: "today", label: "Today" },
  { value: "within_3_days", label: "Next 3 days" },
  { value: "within_warning", label: "Soon" },
  { value: "later", label: "Later" },
  { value: "unknown", label: "No date" },
];

/** Short relative date for compact rows: "today", "in 3 days", "2 days ago", "Mar 5".
 * Always paired with a coloured dot (EXPIRY_DOT), never colour alone. */
export function relativeExpiry(days: number | null, expiresOn: string | null): string {
  if (days === null || expiresOn === null) return "no date";
  if (days === 0) return "today";
  if (days === 1) return "tomorrow";
  if (days === -1) return "yesterday";
  if (days < 0) return `${String(-days)} days ago`;
  if (days <= 30) return `in ${String(days)} days`;
  return formatDate(expiresOn);
}

export const EXPIRY_DOT: Record<ExpiryBucket, string> = {
  past: "bg-danger",
  today: "bg-danger",
  within_3_days: "bg-warning",
  within_warning: "bg-warning",
  later: "bg-accent",
  unknown: "bg-border",
};

import { describe, expect, it } from "vitest";

import { fromMicro, half, isValidQuantity, toMicro, trim } from "../src/features/inventory/decimal";
import { describeEvent } from "../src/features/inventory/events";
import {
  expiryLabel,
  formatAmount,
  formatFraction,
  formatPackages,
  formatQuantity,
  pluralize,
} from "../src/features/inventory/format";

describe("decimal", () => {
  it("round-trips six-decimal strings exactly", () => {
    expect(fromMicro(toMicro("1500.000000"))).toBe("1500");
    expect(fromMicro(toMicro("0.000001"))).toBe("0.000001");
    expect(trim("0.250000")).toBe("0.25");
  });

  it("halves without floating point and never exceeds the original", () => {
    expect(half("1250.000000")).toBe("625");
    expect(half("0.000003")).toBe("0.000001"); // rounds down, stays representable
    expect(half("333.333333")).toBe("166.666666");
  });

  it.each([
    ["1.5", true],
    ["0.000001", true],
    ["0", false],
    ["-1", false],
    ["1.1234567", false],
    ["abc", false],
    ["", false],
  ])("isValidQuantity(%s) = %s", (value, ok) => {
    expect(isValidQuantity(value)).toBe(ok);
  });
});

describe("formatting", () => {
  it("uses sensible units", () => {
    expect(formatAmount("1500.000000", "g")).toBe("1.5 kg");
    expect(formatAmount("250.000000", "g")).toBe("250 g");
    expect(formatAmount("2.500000", "g")).toBe("2.5 g");
    expect(formatAmount("1250.000000", "ml")).toBe("1.25 L");
    expect(formatAmount("12.000000", "each")).toBe("12");
  });

  it("labels estimates and unknown amounts", () => {
    expect(formatQuantity("500.000000", "g", true)).toBe("about 500 g");
    expect(formatQuantity("500.000000", "g", false)).toBe("500 g");
    expect(formatQuantity(null, "g", false)).toBe("Amount unknown");
  });

  it("shows package counts as friendly fractions", () => {
    expect(formatFraction("1.5")).toBe("1½");
    expect(formatFraction("0.25")).toBe("¼");
    expect(formatFraction("2.75")).toBe("2¾");
    expect(formatFraction("3")).toBe("3");
    expect(formatPackages("1.5", "box")).toBe("about 1½ boxes");
    expect(formatPackages("1", "bag")).toBe("about 1 bag");
    expect(formatPackages("0.5", null)).toBe("about ½ packages");
    expect(pluralize("carton", 2)).toBe("cartons");
  });

  it("describes expiry in words, never by colour alone", () => {
    expect(expiryLabel("past", -2, "2026-12-24")).toBe("Past date (2 days ago)");
    expect(expiryLabel("today", 0, "2026-12-26")).toBe("Date is today");
    expect(expiryLabel("within_3_days", 1, "2026-12-27")).toBe("Date is tomorrow");
    expect(expiryLabel("within_warning", 5, "2026-12-31")).toBe("Date in 5 days");
    expect(expiryLabel("unknown", null, null)).toBe("No expiry date");
    expect(expiryLabel("later", 40, "2027-02-04")).toMatch(/^Date /);
  });

  it("describes history events", () => {
    const base = {
      id: "e",
      batch_id: "b",
      product_id: "p",
      previous_quantity: null,
      resulting_quantity: null,
      reason: null,
      related_event_group: null,
      actor_user_id: "u",
      actor_display_name: "Sam",
      occurred_at: "2026-12-26T12:00:00Z",
    };
    expect(describeEvent({ ...base, event_type: "consume", delta: "-250.000000", unit: "g" })).toBe(
      "Used 250 g",
    );
    expect(describeEvent({ ...base, event_type: "stock_in", delta: null, unit: null })).toBe(
      "Added (amount unknown)",
    );
    expect(
      describeEvent({
        ...base,
        event_type: "waste",
        delta: "-200.000000",
        unit: "ml",
        reason: "Spoiled",
      }),
    ).toBe("Discarded 200 ml (Spoiled)");
    expect(
      describeEvent({
        ...base,
        event_type: "correct",
        delta: "-500.000000",
        unit: "g",
        previous_quantity: "1000.000000",
        resulting_quantity: "500.000000",
        reason: "estimate_update",
      }),
    ).toBe("Amount 1 kg → 500 g (updated estimate)");
    expect(
      describeEvent({
        ...base,
        event_type: "unknown_close",
        delta: null,
        unit: null,
        reason: "used_up",
      }),
    ).toBe("Marked used up");
  });
});

describe("barcode display", () => {
  it("shows the printed form of a stored GTIN-14", async () => {
    const { displayBarcode } = await import("../src/features/inventory/barcode");
    expect(displayBarcode("00036000291452")).toBe("036000291452"); // UPC-A
    expect(displayBarcode("04006381333931")).toBe("4006381333931"); // EAN-13
    expect(displayBarcode("00000096385074")).toBe("96385074"); // EAN-8
    expect(displayBarcode("10036000291459")).toBe("10036000291459"); // GTIN-14
  });
});

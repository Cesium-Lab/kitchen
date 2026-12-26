/**
 * Barcodes are stored as GTIN-14 (zero-padded). Show the form printed on packages:
 * EAN-8, UPC-A (12), EAN-13, or a true GTIN-14.
 */
export function displayBarcode(gtin14: string): string {
  if (gtin14.length !== 14) return gtin14;
  if (gtin14.startsWith("000000")) return gtin14.slice(6); // EAN-8
  if (gtin14.startsWith("00")) return gtin14.slice(2); // UPC-A
  if (gtin14.startsWith("0")) return gtin14.slice(1); // EAN-13
  return gtin14;
}

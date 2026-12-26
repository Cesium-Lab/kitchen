/**
 * Exact decimal arithmetic on API quantity strings (six decimal places) using BigInt
 * micro-units. Floats are used only for display formatting, never for amounts sent back.
 */
const SCALE = 1_000_000n;

export function toMicro(value: string): bigint {
  const match = /^(\d+)(?:\.(\d{0,6}))?$/.exec(value.trim());
  if (!match) throw new Error(`not a decimal quantity: ${value}`);
  const [, whole = "0", frac = ""] = match;
  return BigInt(whole) * SCALE + BigInt(frac.padEnd(6, "0"));
}

export function fromMicro(micro: bigint): string {
  const whole = micro / SCALE;
  const frac = (micro % SCALE).toString().padStart(6, "0").replace(/0+$/, "");
  return frac ? `${whole.toString()}.${frac}` : whole.toString();
}

/** Half of a quantity, rounded down to six decimals (never more than what's there). */
export function half(value: string): string {
  return fromMicro(toMicro(value) / 2n);
}

/** Strip trailing zeros: "1500.000000" -> "1500", "0.250000" -> "0.25". */
export function trim(value: string): string {
  return fromMicro(toMicro(value));
}

/** Valid user input for a quantity: digits with up to six decimals, greater than zero. */
export function isValidQuantity(value: string): boolean {
  if (!/^\d+(\.\d{1,6})?$/.test(value.trim())) return false;
  return toMicro(value) > 0n;
}

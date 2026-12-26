/**
 * Batch scanning keeps the camera open, so one item held in view is decoded many times.
 * The same code is ignored for `ms` after it was last accepted; scanning it again later
 * counts again (spec §6.1).
 */
export function createCooldown(
  ms: number,
  now: () => number = Date.now,
): (code: string) => boolean {
  const lastAccepted = new Map<string, number>();
  return (code: string): boolean => {
    const t = now();
    const previous = lastAccepted.get(code);
    if (previous !== undefined && t - previous < ms) return false;
    lastAccepted.set(code, t);
    return true;
  };
}

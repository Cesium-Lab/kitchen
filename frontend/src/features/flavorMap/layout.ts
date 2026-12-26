import type { MapRecipe } from "./types";

export type Point = { x: number; y: number };

export type PlacedCuisine = { name: string; point: Point };
export type PlacedDish = { recipe: MapRecipe; point: Point; cuisine: string };

export type MapLayout = {
  width: number;
  height: number;
  hub: Point;
  cuisines: PlacedCuisine[];
  dishes: PlacedDish[];
};

/** Room each dish needs: a 62 px node plus a ~112 px caption under it. */
export const DISH_SPACING = 132;
const RING0 = 140; // cuisine node → its first ring of dishes
const RING_STEP = 140; // between a cuisine's rings
const SPREAD = Math.PI; // each cluster fans over the outward-facing half circle
const MARGIN = 100;

type Slot = { ring: number; index: number; count: number };

/** Fill rings outward: each ring holds as many dishes as fit DISH_SPACING apart. */
function slots(count: number): Slot[] {
  const result: Slot[] = [];
  let ring = 0;
  let placed = 0;
  while (placed < count) {
    const r = RING0 + ring * RING_STEP;
    const capacity = Math.floor((SPREAD * r) / (DISH_SPACING * 1.1)) + 1;
    const here = Math.min(capacity, count - placed);
    for (let index = 0; index < here; index += 1) result.push({ ring, index, count: here });
    placed += here;
    ring += 1;
  }
  return result;
}

/**
 * Radial layout: the hub in the middle, cuisines evenly on a circle around it, and each
 * cuisine's dishes in a compact cluster fanned outward (rings filled as they fit). The
 * cuisine circle is just big enough that neighbouring clusters stay DISH_SPACING apart.
 * Pure and deterministic: cuisines sorted by name, dishes keep their input order.
 */
export function layoutMap(recipes: MapRecipe[]): MapLayout {
  const groups = new Map<string, MapRecipe[]>();
  for (const recipe of recipes) {
    const list = groups.get(recipe.cuisine) ?? [];
    list.push(recipe);
    groups.set(recipe.cuisine, list);
  }
  const names = [...groups.keys()].sort((a, b) => a.localeCompare(b));
  const n = Math.max(names.length, 1);
  const sector = (2 * Math.PI) / n;
  const layoutsBySize = new Map<number, Slot[]>();
  const slotsFor = (k: number): Slot[] => {
    const cached = layoutsBySize.get(k);
    if (cached) return cached;
    const made = slots(k);
    layoutsBySize.set(k, made);
    return made;
  };
  const rings = Math.max(
    1,
    ...[...groups.values()].map((g) => (slotsFor(g.length).at(-1)?.ring ?? 0) + 1),
  );
  const cluster = RING0 + (rings - 1) * RING_STEP + DISH_SPACING / 2; // cluster radius
  // Neighbouring cuisine centres must be two cluster radii (plus a gap) apart.
  const radius = n > 1 ? Math.max(260, (2 * cluster + 40) / (2 * Math.sin(sector / 2))) : 0;

  const raw = { cuisines: [] as PlacedCuisine[], dishes: [] as PlacedDish[] };
  names.forEach((name, i) => {
    const angle = -Math.PI / 2 + i * sector;
    const center = { x: radius * Math.cos(angle), y: radius * Math.sin(angle) };
    raw.cuisines.push({ name, point: center });
    const dishes = groups.get(name) ?? [];
    // A lone cuisine sits on the hub's right; its dishes fan away from the hub.
    const outward = n > 1 ? angle : 0;
    const origin = n > 1 ? center : { x: 260, y: 0 };
    if (n === 1) raw.cuisines[0] = { name, point: origin };
    const assigned = slotsFor(dishes.length);
    dishes.forEach((recipe, j) => {
      const slot = assigned[j] ?? { ring: 0, index: 0, count: 1 };
      const r = RING0 + slot.ring * RING_STEP;
      const step = (DISH_SPACING * 1.1) / r;
      const stagger = slot.ring % 2 === 1 && slot.count > 1 ? step / 2 : 0;
      const theta = outward + (slot.index - (slot.count - 1) / 2) * step + stagger;
      raw.dishes.push({
        recipe,
        cuisine: name,
        point: { x: origin.x + r * Math.cos(theta), y: origin.y + r * Math.sin(theta) },
      });
    });
  });

  // Shift everything into positive coordinates with a margin for node labels.
  const points = [
    { x: 0, y: 0 },
    ...raw.cuisines.map((c) => c.point),
    ...raw.dishes.map((d) => d.point),
  ];
  const minX = Math.min(...points.map((p) => p.x)) - MARGIN;
  const minY = Math.min(...points.map((p) => p.y)) - MARGIN;
  const maxX = Math.max(...points.map((p) => p.x)) + MARGIN;
  const maxY = Math.max(...points.map((p) => p.y)) + MARGIN + 40; // captions sit below
  const shift = (p: Point): Point => ({ x: Math.round(p.x - minX), y: Math.round(p.y - minY) });
  return {
    width: Math.round(maxX - minX),
    height: Math.round(maxY - minY),
    hub: shift({ x: 0, y: 0 }),
    cuisines: raw.cuisines.map((c) => ({ ...c, point: shift(c.point) })),
    dishes: raw.dishes.map((d) => ({ ...d, point: shift(d.point) })),
  };
}

export function distance(a: Point, b: Point): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

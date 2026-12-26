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
const PER_LINE = 10; // dishes per row/column; a second, further-out line can cross the first
const FIRST_LINE = 170; // cuisine centre → its first row/column of dishes
const LINE_STEP = 150;
const MARGIN = 100;
const GRID = 8;

type Rect = { x1: number; y1: number; x2: number; y2: number };

const overlaps = (a: Rect, b: Rect, gap = 8): boolean =>
  a.x1 < b.x2 + gap && b.x1 < a.x2 + gap && a.y1 < b.y2 + gap && b.y1 < a.y2 + gap;

/** Tile plus caption. */
const dishRect = (p: Point): Rect => ({ x1: p.x - 56, x2: p.x + 56, y1: p.y - 35, y2: p.y + 77 });
const labelRect = (p: Point, label: string): Rect => {
  const half = Math.max(60, label.length * 4.8 + 18);
  return { x1: p.x - half, x2: p.x + half, y1: p.y - 22, y2: p.y + 22 };
};

/** Where a cuisine's dishes go: a comb of rows (top/bottom cuisines) or columns
 * (left/right cuisines) facing away from the hub, so right-angle connectors can run
 * along one trunk with a short branch to each dish. */
function comb(center: Point, angle: number, count: number): Point[] {
  const sideways = Math.abs(Math.cos(angle)) >= Math.abs(Math.sin(angle)) - 1e-9;
  const dir = sideways ? Math.sign(Math.cos(angle)) || 1 : Math.sign(Math.sin(angle)) || 1;
  const points: Point[] = [];
  for (let start = 0, line = 0; start < count; start += PER_LINE, line += 1) {
    const m = Math.min(PER_LINE, count - start);
    const out = FIRST_LINE + line * LINE_STEP;
    for (let j = 0; j < m; j += 1) {
      const along = (j - (m - 1) / 2) * DISH_SPACING;
      points.push(
        sideways
          ? { x: center.x + dir * out, y: center.y + along }
          : { x: center.x + along, y: center.y + dir * out },
      );
    }
  }
  return points;
}

/**
 * Hub in the middle, cuisines evenly on a circle, each cuisine's dishes in a comb
 * facing outward. The circle grows until no dish, caption or cuisine label overlaps
 * another. Pure and deterministic: cuisines sorted by name, dishes keep input order.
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

  const place = (radius: number): { cuisines: PlacedCuisine[]; dishes: PlacedDish[] } => {
    const cuisines: PlacedCuisine[] = [];
    const dishes: PlacedDish[] = [];
    names.forEach((name, i) => {
      const angle = n > 1 ? -Math.PI / 2 + i * sector : 0;
      const r = n > 1 ? radius : 260;
      const center = { x: r * Math.cos(angle), y: r * Math.sin(angle) };
      cuisines.push({ name, point: center });
      const group = groups.get(name) ?? [];
      comb(center, angle, group.length).forEach((point, j) => {
        const recipe = group[j];
        if (recipe) dishes.push({ recipe, cuisine: name, point });
      });
    });
    return { cuisines, dishes };
  };
  const clear = (raw: { cuisines: PlacedCuisine[]; dishes: PlacedDish[] }): boolean => {
    const labels = [
      labelRect({ x: 0, y: 0 }, "Flavor hub"),
      ...raw.cuisines.map((c) => labelRect(c.point, c.name)),
    ];
    const rects = raw.dishes.map((d) => dishRect(d.point));
    for (let i = 0; i < rects.length; i += 1) {
      const a = rects[i];
      if (!a) continue;
      if (labels.some((l) => overlaps(a, l))) return false;
      for (let j = i + 1; j < rects.length; j += 1) {
        const b = rects[j];
        if (b && overlaps(a, b, 4)) return false;
      }
    }
    for (let i = 0; i < labels.length; i += 1) {
      for (let j = i + 1; j < labels.length; j += 1) {
        const a = labels[i];
        const b = labels[j];
        if (a && b && overlaps(a, b, 24)) return false;
      }
    }
    return true;
  };
  let radius = 260;
  let raw = place(radius);
  for (let tries = 0; tries < 60 && !clear(raw); tries += 1) {
    radius += 40;
    raw = place(radius);
  }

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
  // Snap to an 8 px grid so right-angle connectors stay crisp (pixel-art look).
  const snap = (v: number): number => Math.round(v / GRID) * GRID;
  const shift = (p: Point): Point => ({ x: snap(p.x - minX), y: snap(p.y - minY) });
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

// ---- right-angle connectors -----------------------------------------------------------

export type Route = { from: string; to: string; points: Point[] };
type Box = { id: string; x1: number; y1: number; x2: number; y2: number };

const DISH_HALF = 35; // 62 px tile plus its badge and a little air
const CAPTION = { half: 56, top: 33, height: 44 };

function boxesOf(layout: MapLayout, hubLabel: string): Box[] {
  const boxes: Box[] = [];
  const hubHalf = Math.max(60, hubLabel.length * 4.8 + 18);
  boxes.push({
    id: "hub",
    x1: layout.hub.x - hubHalf,
    x2: layout.hub.x + hubHalf,
    y1: layout.hub.y - 22,
    y2: layout.hub.y + 22,
  });
  for (const c of layout.cuisines) {
    const half = c.name.length * 4.8 + 18;
    boxes.push({
      id: `cuisine:${c.name}`,
      x1: c.point.x - half,
      x2: c.point.x + half,
      y1: c.point.y - 22,
      y2: c.point.y + 22,
    });
  }
  for (const d of layout.dishes) {
    const { x, y } = d.point;
    boxes.push({
      id: `dish:${d.recipe.id}`,
      x1: x - DISH_HALF,
      x2: x + DISH_HALF,
      y1: y - DISH_HALF,
      y2: y + DISH_HALF,
    });
    boxes.push({
      id: `caption:${d.recipe.id}`,
      x1: x - CAPTION.half,
      x2: x + CAPTION.half,
      y1: y + CAPTION.top,
      y2: y + CAPTION.top + CAPTION.height,
    });
  }
  return boxes;
}

/** Does an axis-aligned segment pass through a box? */
function hits(a: Point, b: Point, box: Box): boolean {
  if (a.x === b.x) {
    const [lo, hi] = a.y < b.y ? [a.y, b.y] : [b.y, a.y];
    return a.x > box.x1 && a.x < box.x2 && hi > box.y1 && lo < box.y2;
  }
  const [lo, hi] = a.x < b.x ? [a.x, b.x] : [b.x, a.x];
  return a.y > box.y1 && a.y < box.y2 && hi > box.x1 && lo < box.x2;
}

/** How many other tiles or captions a polyline runs through. */
export function crossings(points: Point[], boxes: Box[], ignore: Set<string>): number {
  let count = 0;
  for (const box of boxes) {
    if (ignore.has(box.id)) continue;
    for (let i = 0; i + 1 < points.length; i += 1) {
      const a = points[i];
      const b = points[i + 1];
      if (a && b && hits(a, b, box)) {
        count += 1;
        break;
      }
    }
  }
  return count;
}

const BENDS = [0.5, 0.3, 0.7, 0.15, 0.85, 0.05, 0.95];

function candidates(a: Point, b: Point, verticalFirst: boolean): Point[][] {
  const shapes: Point[][] = [];
  for (const t of BENDS) {
    const mx = Math.round(a.x + (b.x - a.x) * t);
    const my = Math.round(a.y + (b.y - a.y) * t);
    const hvh = [a, { x: mx, y: a.y }, { x: mx, y: b.y }, b];
    const vhv = [a, { x: a.x, y: my }, { x: b.x, y: my }, b];
    shapes.push(...(verticalFirst ? [vhv, hvh] : [hvh, vhv]));
  }
  const hv = [a, { x: b.x, y: a.y }, b];
  const vh = [a, { x: a.x, y: b.y }, b];
  shapes.push(...(verticalFirst ? [vh, hv] : [hv, vh]));
  return shapes;
}

function pathLength(points: Point[]): number {
  let total = 0;
  for (let i = 0; i + 1 < points.length; i += 1) {
    const a = points[i];
    const b = points[i + 1];
    if (a && b) total += Math.abs(a.x - b.x) + Math.abs(a.y - b.y);
  }
  return total;
}

/**
 * Right-angle connectors (owner's prototype): hub → cuisine, cuisine → dish. For each,
 * try elbow shapes bending at several points and keep the one that runs through the
 * fewest other tiles and captions, then the shortest. The endpoints' own tiles don't
 * count.
 */
export function routeMap(layout: MapLayout, hubLabel = "Flavor hub"): Route[] {
  const boxes = boxesOf(layout, hubLabel);
  const best = (a: Point, b: Point, ignore: Set<string>, verticalFirst: boolean): Point[] => {
    let chosen: Point[] = [a, b];
    let score = Infinity;
    for (const points of candidates(a, b, verticalFirst)) {
      // Crossings dominate; among equally clear routes prefer the shorter one, then
      // the earlier (more symmetric) shape.
      const n = crossings(points, boxes, ignore) * 100000 + pathLength(points);
      if (n < score) {
        score = n;
        chosen = points;
      }
    }
    return chosen;
  };
  const routes: Route[] = [];
  for (const c of layout.cuisines) {
    routes.push({
      from: "hub",
      to: `cuisine:${c.name}`,
      points: best(layout.hub, c.point, new Set(["hub", `cuisine:${c.name}`]), true),
    });
  }
  for (const d of layout.dishes) {
    const c = layout.cuisines.find((x) => x.name === d.cuisine);
    if (!c) continue;
    routes.push({
      from: `cuisine:${c.name}`,
      to: `dish:${d.recipe.id}`,
      points: best(
        c.point,
        d.point,
        // A line may run into its own dish through the dish's caption.
        new Set([`cuisine:${c.name}`, `dish:${d.recipe.id}`, `caption:${d.recipe.id}`]),
        Math.abs(c.point.x - d.point.x) < Math.abs(c.point.y - d.point.y),
      ),
    });
  }
  return routes;
}

/** For tests: the obstacle boxes a layout's routes are checked against. */
export function obstacleBoxes(layout: MapLayout, hubLabel = "Flavor hub"): Box[] {
  return boxesOf(layout, hubLabel);
}

import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent,
  type ReactElement,
} from "react";

import { secondaryButton } from "../../components/Section";
import { byStatus, cravingWords, followTrail, matchScore } from "./craving";
import "./flavorMap.css";
import { parchmentTextures } from "./parchment";
import { layoutMap, routeMap, type Point } from "./layout";
import { statusText, type MapRecipe } from "./types";

const MIN_ZOOM = 0.3;
const MAX_ZOOM = 1.6;
const PAN_STEP = 40;
const READABLE_ZOOM = 1;
const TRAIL_KEY = "kitchen-flavor-trail";

type View = { x: number; y: number; z: number };
type SavedTrail = { craving: string; dishId: string };

function readTrail(): SavedTrail | null {
  try {
    const raw = localStorage.getItem(TRAIL_KEY);
    if (!raw) return null;
    const value = JSON.parse(raw) as Partial<SavedTrail>;
    return typeof value.craving === "string" && typeof value.dishId === "string"
      ? { craving: value.craving, dishId: value.dishId }
      : null;
  } catch {
    return null;
  }
}

/**
 * Flavor map (owner idea, 2026-12-26): a craving → a flavor hub → cuisines → dishes,
 * each dish marked "can make now" (✓) or "missing one ingredient" (+). Pan and zoom
 * with drag, wheel, the buttons or the keyboard; the list view shows the same dishes
 * for screen readers and small screens.
 */
export function FlavorMap({
  recipes,
  initialCraving = "",
  onOpenRecipe,
}: {
  recipes: MapRecipe[];
  initialCraving?: string;
  onOpenRecipe?: (id: string) => void;
}): ReactElement {
  const layout = useMemo(() => layoutMap(recipes), [recipes]);
  const [craving, setCraving] = useState(initialCraving);
  const [cuisine, setCuisine] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [mode, setMode] = useState<"map" | "list">("map");
  const [view, setView] = useState<View>({ x: 0, y: 0, z: 0.7 });
  const [notice, setNotice] = useState<string | null>(null);
  const [saved, setSaved] = useState<SavedTrail | null>(() => readTrail());
  // Hover (or keyboard focus) preview: a dish, or a whole cuisine branch.
  const [hoverId, setHoverId] = useState<string | null>(null);
  const [hoverCuisine, setHoverCuisine] = useState<string | null>(null);
  const [mapHeight, setMapHeight] = useState(480);
  const [mapWidth, setMapWidth] = useState(0);
  const mapRef = useRef<HTMLDivElement>(null);
  const drag = useRef<{ px: number; py: number; x: number; y: number; moved: boolean } | null>(
    null,
  );
  const suppressClick = useRef(false);

  // Pixel parchment, drawn once per page; set through the CSSOM (CSP-safe).
  useEffect(() => {
    const el = mapRef.current;
    const textures = parchmentTextures();
    if (!el || !textures) return;
    el.style.setProperty("--fm-texture-light", `url(${textures.light})`);
    el.style.setProperty("--fm-texture-dark", `url(${textures.dark})`);
  }, [mode]);

  const words = useMemo(() => cravingWords(craving), [craving]);
  const hubLabel = words.length ? craving.trim() : "Flavor hub";
  const routes = useMemo(() => routeMap(layout, hubLabel), [layout, hubLabel]);
  const selected = recipes.find((r) => r.id === selectedId) ?? null;
  const trail = selected ? followTrail(recipes, selected, words) : null;
  const matches = (r: MapRecipe): boolean => words.length === 0 || matchScore(r, words) > 0;
  const lit = (r: MapRecipe): boolean => matches(r) && (cuisine === null || r.cuisine === cuisine);

  const centerOn = useCallback((point: Point, z: number): void => {
    const el = mapRef.current;
    const w = el?.clientWidth ?? 0;
    const h = el?.clientHeight ?? 0;
    setView({ x: w / 2 - point.x * z, y: h / 2 - point.y * z, z });
  }, []);

  const overview = useCallback((): void => {
    const el = mapRef.current;
    const w = el?.clientWidth ?? 0;
    const h = el?.clientHeight ?? 0;
    const fit = w && h ? Math.min((w - 16) / layout.width, (h - 16) / layout.height) : 0.7;
    centerOn(
      { x: layout.width / 2, y: layout.height / 2 },
      Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, fit)),
    );
  }, [centerOn, layout]);

  // Fill the rest of the window (owner request): window height minus the map's top, the
  // key/zoom bar under it and, on phones, the bottom navigation.
  useLayoutEffect(() => {
    if (mode !== "map") return;
    const measure = (): void => {
      const el = mapRef.current;
      if (!el) return;
      const top = el.getBoundingClientRect().top + window.scrollY;
      const below = window.innerWidth < 768 ? 140 : 76;
      setMapHeight(Math.max(420, Math.round(window.innerHeight - top - below)));
      setMapWidth(el.clientWidth);
    };
    measure();
    window.addEventListener("resize", measure);
    return () => {
      window.removeEventListener("resize", measure);
    };
  }, [mode]);

  // Open at a readable zoom centred on the flavor hub (owner choice); Overview fits all.
  useLayoutEffect(() => {
    if (mode === "map") centerOn({ x: layout.hub.x, y: layout.hub.y + 160 }, READABLE_ZOOM);
  }, [mode, centerOn, layout, mapHeight]);

  const zoomBy = (delta: number): void => {
    const el = mapRef.current;
    const w = el?.clientWidth ?? 0;
    const h = el?.clientHeight ?? 0;
    const focus = { x: (w / 2 - view.x) / view.z, y: (h / 2 - view.y) / view.z };
    centerOn(focus, Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, view.z + delta)));
  };

  // Wheel zoom needs a non-passive listener to stop the page scrolling.
  useEffect(() => {
    const el = mapRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent): void => {
      e.preventDefault();
      const step = e.deltaY < 0 ? 0.08 : -0.08;
      setView((v) => {
        const z = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, v.z + step));
        const fx = (el.clientWidth / 2 - v.x) / v.z;
        const fy = (el.clientHeight / 2 - v.y) / v.z;
        return { x: el.clientWidth / 2 - fx * z, y: el.clientHeight / 2 - fy * z, z };
      });
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => {
      el.removeEventListener("wheel", onWheel);
    };
  }, [mode]);

  const onPointerDown = (e: PointerEvent<HTMLDivElement>): void => {
    if (e.button !== 0) return;
    // No text selection while dragging the map (owner request).
    if (!(e.target as HTMLElement).closest("button")) e.preventDefault();
    drag.current = { px: e.clientX, py: e.clientY, x: view.x, y: view.y, moved: false };
  };
  const onPointerMove = (e: PointerEvent<HTMLDivElement>): void => {
    const d = drag.current;
    if (!d) return;
    const dx = e.clientX - d.px;
    const dy = e.clientY - d.py;
    if (!d.moved && Math.abs(dx) + Math.abs(dy) <= 4) return;
    if (!d.moved) {
      d.moved = true;
      setHoverId(null);
      setHoverCuisine(null);
      try {
        e.currentTarget.setPointerCapture(e.pointerId);
      } catch {
        // Not supported (e.g. some test environments): dragging still works without it.
      }
    }
    setView((v) => ({ ...v, x: d.x + dx, y: d.y + dy }));
  };
  const onPointerUp = (): void => {
    suppressClick.current = drag.current?.moved ?? false;
    drag.current = null;
  };
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>): void => {
    if (e.target !== e.currentTarget) return;
    const pan: Record<string, [number, number]> = {
      ArrowLeft: [PAN_STEP, 0],
      ArrowRight: [-PAN_STEP, 0],
      ArrowUp: [0, PAN_STEP],
      ArrowDown: [0, -PAN_STEP],
    };
    const step = pan[e.key];
    if (step) {
      e.preventDefault();
      setView((v) => ({ ...v, x: v.x + step[0], y: v.y + step[1] }));
    } else if (e.key === "+" || e.key === "=") {
      e.preventDefault();
      zoomBy(0.15);
    } else if (e.key === "-") {
      e.preventDefault();
      zoomBy(-0.15);
    }
  };

  const select = (recipe: MapRecipe): void => {
    if (suppressClick.current) {
      suppressClick.current = false;
      return;
    }
    setNotice(null);
    setSelectedId(recipe.id);
    setCuisine(recipe.cuisine);
  };
  /** Toggle a cuisine; choosing one zooms the map onto its cluster. */
  const pickCuisine = (name: string): void => {
    const next = cuisine === name ? null : name;
    setCuisine(next);
    setSelectedId(null);
    if (mode !== "map") return;
    const placed = next ? layout.cuisines.find((c) => c.name === next) : undefined;
    if (placed) {
      // Fit the cuisine and its dishes (with room for captions) on screen.
      const pts = [
        placed.point,
        ...layout.dishes.filter((d) => d.cuisine === next).map((d) => d.point),
      ];
      const minX = Math.min(...pts.map((p) => p.x)) - 80;
      const maxX = Math.max(...pts.map((p) => p.x)) + 80;
      const minY = Math.min(...pts.map((p) => p.y)) - 60;
      const maxY = Math.max(...pts.map((p) => p.y)) + 90;
      const el = mapRef.current;
      const w = el?.clientWidth ?? 0;
      const h = el?.clientHeight ?? 0;
      const fit = w && h ? Math.min(1, w / (maxX - minX), h / (maxY - minY)) : 0.95;
      centerOn(
        { x: (minX + maxX) / 2, y: (minY + maxY) / 2 },
        Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, fit)),
      );
    } else {
      overview();
    }
  };
  const follow = (to: MapRecipe): void => {
    setSelectedId(to.id);
    setCuisine(to.cuisine);
    const placed = layout.dishes.find((d) => d.recipe.id === to.id);
    if (placed && mode === "map") centerOn(placed.point, Math.max(view.z, 0.8));
  };
  const clear = (): void => {
    setSelectedId(null);
    setCuisine(null);
    setNotice(null);
    overview();
  };
  const saveTrail = (): void => {
    if (!selected) return;
    const value = { craving, dishId: selected.id };
    try {
      localStorage.setItem(TRAIL_KEY, JSON.stringify(value));
      setSaved(value);
      setNotice("Trail saved on this device.");
    } catch {
      setNotice("Saving isn't available in this browser.");
    }
  };
  const savedDish = saved ? recipes.find((r) => r.id === saved.dishId) : undefined;

  const cuisines = layout.cuisines.map((c) => c.name);

  const hoverDish = hoverId ? layout.dishes.find((d) => d.recipe.id === hoverId) : undefined;
  const hovering = Boolean(hoverDish ?? hoverCuisine);
  /** Is this connector on the hovered dish's path, or in the hovered cuisine's branch? */
  const hoverRoute = (from: string, to: string): boolean => {
    if (hoverDish) {
      const c = `cuisine:${hoverDish.recipe.cuisine}`;
      return (from === "hub" && to === c) || (from === c && to === `dish:${hoverDish.recipe.id}`);
    }
    if (hoverCuisine) {
      const c = `cuisine:${hoverCuisine}`;
      return to === c || from === c;
    }
    return false;
  };
  // The preview card sits beside the dish, in screen space (it doesn't scale with zoom),
  // flipping to the left near the right edge.
  const preview = (() => {
    if (!hoverDish || mode !== "map") return null;
    const width = mapWidth;
    const x = view.x + hoverDish.point.x * view.z;
    const y = view.y + (hoverDish.point.y - 31) * view.z;
    const right = x + 40 * view.z + 8;
    const left = right + 176 > width ? x - 40 * view.z - 8 - 176 : right;
    // Keep the card inside the map: it is at most about 90 px tall.
    const top = Math.min(Math.max(4, y), Math.max(4, mapHeight - 96));
    return { recipe: hoverDish.recipe, left: Math.max(4, left), top };
  })();

  return (
    <div className="space-y-3">
      <form
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          setSelectedId(null);
          setCuisine(null);
          if (mode === "map") overview();
        }}
      >
        <label className="block">
          <span className="text-sm font-medium">What sounds good?</span>
          <input
            value={craving}
            placeholder="e.g. charred and savory"
            onChange={(e) => {
              setCraving(e.target.value);
            }}
            className="mt-1 block min-h-11 w-full rounded-lg border border-border bg-surface px-3"
          />
        </label>
      </form>
      <div className="flex flex-wrap items-center gap-2">
        <div role="group" aria-label="Cuisines" className="flex flex-wrap gap-2">
          {cuisines.map((name) => (
            <button
              key={name}
              type="button"
              aria-pressed={cuisine === name}
              onClick={() => {
                pickCuisine(name);
                setSelectedId(null);
              }}
              className={`min-h-11 rounded-full border px-3 ${cuisine === name ? "border-accent bg-accent text-accent-contrast" : "border-border bg-surface"}`}
            >
              {name}
            </button>
          ))}
        </div>
        <div role="group" aria-label="View" className="ml-auto flex gap-1">
          {(["map", "list"] as const).map((m) => (
            <button
              key={m}
              type="button"
              aria-pressed={mode === m}
              onClick={() => {
                setMode(m);
              }}
              className={`min-h-11 rounded-lg border px-3 ${mode === m ? "border-accent font-semibold" : "border-border"}`}
            >
              {m === "map" ? "Map" : "List"}
            </button>
          ))}
        </div>
      </div>

      {mode === "map" ? (
        <div className="overflow-hidden rounded-xl border border-border bg-surface">
          <div
            ref={mapRef}
            role="group"
            aria-label="Flavor map. Drag or use the arrow keys to move, plus and minus to zoom."
            tabIndex={0}
            onPointerDown={onPointerDown}
            onPointerMove={onPointerMove}
            onPointerUp={onPointerUp}
            onPointerCancel={onPointerUp}
            onKeyDown={onKeyDown}
            onScroll={(e) => {
              // Focusing an off-screen dish (Tab) scrolls this clipped box; turn that
              // into a pan so the dish shows and the box itself never stays scrolled.
              const el = e.currentTarget;
              const dx = el.scrollLeft;
              const dy = el.scrollTop;
              if (!dx && !dy) return;
              el.scrollLeft = 0;
              el.scrollTop = 0;
              setView((v) => ({ ...v, x: v.x - dx, y: v.y - dy }));
            }}
            style={{ height: mapHeight }}
            className="fm-map relative cursor-grab touch-none select-none overflow-hidden active:cursor-grabbing"
          >
            <div
              data-testid="flavor-scene"
              className="absolute left-0 top-0 origin-top-left"
              style={{
                width: layout.width,
                height: layout.height,
                transform: `translate(${String(view.x)}px, ${String(view.y)}px) scale(${String(view.z)})`,
              }}
            >
              <svg
                width={layout.width}
                height={layout.height}
                aria-hidden="true"
                className="pointer-events-none absolute inset-0"
              >
                {routes.map((route) => {
                  const dishId = route.to.startsWith("dish:") ? route.to.slice(5) : null;
                  const dish = dishId ? recipes.find((r) => r.id === dishId) : undefined;
                  const cuisineName = route.to.startsWith("cuisine:")
                    ? route.to.slice(8)
                    : route.from.slice(8);
                  return (
                    <polyline
                      key={`${route.from}>${route.to}`}
                      points={route.points.map((p) => `${String(p.x)},${String(p.y)}`).join(" ")}
                      className="fm-line"
                      data-active={cuisineName === cuisine}
                      data-selected={dishId !== null && dishId === selectedId}
                      data-hover={hoverRoute(route.from, route.to)}
                      opacity={
                        dish && !lit(dish)
                          ? 0.35
                          : hovering && !hoverRoute(route.from, route.to)
                            ? 0.55
                            : 1
                      }
                    />
                  );
                })}
              </svg>
              <button
                type="button"
                onClick={clear}
                aria-label="Flavor hub: show everything"
                className="fm-tile fm-hub -translate-x-1/2 -translate-y-1/2 px-4 py-2 font-bold"
                style={{ left: layout.hub.x, top: layout.hub.y }}
              >
                {hubLabel}
              </button>
              {layout.cuisines.map((c) => (
                <button
                  key={c.name}
                  type="button"
                  aria-pressed={cuisine === c.name}
                  onClick={() => {
                    pickCuisine(c.name);
                    setSelectedId(null);
                  }}
                  onPointerEnter={() => {
                    if (!drag.current?.moved) setHoverCuisine(c.name);
                  }}
                  onPointerLeave={() => {
                    setHoverCuisine(null);
                  }}
                  onFocus={() => {
                    setHoverCuisine(c.name);
                  }}
                  onBlur={() => {
                    setHoverCuisine(null);
                  }}
                  data-hover={hoverCuisine === c.name}
                  className="fm-tile -translate-x-1/2 -translate-y-1/2 px-3 py-2"
                  style={{ left: c.point.x, top: c.point.y }}
                >
                  {c.name}
                </button>
              ))}
              {layout.dishes.map((d) => {
                const r = d.recipe;
                const on = r.id === selectedId;
                return (
                  <div
                    key={r.id}
                    className="absolute -translate-x-1/2"
                    style={{ left: d.point.x, top: d.point.y - 31, opacity: lit(r) ? 1 : 0.4 }}
                  >
                    <button
                      type="button"
                      aria-pressed={on}
                      aria-label={`${r.title}, ${r.cuisine}: ${statusText(r)}`}
                      onClick={() => {
                        select(r);
                      }}
                      onDoubleClick={() => {
                        onOpenRecipe?.(r.id);
                      }}
                      onPointerEnter={() => {
                        if (!drag.current?.moved) setHoverId(r.id);
                      }}
                      onPointerLeave={() => {
                        setHoverId(null);
                      }}
                      onFocus={() => {
                        setHoverId(r.id);
                      }}
                      onBlur={() => {
                        setHoverId(null);
                      }}
                      data-hover={r.id === hoverId || r.cuisine === hoverCuisine}
                      data-status={r.status}
                      className="fm-tile fm-dish mx-auto grid size-[62px] place-items-center text-3xl"
                    >
                      <span aria-hidden="true">{r.icon ?? r.title.slice(0, 1)}</span>
                      {r.status !== "later" ? (
                        <span aria-hidden="true" data-status={r.status} className="fm-badge">
                          {r.status === "ready" ? "✓" : "+"}
                        </span>
                      ) : null}
                    </button>
                    <span
                      aria-hidden="true"
                      className="fm-caption mt-1 block w-28 text-center text-sm font-semibold leading-tight"
                    >
                      <span>{r.title}</span>
                    </span>
                  </div>
                );
              })}
            </div>
            {preview ? (
              <div
                role="tooltip"
                className="fm-preview pointer-events-none absolute z-10 w-44 rounded-md px-2 py-1.5 text-xs leading-snug"
                style={{ left: preview.left, top: preview.top }}
              >
                <p className="line-clamp-2 text-sm font-bold">{preview.recipe.title}</p>
                <p className="fm-preview-muted">{statusText(preview.recipe)}</p>
                {preview.recipe.flavors.length ? (
                  <p className="fm-preview-muted truncate">{preview.recipe.flavors.join(" · ")}</p>
                ) : null}
              </div>
            ) : null}
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border p-2">
            <p aria-label="Map key" className="flex flex-wrap gap-2 text-sm">
              <span className="rounded-full border border-accent px-2 py-0.5 text-accent">
                ✓ Can make now
              </span>
              <span className="rounded-full border border-warning px-2 py-0.5 text-warning">
                + Missing one ingredient
              </span>
            </p>
            <div className="flex gap-1">
              <button
                type="button"
                aria-label="Zoom out"
                onClick={() => {
                  zoomBy(-0.15);
                }}
                className={secondaryButton}
              >
                −
              </button>
              <button type="button" onClick={overview} className={secondaryButton}>
                Overview
              </button>
              <button
                type="button"
                aria-label="Zoom in"
                onClick={() => {
                  zoomBy(0.15);
                }}
                className={secondaryButton}
              >
                +
              </button>
            </div>
          </div>
        </div>
      ) : (
        <DishList
          recipes={recipes}
          lit={lit}
          words={words}
          selectedId={selectedId}
          onSelect={select}
        />
      )}

      <section
        aria-live="polite"
        aria-label="Selected dish"
        className="rounded-xl border border-border bg-surface p-4"
      >
        {selected ? (
          <>
            <h2 className="text-xl font-extrabold tracking-tight">{selected.title}</h2>
            <p className="text-text-muted">
              {selected.cuisine} · {statusText(selected)}
            </p>
            {selected.blurb ? <p className="mt-1">{selected.blurb}</p> : null}
            <ul aria-label="Flavors" className="mt-2 flex flex-wrap gap-1">
              {selected.flavors.map((f) => (
                <li key={f} className="rounded-full border border-border px-2 py-0.5 text-sm">
                  {f}
                </li>
              ))}
            </ul>
            <div className="mt-3 flex flex-wrap gap-2">
              {trail ? (
                <button
                  type="button"
                  onClick={() => {
                    follow(trail.to);
                  }}
                  className={secondaryButton}
                >
                  Follow {trail.flavor} → {trail.to.title}
                </button>
              ) : null}
              {onOpenRecipe ? (
                <button
                  type="button"
                  onClick={() => {
                    onOpenRecipe(selected.id);
                  }}
                  className={secondaryButton}
                >
                  Open recipe
                </button>
              ) : null}
              <button type="button" onClick={saveTrail} className={secondaryButton}>
                Save trail
              </button>
              <button type="button" onClick={clear} className={secondaryButton}>
                Back to overview
              </button>
            </div>
          </>
        ) : (
          <>
            <h2 className="text-xl font-extrabold tracking-tight">
              Follow a flavor across cuisines
            </h2>
            <p className="text-text-muted">
              Type a craving, pick a cuisine, or tap a dish to see what you have.
            </p>
            {savedDish && saved ? (
              <button
                type="button"
                onClick={() => {
                  setCraving(saved.craving);
                  follow(savedDish);
                }}
                className={`${secondaryButton} mt-3`}
              >
                Resume trail: {savedDish.title}
              </button>
            ) : null}
          </>
        )}
        {notice ? (
          <p role="status" className="mt-2 text-sm text-text-muted">
            {notice}
          </p>
        ) : null}
      </section>
    </div>
  );
}

/** The same dishes as a list, grouped by cuisine, matches and makeable dishes first. */
function DishList({
  recipes,
  lit,
  words,
  selectedId,
  onSelect,
}: {
  recipes: MapRecipe[];
  lit: (r: MapRecipe) => boolean;
  words: string[];
  selectedId: string | null;
  onSelect: (r: MapRecipe) => void;
}): ReactElement {
  const shown = recipes.filter(lit);
  const groups = new Map<string, MapRecipe[]>();
  for (const r of [...shown].sort(
    (a, b) => matchScore(b, words) - matchScore(a, words) || byStatus(a, b),
  )) {
    groups.set(r.cuisine, [...(groups.get(r.cuisine) ?? []), r]);
  }
  if (shown.length === 0) {
    return <p className="text-text-muted">No dishes match. Try another flavor.</p>;
  }
  return (
    <div className="space-y-3">
      {[...groups.entries()].map(([name, dishes]) => (
        <section key={name} aria-label={name}>
          <h3 className="font-semibold">{name}</h3>
          <ul className="mt-1 space-y-1">
            {dishes.map((r) => (
              <li key={r.id}>
                <button
                  type="button"
                  aria-pressed={r.id === selectedId}
                  onClick={() => {
                    onSelect(r);
                  }}
                  className="flex min-h-11 w-full items-center gap-2 rounded-lg border border-border bg-surface px-3 text-left"
                >
                  <span aria-hidden="true">{r.icon ?? "•"}</span>
                  <span className="flex-1 font-medium">{r.title}</span>
                  <span
                    className={`text-sm ${r.status === "ready" ? "text-accent" : r.status === "missing_one" ? "text-warning" : "text-text-muted"}`}
                  >
                    {statusText(r)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

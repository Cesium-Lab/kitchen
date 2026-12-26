import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { cravingWords, followTrail, matchScore } from "../src/features/flavorMap/craving";
import { DEMO_RECIPES } from "../src/features/flavorMap/demoData";
import { FlavorMap } from "../src/features/flavorMap/FlavorMap";
import {
  crossings,
  DISH_SPACING,
  distance,
  layoutMap,
  obstacleBoxes,
  routeMap,
} from "../src/features/flavorMap/layout";
import type { MapRecipe } from "../src/features/flavorMap/types";

function must<T>(value: T | undefined): T {
  if (value === undefined) throw new Error("missing test value");
  return value;
}

function synthetic(cuisines: number, perCuisine: number): MapRecipe[] {
  return Array.from({ length: cuisines * perCuisine }, (_, i) => ({
    id: `r${String(i)}`,
    title: `Dish ${String(i)}`,
    cuisine: `Cuisine ${String(i % cuisines)}`,
    flavors: ["savory"],
    status: "ready" as const,
  }));
}

describe("flavor map layout", () => {
  it.each([
    ["demo", DEMO_RECIPES],
    ["1 cuisine × 10", synthetic(1, 10)],
    ["2 cuisines × 3", synthetic(2, 3)],
    ["8 cuisines × 9", synthetic(8, 9)],
    ["12 cuisines × 2", synthetic(12, 2)],
  ])("places every dish without overlaps (%s)", (_name, recipes) => {
    const layout = layoutMap(recipes);
    expect(layout.dishes).toHaveLength(recipes.length);
    const points = layout.dishes.map((d) => d.point);
    for (let i = 0; i < points.length; i += 1) {
      for (let j = i + 1; j < points.length; j += 1) {
        expect(distance(must(points[i]), must(points[j]))).toBeGreaterThanOrEqual(
          DISH_SPACING * 0.9,
        );
      }
      // Clear of the hub and every cuisine node too.
      for (const other of [layout.hub, ...layout.cuisines.map((c) => c.point)]) {
        expect(distance(must(points[i]), other)).toBeGreaterThanOrEqual(100);
      }
      expect(must(points[i]).x).toBeGreaterThan(0);
      expect(must(points[i]).y).toBeGreaterThan(0);
      expect(must(points[i]).x).toBeLessThan(layout.width);
      expect(must(points[i]).y).toBeLessThan(layout.height);
    }
  });

  it.each([
    ["demo", DEMO_RECIPES],
    ["1 cuisine × 10", synthetic(1, 10)],
    ["5 cuisines × 6", synthetic(5, 6)],
    ["8 cuisines × 9", synthetic(8, 9)],
    ["12 cuisines × 2", synthetic(12, 2)],
  ])("routes right-angle connectors around every other tile (%s)", (_name, recipes) => {
    const layout = layoutMap(recipes);
    const boxes = obstacleBoxes(layout);
    const routes = routeMap(layout);
    expect(routes).toHaveLength(layout.cuisines.length + layout.dishes.length);
    for (const route of routes) {
      // Every segment is horizontal or vertical.
      for (let i = 0; i + 1 < route.points.length; i += 1) {
        const a = must(route.points[i]);
        const b = must(route.points[i + 1]);
        expect(a.x === b.x || a.y === b.y).toBe(true);
      }
      const own = new Set([route.from, route.to, route.to.replace("dish:", "caption:")]);
      expect(crossings(route.points, boxes, own)).toBe(0);
    }
  });

  it("snaps nodes to an 8 px grid", () => {
    const layout = layoutMap(DEMO_RECIPES);
    for (const p of [
      layout.hub,
      ...layout.cuisines.map((c) => c.point),
      ...layout.dishes.map((d) => d.point),
    ]) {
      expect(p.x % 8).toBe(0);
      expect(p.y % 8).toBe(0);
    }
  });

  it("is deterministic and orders cuisines by name", () => {
    const a = layoutMap(DEMO_RECIPES);
    expect(layoutMap([...DEMO_RECIPES])).toEqual(a);
    expect(a.cuisines.map((c) => c.name)).toEqual([
      "Chinese",
      "Indian",
      "Japanese",
      "Korean BBQ",
      "Mexican",
    ]);
  });
});

describe("cravings and trails", () => {
  it("finds the words that matter, with prefixes", () => {
    expect(cravingWords("Something charred and savory")).toEqual(["charred", "savory"]);
    const cumin = must(DEMO_RECIPES.find((r) => r.id === "cumin-beef"));
    expect(matchScore(cumin, cravingWords("char"))).toBe(1);
    expect(matchScore(cumin, cravingWords("sweet"))).toBe(0);
    const bulgogi = must(DEMO_RECIPES.find((r) => r.id === "bulgogi"));
    expect(matchScore(bulgogi, cravingWords("sweet"))).toBe(1); // from "sweet-savory"
  });

  it("follows a flavor into another cuisine, makeable dishes first", () => {
    const tacos = must(DEMO_RECIPES.find((r) => r.id === "carne-asada"));
    const trail = followTrail(DEMO_RECIPES, tacos);
    expect(trail?.flavor).toBe("charred");
    expect(trail?.to.cuisine).not.toBe("Mexican");
    expect(trail?.to.status).toBe("ready");
    // A craving word decides which flavor to follow.
    expect(followTrail(DEMO_RECIPES, tacos, ["citrus"])?.flavor).toBe("citrusy");
    expect(followTrail([tacos], tacos)).toBeNull();
  });
});

describe("flavor map component", () => {
  it("shows a dish's status and follows a flavor trail", async () => {
    render(<FlavorMap recipes={DEMO_RECIPES} />);
    await userEvent.click(
      screen.getByRole("button", { name: "Bulgogi bowls, Korean BBQ: Needs Asian pear" }),
    );
    const details = screen.getByRole("region", { name: "Selected dish" });
    expect(within(details).getByRole("heading", { name: "Bulgogi bowls" })).toBeInTheDocument();
    expect(details).toHaveTextContent("Korean BBQ · Needs Asian pear");
    await userEvent.click(within(details).getByRole("button", { name: /^Follow sweet-savory →/ }));
    expect(
      within(details).getByRole("heading", { name: "Chicken teriyaki bowls" }),
    ).toBeInTheDocument();
    await userEvent.click(within(details).getByRole("button", { name: "Back to overview" }));
    expect(within(details).getByRole("heading", { name: /Follow a flavor/ })).toBeInTheDocument();
  });

  it("has a list view filtered by the craving", async () => {
    render(<FlavorMap recipes={DEMO_RECIPES} />);
    await userEvent.click(screen.getByRole("button", { name: "List" }));
    await userEvent.type(screen.getByLabelText("What sounds good?"), "citrusy");
    const lists = screen.getAllByRole("region");
    const names = lists.map((r) => r.getAttribute("aria-label"));
    expect(names).toContain("Mexican");
    expect(names).toContain("Indian");
    expect(names).not.toContain("Japanese");
    const mexican = screen.getByRole("region", { name: "Mexican" });
    expect(within(mexican).getByRole("button", { name: /Carne asada tacos/ })).toHaveTextContent(
      "Can make now",
    );
    await userEvent.clear(screen.getByLabelText("What sounds good?"));
    await userEvent.type(screen.getByLabelText("What sounds good?"), "zzz");
    expect(screen.getByText(/No dishes match/)).toBeInTheDocument();
  });

  it("filters by cuisine chip and pans with the keyboard", async () => {
    render(<FlavorMap recipes={DEMO_RECIPES} />);
    const chips = screen.getByRole("group", { name: "Cuisines" });
    await userEvent.click(within(chips).getByRole("button", { name: "Indian" }));
    expect(within(chips).getByRole("button", { name: "Indian" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    const scene = screen.getByTestId("flavor-scene");
    const before = scene.style.transform;
    const map = screen.getByRole("group", { name: /^Flavor map/ });
    fireEvent.keyDown(map, { key: "ArrowLeft" });
    expect(scene.style.transform).not.toBe(before);
    const zoomed = scene.style.transform;
    await userEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(scene.style.transform).not.toBe(zoomed);
  });

  it("turns a focus scroll of the clipped map into a pan", () => {
    render(<FlavorMap recipes={DEMO_RECIPES} />);
    const map = screen.getByRole("group", { name: /^Flavor map/ });
    const scene = screen.getByTestId("flavor-scene");
    const before = scene.style.transform;
    map.scrollLeft = 90;
    fireEvent.scroll(map);
    expect(map.scrollLeft).toBe(0);
    expect(scene.style.transform).not.toBe(before);
  });

  it("saves a trail on this device and offers to resume it", async () => {
    localStorage.clear();
    const { unmount } = render(<FlavorMap recipes={DEMO_RECIPES} />);
    await userEvent.click(screen.getByRole("button", { name: /^Karaage,/ }));
    await userEvent.click(screen.getByRole("button", { name: "Save trail" }));
    expect(screen.getByRole("status")).toHaveTextContent("Trail saved on this device.");
    unmount();
    render(<FlavorMap recipes={DEMO_RECIPES} />);
    await userEvent.click(screen.getByRole("button", { name: "Resume trail: Karaage" }));
    expect(screen.getByRole("heading", { name: "Karaage" })).toBeInTheDocument();
  });
});

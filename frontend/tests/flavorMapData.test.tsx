import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";

import type { RecipeSummary, Starter } from "../src/features/recipes/api";
import { FlavorMapView } from "../src/features/flavorMap/FlavorMapPage";
import { iconFor, recipePath, toMapRecipes } from "../src/features/flavorMap/fromRecipes";

function recipe(overrides: Partial<RecipeSummary>): RecipeSummary {
  return {
    id: "11111111-1111-4111-8111-111111111111",
    title: "Cumin beef with onions",
    base_servings: "2",
    cuisine: "Chinese",
    flavors: ["charred", "savory"],
    tags: [],
    total_minutes: 25,
    source: "manual",
    source_ref: null,
    archived_at: null,
    availability: { tier: "can_make_now", missing: [], mapped_count: 4, probably: false },
    ...overrides,
  };
}

function starter(overrides: Partial<Starter>): Starter {
  return {
    slug: "carne-asada-tacos",
    title: "Carne asada tacos",
    description: "Charred, citrusy",
    cuisine: "Mexican",
    flavors: ["charred", "citrusy"],
    tags: ["mexican"],
    base_servings: "4",
    yield_text: null,
    total_minutes: 50,
    ingredients: [],
    instructions: "",
    references: [],
    attribution: "Kitchen starter",
    ...overrides,
  };
}

describe("recipes → flavor map dishes", () => {
  it("maps tiers, the missing ingredient, cuisine and flavors", () => {
    const dishes = toMapRecipes(
      [
        recipe({}),
        recipe({
          id: "22222222-2222-4222-8222-222222222222",
          title: "Bulgogi bowls",
          cuisine: "Korean BBQ",
          availability: {
            tier: "almost",
            missing: ["Asian pear"],
            mapped_count: 5,
            probably: false,
          },
        }),
        recipe({
          id: "33333333-3333-4333-8333-333333333333",
          title: "Mystery stew",
          cuisine: null,
          flavors: [],
          availability: {
            tier: "needs_more",
            missing: ["a", "b"],
            mapped_count: 2,
            probably: false,
          },
        }),
      ],
      [],
    );
    expect(dishes.map((d) => [d.title, d.cuisine, d.status, d.missing])).toEqual([
      ["Cumin beef with onions", "Chinese", "ready", undefined],
      ["Bulgogi bowls", "Korean BBQ", "missing_one", "Asian pear"],
      ["Mystery stew", "Other", "later", undefined],
    ]);
    expect(dishes[0]?.flavors).toEqual(["charred", "savory"]);
  });

  it("adds starters once, hides copied ones and archived recipes", () => {
    const copied = recipe({
      id: "44444444-4444-4444-8444-444444444444",
      title: "Carne asada tacos",
      cuisine: "Mexican",
      source: "starter",
      source_ref: "carne-asada-tacos",
    });
    const archived = recipe({
      id: "55555555-5555-4555-8555-555555555555",
      archived_at: "2026-12-01T00:00:00Z",
    });
    const dishes = toMapRecipes(
      [copied, archived],
      [starter({}), starter({ slug: "lemon-rice", title: "Lemon rice", cuisine: "Indian" })],
    );
    expect(dishes.map((d) => d.id)).toEqual([copied.id, "starter:lemon-rice"]);
    expect(dishes[1]?.status).toBe("later");
  });

  it("links dishes to their recipe or starter page", () => {
    expect(recipePath("starter:lemon-rice")).toBe("/recipes/starters/lemon-rice");
    expect(recipePath("abc")).toBe("/recipes/abc");
    expect(iconFor("Carne asada tacos")).toBe("🌮");
    expect(iconFor("Something new")).toBeUndefined();
  });
});

describe("flavor map page", () => {
  it("shows real dishes and opens the chosen recipe", async () => {
    const onOpen = vi.fn();
    render(
      <MemoryRouter>
        <FlavorMapView
          recipes={[recipe({})]}
          starters={[starter({})]}
          loading={false}
          error={null}
          onOpenRecipe={onOpen}
        />
      </MemoryRouter>,
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Cumin beef with onions, Chinese: Can make now" }),
    );
    const details = screen.getByRole("region", { name: "Selected dish" });
    // Follow the shared "charred" flavor into the Mexican starter.
    expect(
      within(details).getByRole("button", { name: "Follow charred → Carne asada tacos" }),
    ).toBeInTheDocument();
    await userEvent.click(within(details).getByRole("button", { name: "Open recipe" }));
    expect(onOpen).toHaveBeenCalledWith("11111111-1111-4111-8111-111111111111");
  });

  it("explains an empty collection", () => {
    render(
      <MemoryRouter>
        <FlavorMapView
          recipes={[]}
          starters={[]}
          loading={false}
          error={null}
          onOpenRecipe={vi.fn()}
        />
      </MemoryRouter>,
    );
    expect(screen.getByText(/No recipes yet/)).toBeInTheDocument();
  });
});

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../src/api/client";
import { availabilityLabel } from "../src/features/recipes/availability";
import { EMPTY_DASHBOARD, fakeApi, json, signedInRoutes, type Call, type Handler } from "./fakeApi";
import { renderApp } from "./render";

type Recipe = Schemas["RecipeOut"];
type Preview = Schemas["PreviewOut"];
type IngredientPreview = Schemas["IngredientPreview"];

const RID = "recipe-1";
const FLOUR = "prod-flour";

const CAN_MAKE: Schemas["Availability"] = {
  tier: "can_make_now",
  missing: [],
  probably: false,
  mapped_count: 1,
};

const RECIPE: Recipe = {
  id: RID,
  title: "Pancakes",
  description: null,
  base_servings: "4",
  yield_text: null,
  instructions: "1. Mix.\n2. Fry.",
  tags: ["breakfast"],
  cuisine: null,
  flavors: [],
  total_minutes: 20,
  source: "manual",
  source_ref: null,
  archived_at: null,
  version: 3,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
  ingredients: [
    {
      id: "ing-flour",
      label: "flour",
      note: null,
      product_id: FLOUR,
      product_name: "Flour",
      linked_recipe_id: null,
      linked_recipe_title: null,
      quantity: "200",
      unit: "g",
      optional: false,
    },
    {
      id: "ing-salt",
      label: "salt",
      note: null,
      product_id: null,
      product_name: null,
      linked_recipe_id: null,
      linked_recipe_title: null,
      quantity: null,
      unit: null,
      optional: false,
    },
  ],
  availability: CAN_MAKE,
};

function line(overrides: Partial<IngredientPreview>): IngredientPreview {
  return {
    ingredient_id: "ing-flour",
    label: "flour",
    note: null,
    optional: false,
    product_id: FLOUR,
    product_name: "Flour",
    linked_recipe_id: null,
    status: "covered",
    amount_text: "200 g",
    required: "200.000000",
    unit: "g",
    allocated: "200.000000",
    shortage: null,
    needs_check: false,
    allocations: [
      {
        batch_id: "batch-1",
        quantity: "200.000000",
        unit: "g",
        expected_version: 2,
        expires_on: "2027-01-10",
        estimated: true,
        location_id: "loc-1",
      },
    ],
    past_date_packages: [],
    unknown_packages: [],
    ...overrides,
  };
}

const SALT = line({
  ingredient_id: "ing-salt",
  label: "salt",
  product_id: null,
  product_name: null,
  status: "unmapped",
  amount_text: null,
  required: null,
  unit: null,
  allocated: null,
  allocations: [],
});

function preview(overrides: Partial<Preview> = {}): Preview {
  return {
    recipe_id: RID,
    recipe_version: 3,
    servings: "4",
    scale: "1",
    include_optional: false,
    ingredients: [line({}), SALT],
    complete_possible: true,
    tier: "can_make_now",
    ...overrides,
  };
}

const COOK: Schemas["CookResponse"] = {
  cook: {
    id: "cook-1",
    recipe_id: RID,
    recipe_title: "Pancakes",
    recipe_version: 3,
    servings: "4",
    mode: "complete",
    cooked_at: "2026-12-26T12:00:00Z",
    actor_display_name: "Test Owner",
    deducted: [{ product_id: FLOUR, product_name: "Flour", quantity: "200.000000", unit: "g" }],
    not_deducted: [{ label: "salt", reason: "Not linked to stock" }],
  },
  batches: [],
  event_ids: [],
  affected_product_ids: [FLOUR],
};

function routes(extra: Record<string, Handler> = {}): Record<string, Handler> {
  return {
    ...signedInRoutes(),
    "GET /api/v1/households/:hid/recipes/:rid": () => json(200, RECIPE),
    "POST /api/v1/households/:hid/recipes/:rid/preview": () => json(200, preview()),
    "GET /api/v1/households/:hid/recipe-cooks": () => json(200, { items: [], next_cursor: null }),
    "GET /api/v1/households/:hid/batches": () => json(200, { items: [], next_cursor: null }),
    "GET /api/v1/households/:hid/products": () =>
      json(200, {
        items: [
          {
            id: FLOUR,
            name: "Flour",
            brand: null,
            barcode: null,
            category_id: null,
            base_unit: "g",
            default_location_id: null,
            notes: null,
            package_quantity: null,
            package_label: null,
            kind: "ingredient",
            source: "manual",
            archived_at: null,
            created_at: "2026-12-01T00:00:00Z",
            updated_at: "2026-12-01T00:00:00Z",
          },
        ],
        next_cursor: null,
      }),
    "GET /api/v1/households/:hid/recipes": () =>
      json(200, {
        items: [
          {
            id: RID,
            title: "Pancakes",
            tags: ["breakfast"],
            cuisine: null,
            flavors: [],
            total_minutes: 20,
            base_servings: "4",
            source: "manual",
            source_ref: null,
            archived_at: null,
            availability: CAN_MAKE,
          },
        ],
        next_cursor: null,
      }),
    ...extra,
  };
}

const posts = (calls: Call[], suffix: string): Call[] =>
  calls.filter((c) => c.method === "POST" && c.path.endsWith(suffix));

describe("availability labels", () => {
  it("names what's missing, in words", () => {
    expect(availabilityLabel(CAN_MAKE)).toBe("Can make now");
    expect(availabilityLabel({ ...CAN_MAKE, probably: true })).toBe("Probably can make now");
    expect(
      availabilityLabel({ tier: "almost", missing: ["eggs"], probably: false, mapped_count: 2 }),
    ).toBe("Almost: need eggs");
    expect(availabilityLabel({ ...CAN_MAKE, mapped_count: 0 })).toBe(
      "No ingredients linked to stock",
    );
  });
});

describe("recipe page", () => {
  it("previews, cooks with an idempotency key, then offers the post-cook review", async () => {
    const { calls } = fakeApi(
      routes({ "POST /api/v1/households/:hid/recipes/:rid/cook": () => json(200, COOK) }),
    );
    renderApp(`/recipes/${RID}`);
    const list = await screen.findByRole("list", { name: "Ingredients" });
    expect(await within(list).findByText("Have enough")).toBeInTheDocument();
    expect(within(list).getByText("Not linked to stock")).toBeInTheDocument();
    expect(posts(calls, "/cook")).toHaveLength(0); // viewing never cooks
    await userEvent.click(screen.getByRole("button", { name: "Cook it" }));
    await waitFor(() => {
      expect(posts(calls, "/cook")).toHaveLength(1);
    });
    const call = posts(calls, "/cook")[0];
    expect(call?.headers.get("Idempotency-Key")).toMatch(/^[0-9a-f-]{36}$/);
    expect(call?.body).toEqual({
      recipe_version: 3,
      servings: "4",
      mode: "complete",
      acknowledge_partial: false,
      include_optional: false,
      acknowledged_past_batch_ids: [],
      allocations: [
        {
          ingredient_id: "ing-flour",
          batch_id: "batch-1",
          quantity: "200.000000",
          expected_version: 2,
        },
      ],
    });
    expect(await screen.findByText(/Recorded the cook of 4 servings/)).toBeInTheDocument();
    expect(screen.getByText("salt: Not linked to stock")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Save leftovers" })).toHaveAttribute(
      "href",
      "/leftovers/new?name=Pancakes&cook=cook-1",
    );
  });

  it("turns reference URLs in the description into links", async () => {
    fakeApi(
      routes({
        "GET /api/v1/households/:hid/recipes/:rid": () =>
          json(200, {
            ...RECIPE,
            description:
              "charred, citrusy\n\nReferences:\nhttps://example.org/tacos.\njavascript:alert(1)",
          }),
      }),
    );
    renderApp(`/recipes/${RID}`);
    const link = await screen.findByRole("link", { name: "https://example.org/tacos" });
    expect(link).toHaveAttribute("href", "https://example.org/tacos");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.queryByRole("link", { name: /javascript/ })).not.toBeInTheDocument();
  });

  it("asks to confirm rough amounts close to what's needed", async () => {
    fakeApi(
      routes({
        "POST /api/v1/households/:hid/recipes/:rid/preview": () =>
          json(200, preview({ ingredients: [line({ needs_check: true }), SALT] })),
      }),
    );
    renderApp(`/recipes/${RID}`);
    expect(
      await screen.findByRole("heading", { name: "Check the amounts that matter" }),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Looks right" }));
    expect(
      screen.queryByRole("heading", { name: "Check the amounts that matter" }),
    ).not.toBeInTheDocument();
  });

  it("needs an explicit acknowledgement for a partial cook", async () => {
    const { calls } = fakeApi(
      routes({
        "POST /api/v1/households/:hid/recipes/:rid/preview": () =>
          json(
            200,
            preview({
              complete_possible: false,
              ingredients: [
                line({ status: "short", shortage: "50.000000", allocated: "150.000000" }),
                SALT,
              ],
            }),
          ),
        "POST /api/v1/households/:hid/recipes/:rid/cook": () =>
          json(200, { ...COOK, cook: { ...COOK.cook, mode: "partial" } }),
      }),
    );
    renderApp(`/recipes/${RID}`);
    expect(await screen.findByText("Short 50 g")).toBeInTheDocument();
    const record = screen.getByRole("button", { name: "Record what I used" });
    expect(record).toBeDisabled();
    await userEvent.click(screen.getByLabelText(/Record a partial cook/));
    await userEvent.click(record);
    await waitFor(() => {
      expect(posts(calls, "/cook")[0]?.body).toMatchObject({
        mode: "partial",
        acknowledge_partial: true,
      });
    });
  });

  it("re-previews at a new serving size", async () => {
    const { calls } = fakeApi(routes());
    renderApp(`/recipes/${RID}`);
    const servings = await screen.findByLabelText("Servings");
    await userEvent.clear(servings);
    await userEvent.type(servings, "2");
    await waitFor(() => {
      expect(
        posts(calls, "/preview").some((c) => (c.body as { servings: string }).servings === "2"),
      ).toBe(true);
    });
  });
});

describe("recipe editor", () => {
  it("creates a recipe with a linked ingredient", async () => {
    const { calls, router } = (() => {
      const api = fakeApi(
        routes({ "POST /api/v1/households/:hid/recipes": () => json(201, RECIPE) }),
      );
      const rendered = renderApp("/recipes/new");
      return { calls: api.calls, router: rendered.router };
    })();
    await userEvent.type(await screen.findByLabelText("Title"), "Pancakes");
    await userEvent.type(screen.getByLabelText("Ingredient 1"), "flour");
    await userEvent.type(screen.getByLabelText("Amount for ingredient 1"), "200");
    await userEvent.selectOptions(screen.getByLabelText("Unit for ingredient 1"), "g");
    await waitFor(() => {
      expect(screen.getByRole("option", { name: "Flour" })).toBeInTheDocument();
    });
    await userEvent.selectOptions(screen.getByLabelText("Product for ingredient 1"), "Flour");
    await userEvent.type(screen.getByLabelText("Tags (comma separated)"), "Snack, Quick bite");
    await userEvent.click(screen.getByRole("button", { name: "Save recipe" }));
    await waitFor(() => {
      expect(posts(calls, "/recipes")).toHaveLength(1);
    });
    expect(posts(calls, "/recipes")[0]?.body).toMatchObject({
      title: "Pancakes",
      base_servings: "4",
      tags: ["snack", "quick-bite"],
      cuisine: null,
      flavors: [],
      ingredients: [
        { label: "flour", product_id: FLOUR, quantity: "200", unit: "g", optional: false },
      ],
    });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/recipes/${RID}`);
    });
  });

  it("asks for an amount and unit together", async () => {
    fakeApi(routes());
    renderApp("/recipes/new");
    await userEvent.type(await screen.findByLabelText("Title"), "X");
    await userEvent.type(screen.getByLabelText("Ingredient 1"), "flour");
    await userEvent.type(screen.getByLabelText("Amount for ingredient 1"), "200");
    await userEvent.click(screen.getByRole("button", { name: "Save recipe" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/needs both an amount and a unit/);
  });
});

describe("starter recipes", () => {
  it("copies a starter with the confirmed matches", async () => {
    const starter: Schemas["StarterDetail"] = {
      starter: {
        slug: "toast",
        title: "Toast",
        description: "fast",
        cuisine: "Pantry",
        flavors: ["sweet"],
        tags: ["snack"],
        base_servings: "1",
        yield_text: null,
        total_minutes: null,
        ingredients: [
          {
            label: "bread flour",
            note: null,
            quantity: "2",
            unit: "g",
            optional: false,
            links: [],
          },
          { label: "salt", note: null, quantity: null, unit: null, optional: false, links: [] },
        ],
        instructions: "1. Toast.",
        references: ["https://example.org/toast"],
        attribution: "Cesium Kitchen starter version",
      },
      matches: [
        { index: 0, product_id: FLOUR, product_name: "Flour", kind: "partial" },
        { index: 1, product_id: null, product_name: null, kind: "staple" },
      ],
      availability: CAN_MAKE,
      copied_recipe_id: null,
      linked_titles: {},
    };
    const { calls } = fakeApi(
      routes({
        "GET /api/v1/households/:hid/starter-recipes/:slug": () => json(200, starter),
        "POST /api/v1/households/:hid/starter-recipes/:slug/copy": () => json(201, RECIPE),
      }),
    );
    renderApp("/recipes/starters/toast");
    expect(await screen.findByRole("heading", { name: "Toast" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "https://example.org/toast" })).toHaveAttribute(
      "rel",
      "noopener noreferrer",
    );
    await waitFor(() => {
      expect(screen.getByLabelText("Product for bread flour")).toHaveValue(FLOUR);
    });
    await userEvent.click(screen.getByRole("button", { name: "Copy to my recipes" }));
    await waitFor(() => {
      expect(posts(calls, "/copy")[0]?.body).toEqual({ products: [FLOUR, null] });
    });
  });
});

describe("home menus", () => {
  it("shows make-now picks and adds an unlock only when asked", async () => {
    const suggestion = (id: string, title: string, tier: Schemas["SuggestedRecipe"]["tier"]) => ({
      source: "household" as const,
      id,
      title,
      tags: [],
      cuisine: null,
      flavors: [],
      total_minutes: null,
      quick: false,
      tier,
      missing: tier === "almost" ? ["cheese"] : [],
      probably: false,
      used_picked: [],
      earliest_expiry: null,
    });
    const { calls } = fakeApi({
      ...routes(),
      "GET /api/v1/households/:hid/shopping-lists": () =>
        json(200, {
          items: [
            {
              id: "list-1",
              name: "Shopping list",
              status: "active",
              open_count: 0,
              checked_count: 0,
              created_at: "2026-12-01T00:00:00Z",
              updated_at: "2026-12-01T00:00:00Z",
            },
          ],
          next_cursor: null,
        }),
      "GET /api/v1/households/:hid/recipe-suggestions": ({ url }) =>
        json(200, {
          mode: url.searchParams.get("mode"),
          can_make_now: [suggestion("r1", "Pancakes", "can_make_now")],
          almost: [suggestion("r2", "Omelette", "almost")],
          ranked:
            url.searchParams.get("mode") === "use_up"
              ? [{ ...suggestion("r3", "Custard", "can_make_now"), used_picked: ["prod-milk"] }]
              : [],
          unlocks: [
            {
              product_id: "prod-cheese",
              label: "Cheese",
              unlocks: 2,
              recipes: ["Omelette", "Toastie"],
            },
          ],
        }),
      "POST /api/v1/households/:hid/shopping-lists/:lid/items": () => json(201, {}),
      "GET /api/v1/households/:hid/dashboard": () =>
        json(200, {
          ...EMPTY_DASHBOARD,
          expiring_soon: [
            {
              product_id: "prod-milk",
              product_name: "Milk",
              batch: {
                id: "b1",
                product_id: "prod-milk",
                location_id: "loc-1",
                quantity_mode: "measured",
                quantity_remaining: "500.000000",
                unit: "ml",
                quantity_estimated: true,
                status: "active",
                purchased_at: null,
                expires_on: "2026-12-27",
                opened_at: null,
                origin_batch_id: null,
                remind_on: null,
                version: 1,
                notes: null,
                expiry_bucket: "within_3_days",
                days_until_expiry: 1,
                created_at: "2026-12-01T00:00:00Z",
                updated_at: "2026-12-01T00:00:00Z",
              },
            },
          ],
        }),
    });
    renderApp("/");
    const now = await screen.findByRole("list", { name: "Can make now" });
    expect(within(now).getByText("Pancakes")).toBeInTheDocument();
    expect(
      within(screen.getByRole("list", { name: "Almost" })).getByText(/need cheese/),
    ).toBeInTheDocument();
    expect(posts(calls, "/items")).toHaveLength(0);
    await userEvent.click(screen.getByRole("button", { name: "Add Cheese to the shopping list" }));
    await waitFor(() => {
      expect(posts(calls, "/items")[0]?.body).toEqual({ product_id: "prod-cheese" });
    });
    // Use something up: the expiring milk is pre-picked.
    expect(screen.getByRole("checkbox", { name: "Milk" })).toBeChecked();
    const used = await screen.findByRole("list", { name: "Recipes that use them" });
    expect(within(used).getByText("Custard")).toBeInTheDocument();
    expect(
      calls.some((c) => c.path.endsWith("/recipe-suggestions") && c.path && c.method === "GET"),
    ).toBe(true);
  });
});

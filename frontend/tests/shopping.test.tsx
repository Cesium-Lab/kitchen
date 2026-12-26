import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../src/api/client";
import {
  formatAmount,
  itemAmountText,
  linePrefill,
  unitChoices,
} from "../src/features/shopping/amounts";
import {
  apiError,
  EMPTY_DASHBOARD,
  fakeApi,
  json,
  signedInRoutes,
  type Call,
  type Handler,
} from "./fakeApi";
import { renderApp } from "./render";

type Product = Schemas["ProductOut"];
type Item = Schemas["ShoppingItemOut"];
type Amount = Schemas["Amount"];

const LIST_ID = "list-1";
const FRIDGE = { id: "loc-fridge", name: "Fridge", kind: "fridge", archived_at: null };

function product(overrides: Partial<Product>): Product {
  return {
    id: "prod-eggs",
    name: "Eggs",
    brand: null,
    barcode: null,
    category_id: null,
    base_unit: "each",
    default_location_id: FRIDGE.id,
    notes: null,
    package_quantity: "12.000000",
    package_label: "carton",
    kind: "ingredient",
    source: "manual",
    archived_at: null,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
    ...overrides,
  };
}

const EGGS = product({});
const MILK = product({
  id: "prod-milk",
  name: "Milk",
  base_unit: "ml",
  package_quantity: null,
  package_label: null,
});

function amount(
  quantity: string,
  unit: Amount["unit"],
  display: string,
  displayUnit: Amount["display_unit"],
): Amount {
  return { quantity, unit, display_quantity: display, display_unit: displayUnit };
}

function item(overrides: Partial<Item>): Item {
  return {
    id: "item-1",
    list_id: LIST_ID,
    product_id: null,
    product_name: null,
    label: "Paper towels",
    target: null,
    purchased: null,
    remaining: null,
    status: "open",
    notes: null,
    version: 1,
    created_at: "2026-12-26T10:00:00Z",
    updated_at: "2026-12-26T10:00:00Z",
    purchased_at: null,
    ...overrides,
  };
}

const EGG_ITEM = item({
  id: "item-eggs",
  product_id: EGGS.id,
  product_name: "Eggs",
  label: "Eggs",
  target: amount("24.000000", "each", "2", "package"),
  remaining: amount("24.000000", "each", "2", "package"),
});

function shopRoutes(items: Item[], extra: Record<string, Handler> = {}): Record<string, Handler> {
  return {
    ...signedInRoutes(),
    "GET /api/v1/households/:hid/locations": () =>
      json(200, { items: [FRIDGE], next_cursor: null }),
    "GET /api/v1/households/:hid/products": () =>
      json(200, { items: [EGGS, MILK], next_cursor: null }),
    "GET /api/v1/households/:hid/shopping-lists": () =>
      json(200, {
        items: [
          {
            id: LIST_ID,
            name: "Shopping list",
            status: "active",
            open_count: items.length,
            checked_count: 0,
            created_at: "2026-12-01T00:00:00Z",
            updated_at: "2026-12-01T00:00:00Z",
          },
        ],
        next_cursor: null,
      }),
    "GET /api/v1/households/:hid/shopping-lists/:lid": () =>
      json(200, {
        id: LIST_ID,
        name: "Shopping list",
        status: "active",
        items,
        recently_purchased: [],
        created_at: "2026-12-01T00:00:00Z",
        updated_at: "2026-12-01T00:00:00Z",
      }),
    "GET /api/v1/households/:hid/shopping-lists/:lid/suggestions": () => json(200, { items: [] }),
    "GET /api/v1/households/:hid/purchases": () => json(200, { items: [], next_cursor: null }),
    ...extra,
  };
}

const by = (calls: Call[], method: string, suffix: string): Call[] =>
  calls.filter((c) => c.method === method && c.path.endsWith(suffix));

describe("shopping amounts", () => {
  it("offers packages first for sized products", () => {
    expect(unitChoices(EGGS).map((u) => u.value)).toEqual(["package", "each"]);
    expect(unitChoices(MILK)[0]?.value).toBe("ml");
    expect(unitChoices(null).map((u) => u.value)).toContain("lb");
  });

  it("formats amounts in the chosen unit", () => {
    expect(formatAmount(amount("24", "each", "2", "package"), "carton")).toBe("2 cartons");
    expect(formatAmount(amount("1500", "ml", "1.5", "l"))).toBe("1.5 L");
    expect(formatAmount(amount("6", "each", "6", "each"))).toBe("6");
    const partial = item({
      target: amount("12", "each", "12", "each"),
      purchased: amount("6", "each", "6", "each"),
      remaining: amount("6", "each", "6", "each"),
    });
    expect(itemAmountText(partial)).toBe("6 of 12 left");
  });

  it("prefills checkout with what's left, in whole packages when sized", () => {
    expect(linePrefill(EGG_ITEM, EGGS)).toEqual({ quantity: "12", unit: "each", packageCount: 2 });
    const milk = item({
      target: amount("1500.000000", "ml", "1.5", "l"),
      remaining: amount("1500.000000", "ml", "1.5", "l"),
    });
    expect(linePrefill(milk, MILK)).toEqual({ quantity: "1500", unit: "ml", packageCount: 1 });
    expect(linePrefill(item({}), null)).toEqual({ quantity: "1", unit: "each", packageCount: 1 });
  });
});

describe("shopping page", () => {
  it("ticking sends the item version and never touches stock", async () => {
    const { calls } = fakeApi(
      shopRoutes([EGG_ITEM], {
        "PATCH /api/v1/households/:hid/shopping-lists/:lid/items/:iid": () =>
          json(200, { ...EGG_ITEM, status: "checked", version: 2 }),
      }),
    );
    renderApp("/shopping");
    const list = await screen.findByRole("list", { name: "To buy" });
    expect(within(list).getByText(/2 cartons/)).toBeInTheDocument();
    await userEvent.click(within(list).getByRole("checkbox", { name: /Eggs/ }));
    // Shown at once, sent only after the box has stayed unchanged for a second.
    expect(
      within(screen.getByRole("list", { name: "In the cart" })).getByRole("checkbox", {
        name: /Eggs/,
      }),
    ).toBeChecked();
    expect(by(calls, "PATCH", "/items/item-eggs")).toHaveLength(0);
    await waitFor(
      () => {
        expect(by(calls, "PATCH", "/items/item-eggs")).toHaveLength(1);
      },
      { timeout: 3000 },
    );
    expect(by(calls, "PATCH", "/items/item-eggs")[0]?.body).toEqual({
      expected_version: 1,
      checked: true,
    });
    expect(calls.some((c) => c.path.endsWith("/batches"))).toBe(false);
  });

  it("a quick tick and untick never reaches the server", async () => {
    const { calls } = fakeApi(shopRoutes([EGG_ITEM]));
    renderApp("/shopping");
    const toBuy = await screen.findByRole("list", { name: "To buy" });
    await userEvent.click(within(toBuy).getByRole("checkbox", { name: /Eggs/ }));
    const cart = screen.getByRole("list", { name: "In the cart" });
    await userEvent.click(within(cart).getByRole("checkbox", { name: /Eggs/ }));
    expect(
      within(screen.getByRole("list", { name: "To buy" })).getByRole("checkbox", { name: /Eggs/ }),
    ).not.toBeChecked();
    await new Promise((resolve) => setTimeout(resolve, 1500));
    expect(by(calls, "PATCH", "/items/item-eggs")).toHaveLength(0);
  });

  it("adds a free-text item with an amount", async () => {
    const { calls } = fakeApi(
      shopRoutes([], {
        "POST /api/v1/households/:hid/shopping-lists/:lid/items": ({ body }) =>
          json(201, item({ label: (body as { label: string }).label })),
      }),
    );
    renderApp("/shopping");
    await userEvent.type(await screen.findByLabelText("What to buy"), "Foil");
    await userEvent.type(screen.getByLabelText("Amount"), "2");
    await userEvent.click(screen.getByRole("button", { name: "Add to list" }));
    await waitFor(() => {
      expect(by(calls, "POST", "/items")).toHaveLength(1);
    });
    expect(by(calls, "POST", "/items")[0]?.body).toEqual({
      label: "Foil",
      quantity: "2",
      unit: "each",
    });
  });

  it("adds a suggestion only when asked, with the suggested amount", async () => {
    const suggestion: Schemas["LowStockItem"] = {
      product_id: EGGS.id,
      product_name: "Eggs",
      default_location_id: FRIDGE.id,
      package_label: "carton",
      min: amount("24.000000", "each", "2", "package"),
      stock: { measured_total: "4.000000", unit: "each", unknown_package_count: 1 },
      confidence: "incomplete",
      pending: "0.000000",
      on_list: false,
      suggested: amount("24.000000", "each", "2", "package"),
    };
    const { calls } = fakeApi(
      shopRoutes([], {
        "GET /api/v1/households/:hid/shopping-lists/:lid/suggestions": () =>
          json(200, { items: [suggestion] }),
        "POST /api/v1/households/:hid/shopping-lists/:lid/items": () => json(201, EGG_ITEM),
      }),
    );
    renderApp("/shopping");
    const low = await screen.findByRole("list", { name: "Running low" });
    expect(within(low).getByText(/may already have enough/)).toBeInTheDocument();
    expect(by(calls, "POST", "/items")).toHaveLength(0);
    await userEvent.click(within(low).getByRole("button", { name: "Add 2 cartons: Eggs" }));
    await waitFor(() => {
      expect(by(calls, "POST", "/items")[0]?.body).toEqual({
        product_id: EGGS.id,
        quantity: "2",
        unit: "package",
      });
    });
  });

  it("shows low stock on the dashboard", async () => {
    fakeApi({
      ...shopRoutes([]),
      "GET /api/v1/households/:hid/dashboard": () =>
        json(200, {
          ...EMPTY_DASHBOARD,
          low_stock_count: 1,
          low_stock: [
            {
              product_id: MILK.id,
              product_name: "Milk",
              default_location_id: null,
              package_label: null,
              min: amount("2000.000000", "ml", "2", "l"),
              stock: { measured_total: "500.000000", unit: "ml", unknown_package_count: 0 },
              confidence: "complete",
              pending: "1500.000000",
              on_list: true,
              suggested: null,
            },
          ],
        }),
    });
    renderApp("/");
    const low = await screen.findByRole("list", { name: "Running low" });
    expect(within(low).getByText(/Have 500 ml · keep 2 L/)).toBeInTheDocument();
    expect(within(low).getByText("On your list")).toBeInTheDocument();
  });
});

describe("checkout", () => {
  it("reviews ticked items and checks out in one idempotent request", async () => {
    const eggs = { ...EGG_ITEM, status: "checked" as const, version: 2 };
    const towels = item({ id: "item-towels", status: "checked", version: 3 });
    const { calls } = fakeApi(
      shopRoutes([eggs, towels], {
        "POST /api/v1/households/:hid/shopping-lists/:lid/checkout": () =>
          json(200, { receipt_id: "r1", batches: [], event_ids: [], items: [] }),
      }),
    );
    const { router } = renderApp(`/shopping/checkout?list=${LIST_ID}`);
    await screen.findByRole("heading", { name: "Check out" });
    expect(screen.getByText(/Stocking as/)).toHaveTextContent("Eggs");

    await userEvent.click(screen.getByRole("button", { name: "Confirm 2 items" }));
    expect(await screen.findByText(/Choose a product, create one/)).toBeInTheDocument();
    expect(by(calls, "POST", "/checkout")).toHaveLength(0);

    await userEvent.selectOptions(
      screen.getByLabelText("Stock it as"),
      "Bought it, but don't track it in inventory",
    );
    const prices = screen.getAllByLabelText("Price paid (optional)");
    await userEvent.type(prices[0] as HTMLElement, "4.99");
    await userEvent.type(screen.getByLabelText("Store (optional)"), "Corner shop");
    await userEvent.click(screen.getByRole("button", { name: "Confirm 2 items" }));

    await waitFor(() => {
      expect(by(calls, "POST", "/checkout")).toHaveLength(1);
    });
    const call = by(calls, "POST", "/checkout")[0];
    expect(call?.headers.get("Idempotency-Key")).toMatch(/^[0-9a-f-]{36}$/);
    expect(call?.body).toEqual({
      merchant: "Corner shop",
      lines: [
        {
          shopping_item_id: "item-eggs",
          expected_version: 2,
          stock: true,
          location_id: FRIDGE.id,
          package_count: 2,
          expires_on: null,
          mark_complete: false,
          quantity_mode: "measured",
          quantity: "12",
          unit: "each",
          purchase_total: "4.99",
        },
        { shopping_item_id: "item-towels", expected_version: 3, stock: false },
      ],
    });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/shopping");
    });
  });

  it("asks to mark a free-text item done when its amount can't match the product", async () => {
    const paper = item({
      id: "item-paper",
      label: "paper",
      status: "checked",
      target: amount("5000.000000", "g", "5", "kg"),
      remaining: amount("5000.000000", "g", "5", "kg"),
    });
    const { calls } = fakeApi(
      shopRoutes([paper], {
        "POST /api/v1/households/:hid/shopping-lists/:lid/checkout": () =>
          json(200, { receipt_id: "r1", batches: [], event_ids: [], items: [] }),
      }),
    );
    renderApp(`/shopping/checkout?list=${LIST_ID}`);
    await userEvent.selectOptions(await screen.findByLabelText("Stock it as"), "Milk");
    expect(
      screen.getByText(/can't be compared with how this product is tracked/),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("I don't know how much"));
    await userEvent.click(screen.getByRole("button", { name: "Confirm 1 item" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Tick “Done with this item”/);
    expect(by(calls, "POST", "/checkout")).toHaveLength(0);

    await userEvent.click(screen.getByLabelText("Done with this item, even if I bought less"));
    await userEvent.click(screen.getByRole("button", { name: "Confirm 1 item" }));
    await waitFor(() => {
      expect(by(calls, "POST", "/checkout")).toHaveLength(1);
    });
    expect(by(calls, "POST", "/checkout")[0]?.body).toMatchObject({
      merchant: null,
      lines: [{ product_id: MILK.id, quantity_mode: "unknown", mark_complete: true }],
    });
  });

  it("an item ticked elsewhere during review appears instead of crashing", async () => {
    const paper = item({ id: "item-paper", label: "paper", status: "checked" });
    const towels = item({ id: "item-towels", label: "Paper towels", status: "checked" });
    let listCalls = 0;
    const { calls } = fakeApi(
      shopRoutes([], {
        // First load: one ticked item. After the new product is created the list
        // refetches, and meanwhile someone else ticked a second item.
        "GET /api/v1/households/:hid/shopping-lists/:lid": () => {
          listCalls += 1;
          return json(200, {
            id: LIST_ID,
            name: "Shopping list",
            status: "active",
            items: listCalls === 1 ? [paper] : [paper, towels],
            recently_purchased: [],
            created_at: "2026-12-01T00:00:00Z",
            updated_at: "2026-12-01T00:00:00Z",
          });
        },
        "POST /api/v1/households/:hid/products": () =>
          json(201, product({ id: "prod-paper", name: "paper", package_quantity: null })),
        "POST /api/v1/households/:hid/shopping-lists/:lid/checkout": () =>
          apiError(409, "STALE_ITEM_VERSION", "This item changed. Refresh and review."),
      }),
    );
    renderApp(`/shopping/checkout?list=${LIST_ID}`);
    await userEvent.selectOptions(
      await screen.findByLabelText("Stock it as"),
      "New product named “paper”",
    );
    await userEvent.click(screen.getByRole("button", { name: "Confirm 1 item" }));
    // The refetched list brings the new item; it gets its own card.
    expect(await screen.findByRole("region", { name: "Paper towels" })).toBeInTheDocument();
    await waitFor(() => {
      expect(by(calls, "POST", "/checkout")).toHaveLength(1);
    });
    // Only the item that was reviewed was sent.
    const sent = by(calls, "POST", "/checkout")[0]?.body as { lines: unknown[] };
    expect(sent.lines).toHaveLength(1);
  });

  it("can leave an item for later", async () => {
    const eggs = { ...EGG_ITEM, status: "checked" as const };
    fakeApi(shopRoutes([eggs]));
    renderApp(`/shopping/checkout?list=${LIST_ID}`);
    await userEvent.click(await screen.findByRole("button", { name: "Leave it for later" }));
    expect(screen.getByRole("button", { name: "Confirm 0 items" })).toBeDisabled();
  });
});

describe("low-stock alert on a product", () => {
  it("sets a threshold in packages", async () => {
    const { calls } = fakeApi({
      ...shopRoutes([]),
      "GET /api/v1/households/:hid/products/:pid": () => json(200, EGGS),
      "GET /api/v1/households/:hid/batches": () => json(200, { items: [], next_cursor: null }),
      "GET /api/v1/households/:hid/events": () => json(200, { items: [], next_cursor: null }),
      "PUT /api/v1/households/:hid/products/:pid/threshold": () =>
        json(200, {
          product_id: EGGS.id,
          product_name: "Eggs",
          threshold: {
            min: amount("12.000000", "each", "1", "package"),
            enabled: true,
            updated_at: "2026-12-26T12:00:00Z",
          },
          stock: { measured_total: "0.000000", unit: "each", unknown_package_count: 0 },
          low: true,
        }),
    });
    renderApp(`/inventory/products/${EGGS.id}`);
    await userEvent.click(await screen.findByRole("button", { name: "Set a low-stock alert" }));
    await userEvent.type(screen.getByLabelText("Keep at least"), "1");
    expect(screen.getByLabelText("Unit")).toHaveValue("package");
    await userEvent.click(screen.getByRole("button", { name: "Save alert" }));
    await waitFor(() => {
      expect(by(calls, "PUT", "/threshold")[0]?.body).toEqual({
        min_quantity: "1",
        unit: "package",
        enabled: true,
      });
    });
  });
});

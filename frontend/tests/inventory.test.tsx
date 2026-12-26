import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../src/api/client";
import { apiError, fakeApi, HID, json, signedInRoutes, type Call, type Handler } from "./fakeApi";
import { renderApp } from "./render";

type Batch = Schemas["BatchOut"];
type Product = Schemas["ProductOut"];

const PANTRY = { id: "loc-pantry", name: "Pantry", kind: "pantry", archived_at: null };
const FRIDGE = { id: "loc-fridge", name: "Fridge", kind: "fridge", archived_at: null };

const FLOUR: Product = {
  id: "prod-flour",
  name: "Flour",
  brand: null,
  barcode: null,
  category_id: null,
  base_unit: "g",
  default_location_id: PANTRY.id,
  notes: null,
  package_quantity: "1000.000000",
  package_label: "bag",
  kind: "ingredient",
  source: "manual",
  archived_at: null,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

function batch(overrides: Partial<Batch>): Batch {
  return {
    id: "b1",
    product_id: FLOUR.id,
    location_id: PANTRY.id,
    quantity_mode: "measured",
    quantity_remaining: "500.000000",
    unit: "g",
    quantity_estimated: true,
    status: "active",
    purchased_at: null,
    expires_on: "2027-05-01",
    opened_at: "2026-12-20T00:00:00Z",
    origin_batch_id: null,
    remind_on: null,
    version: 1,
    notes: null,
    expiry_bucket: "later",
    days_until_expiry: 126,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
    ...overrides,
  };
}

const MAY = batch({ id: "b-may" });
const DEC = batch({
  id: "b-dec",
  quantity_remaining: "1000.000000",
  expires_on: "2027-12-01",
  opened_at: null,
  days_until_expiry: 340,
});

function routes(extra: Record<string, Handler> = {}): Record<string, Handler> {
  return {
    ...signedInRoutes(),
    "GET /api/v1/households/:hid/locations": () =>
      json(200, { items: [FRIDGE, PANTRY], next_cursor: null }),
    "GET /api/v1/households/:hid/inventory": () =>
      json(200, {
        today: "2026-12-26",
        next_cursor: null,
        items: [
          {
            product: FLOUR,
            measured_total: "1500.000000",
            unit: "g",
            any_estimated: true,
            package_count: 2,
            unknown_package_count: 0,
            approx_packages: "1.5",
            earliest_expiry: "2027-05-01",
            expiry_bucket: "later",
            packages: [MAY, DEC],
          },
        ],
      }),
    "GET /api/v1/households/:hid/products": () => json(200, { items: [FLOUR], next_cursor: null }),
    "GET /api/v1/households/:hid/products/:id": () => json(200, FLOUR),
    "GET /api/v1/households/:hid/batches": () =>
      json(200, { items: [MAY, DEC], next_cursor: null }),
    "GET /api/v1/households/:hid/events": () => json(200, { items: [], next_cursor: null }),
    ...extra,
  };
}

const posts = (calls: Call[], suffix: string): Call[] =>
  calls.filter((c) => c.method === "POST" && c.path.endsWith(suffix));

describe("inventory list", () => {
  it("expands a multi-package row from the card, keeps the name link to the item", async () => {
    fakeApi(routes());
    const user = userEvent.setup();
    const { router } = renderApp("/inventory");
    const list = await screen.findByRole("list", { name: "Products in stock" });
    expect(await within(list).findByRole("link", { name: "Flour" })).toHaveAttribute(
      "href",
      "/inventory/products/prod-flour",
    );
    expect(within(list).getByRole("link", { name: "Open Flour" })).toHaveAttribute(
      "href",
      "/inventory/products/prod-flour",
    );

    // Tapping the card itself (here: its summary line) shows the packages below.
    const toggle = within(list).getByRole("button", { name: "Show packages for Flour" });
    const panel = document.getElementById(toggle.getAttribute("aria-controls") ?? "");
    expect(panel).not.toBeVisible();
    await user.click(within(list).getByText("about 1½ bags · 2 packages"));
    expect(panel).toBeVisible();
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    const items = within(screen.getByRole("list", { name: "Flour packages" })).getAllByRole(
      "listitem",
    );
    expect(items[0]).toHaveTextContent("about 500 g");
    expect(items[0]).toHaveTextContent("Use first");
    expect(items[1]).toHaveTextContent("about 1 kg");

    // The arrow button toggles too (keyboard/screen readers).
    await user.click(within(list).getByRole("button", { name: "Hide packages for Flour" }));
    expect(panel).not.toBeVisible();

    // The name still goes to the item, without toggling.
    await user.click(within(list).getByRole("link", { name: "Flour" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/inventory/products/prod-flour");
    });
  });

  it("shows a single package as a plain quantity line with nothing to expand", async () => {
    fakeApi(
      routes({
        "GET /api/v1/households/:hid/inventory": () =>
          json(200, {
            today: "2026-12-26",
            next_cursor: null,
            items: [
              {
                product: { ...FLOUR, package_quantity: null },
                measured_total: "500.000000",
                unit: "g",
                any_estimated: true,
                package_count: 1,
                unknown_package_count: 0,
                approx_packages: null,
                earliest_expiry: "2027-05-01",
                expiry_bucket: "later",
                packages: [MAY],
              },
            ],
          }),
      }),
    );
    renderApp("/inventory");
    const list = await screen.findByRole("list", { name: "Products in stock" });
    expect(await within(list).findByText("about 500 g")).toBeInTheDocument();
    expect(within(list).getByText("Pantry")).toBeInTheDocument();
    expect(within(list).getByText("May 1")).toBeInTheDocument();
    expect(within(list).queryByRole("button")).not.toBeInTheDocument(); // no expand toggle
    expect(
      screen.queryByRole("list", { name: "Flour packages", hidden: true }),
    ).not.toBeInTheDocument();
    expect(within(list).getByRole("link", { name: "Open Flour" })).toBeInTheDocument();
    expect(within(list).getByRole("link", { name: "Flour" })).toHaveAttribute(
      "href",
      "/inventory/products/prod-flour",
    );
  });

  it("filters with checkbox sections (any of) kept in the URL", async () => {
    fakeApi(routes());
    const user = userEvent.setup();
    const { router } = renderApp("/inventory");
    const panel = await screen.findByRole("region", { name: "Filter results" });
    const location = within(panel).getByRole("button", { name: "Location" });
    expect(location).toHaveAttribute("aria-expanded", "false");
    await user.click(location);
    await user.click(within(panel).getByRole("checkbox", { name: "Fridge" }));
    await user.click(within(panel).getByRole("checkbox", { name: "Pantry" }));
    await user.click(within(panel).getByRole("button", { name: "Use by" }));
    await user.click(within(panel).getByRole("checkbox", { name: "Next 3 days" }));
    const search = new URLSearchParams(router.state.location.search);
    expect(search.getAll("location")).toEqual(["loc-fridge", "loc-pantry"]);
    expect(search.getAll("expiry")).toEqual(["within_3_days"]);
    expect(within(panel).getByRole("button", { name: "Location (2)" })).toBeInTheDocument();
    await waitFor(() => {
      const urls = (globalThis.fetch as unknown as { mock: { calls: [Request][] } }).mock.calls.map(
        ([r]) => r.url,
      );
      expect(
        urls.some(
          (u) =>
            u.includes("location_id=loc-fridge") &&
            u.includes("location_id=loc-pantry") &&
            u.includes("expiry=within_3_days"),
        ),
      ).toBe(true);
    });
    await user.click(within(panel).getByRole("button", { name: "Clear all (3)" }));
    expect(router.state.location.search).toBe("");
  });

  it("opens filter sections that already have choices", async () => {
    fakeApi(routes());
    renderApp("/inventory?location=loc-fridge");
    const panel = await screen.findByRole("region", { name: "Filter results" });
    expect(within(panel).getByRole("button", { name: "Location (1)" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    expect(within(panel).getByRole("checkbox", { name: "Fridge" })).toBeChecked();
    expect(within(panel).getByRole("button", { name: "Category" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
  });

  it("sorts from a Sort by menu with a check on the current choice", async () => {
    const { calls } = fakeApi(routes());
    const user = userEvent.setup();
    const { router } = renderApp("/inventory");
    const sort = await screen.findByRole("button", { name: /Sort: Use soonest/ });
    await user.click(sort);
    const menu = screen.getByRole("menu", { name: "Sort by" });
    expect(within(menu).getByRole("menuitemradio", { name: "Use soonest" })).toHaveAttribute(
      "aria-checked",
      "true",
    );
    expect(within(menu).getByRole("menuitemradio", { name: "Use soonest" })).toHaveFocus();
    await user.keyboard("{ArrowDown}{ArrowDown}{Enter}"); // Name (Z–A)
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(sort).toHaveFocus();
    expect(router.state.location.search).toBe("?sort=name_desc");
    expect(sort).toHaveTextContent("Sort: Name (Z–A)");
    await waitFor(() => {
      expect(calls.some((c) => c.path.endsWith("/inventory"))).toBe(true);
    });
    const urls = (globalThis.fetch as unknown as { mock: { calls: [Request][] } }).mock.calls.map(
      ([r]) => r.url,
    );
    expect(urls.some((u) => u.includes("sort=name_desc"))).toBe(true);

    await user.click(sort);
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(sort).toHaveFocus();
  });

  it("explains an empty inventory", async () => {
    fakeApi(
      routes({
        "GET /api/v1/households/:hid/inventory": () =>
          json(200, { items: [], next_cursor: null, today: "2026-12-26" }),
      }),
    );
    renderApp("/inventory");
    expect(await screen.findByText(/Nothing in stock yet/)).toBeInTheDocument();
  });
});

describe("adding groceries", () => {
  it("prefills from the product and sends one idempotent stock-in", async () => {
    const { calls } = fakeApi(
      routes({
        "POST /api/v1/households/:hid/batches": () =>
          json(201, { batches: [MAY], event_ids: ["e1"] }),
      }),
    );
    const user = userEvent.setup();
    const { router } = renderApp("/inventory/new?product=prod-flour");
    expect(await screen.findByLabelText("Amount per package")).toHaveValue("1000"); // package size
    await user.clear(screen.getByLabelText("Number of packages"));
    await user.type(screen.getByLabelText("Number of packages"), "2");
    await user.type(screen.getByLabelText("Total price (optional)"), "6.50");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/inventory/products/prod-flour");
    });
    const [post] = posts(calls, "/batches");
    expect(post?.headers.get("Idempotency-Key")).toMatch(/^[0-9a-f-]{36}$/);
    expect(post?.body).toEqual({
      product_id: "prod-flour",
      location_id: "loc-pantry", // the product's usual location
      kind: "purchase",
      package_count: 2,
      expires_on: null,
      quantity_mode: "measured",
      quantity: "1000",
      unit: "g",
      quantity_estimated: true,
      purchase_total: "6.50",
    });
  });

  it("retries an uncertain save with the same idempotency key", async () => {
    let attempts = 0;
    const { calls } = fakeApi(
      routes({
        "POST /api/v1/households/:hid/batches": () => {
          attempts += 1;
          if (attempts === 1) throw new TypeError("Failed to fetch");
          return json(201, { batches: [MAY], event_ids: ["e1"] });
        },
      }),
    );
    const user = userEvent.setup();
    renderApp("/inventory/new?product=prod-flour");
    await user.click(await screen.findByRole("button", { name: "Save" }));
    expect(await screen.findByText(/Pressing Save again is safe/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(posts(calls, "/batches")).toHaveLength(2);
    });
    const [first, second] = posts(calls, "/batches");
    expect(second?.headers.get("Idempotency-Key")).toBe(first?.headers.get("Idempotency-Key"));
  });

  it("creates a new product, then stocks it without an amount", async () => {
    const created = {
      ...FLOUR,
      id: "prod-new",
      name: "Mystery spice",
      base_unit: "g" as const,
      package_quantity: null,
    };
    const { calls } = fakeApi(
      routes({
        "GET /api/v1/households/:hid/products": () => json(200, { items: [], next_cursor: null }),
        "POST /api/v1/households/:hid/products": () => json(201, created),
        "POST /api/v1/households/:hid/batches": () => json(201, { batches: [], event_ids: [] }),
        "GET /api/v1/households/:hid/products/:id": () => json(200, created),
      }),
    );
    const user = userEvent.setup();
    const { router } = renderApp("/inventory/new");
    await user.click(await screen.findByRole("button", { name: "New product" }));
    await user.type(screen.getByLabelText("Product name"), "Mystery spice");
    await user.selectOptions(screen.getByLabelText("Track it by"), "g");
    await user.click(screen.getByLabelText(/I don't know how much/));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/inventory/products/prod-new");
    });
    expect(posts(calls, "/products")[0]?.body).toMatchObject({
      name: "Mystery spice",
      base_unit: "g",
    });
    const stock = posts(calls, "/batches")[0]?.body as Record<string, unknown>;
    expect(stock.quantity_mode).toBe("unknown");
    expect(stock).not.toHaveProperty("quantity");
  });

  it("refuses an invalid amount before calling the API", async () => {
    const { calls } = fakeApi(routes());
    const user = userEvent.setup();
    renderApp("/inventory/new?product=prod-flour");
    const amount = await screen.findByLabelText("Amount per package");
    await user.clear(amount);
    await user.type(amount, "1.1234567");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/up to 6 decimals/)).toBeInTheDocument();
    expect(posts(calls, "/batches")).toHaveLength(0);
  });
});

describe("package actions", () => {
  it("uses exactly half of a package", async () => {
    const { calls } = fakeApi(
      routes({
        "POST /api/v1/households/:hid/batches/:id/consume": () =>
          json(200, {
            batch: { ...MAY, quantity_remaining: "250.000000", version: 2 },
            event_id: "e",
          }),
      }),
    );
    const user = userEvent.setup();
    renderApp("/inventory/products/prod-flour");
    const packages = await screen.findByRole("list", { name: "Packages" });
    const first = within(packages).getAllByRole("listitem")[0];
    if (!first) throw new Error("no package");
    expect(first).toHaveTextContent("Use this one first");
    await user.click(within(first).getByRole("button", { name: "Use" }));
    await user.click(within(first).getByRole("button", { name: "Use half" }));
    await waitFor(() => {
      expect(posts(calls, "/consume")).toHaveLength(1);
    });
    const [post] = posts(calls, "/consume");
    expect(post?.path).toBe(`/api/v1/households/${HID}/batches/b-may/consume`);
    expect(post?.body).toEqual({ expected_version: 1, quantity: "250", unit: "g" });
    expect(post?.headers.get("Idempotency-Key")).toBeTruthy();
  });

  it("updates an estimate in two taps", async () => {
    const { calls } = fakeApi(
      routes({
        "POST /api/v1/households/:hid/batches/:id/correct": () =>
          json(200, { batch: { ...MAY, version: 2 }, event_id: "e" }),
      }),
    );
    const user = userEvent.setup();
    renderApp("/inventory/products/prod-flour");
    const packages = await screen.findByRole("list", { name: "Packages" });
    const first = within(packages).getAllByRole("listitem")[0];
    if (!first) throw new Error("no package");
    await user.click(within(first).getByRole("button", { name: "Update amount" }));
    await user.click(within(first).getByRole("button", { name: "About half left" }));
    await waitFor(() => {
      expect(posts(calls, "/correct")).toHaveLength(1);
    });
    expect(posts(calls, "/correct")[0]?.body).toEqual({
      expected_version: 1,
      remaining_fraction: "0.5",
      reason: "estimate_update",
    });
  });

  it("asks the user to review when the package changed elsewhere", async () => {
    let batchFetches = 0;
    fakeApi(
      routes({
        "GET /api/v1/households/:hid/batches": () => {
          batchFetches += 1;
          return json(200, { items: [MAY, DEC], next_cursor: null });
        },
        "POST /api/v1/households/:hid/batches/:id/consume": () =>
          apiError(409, "STALE_BATCH_VERSION", "Inventory changed.", { current_version: 3 }),
      }),
    );
    const user = userEvent.setup();
    renderApp("/inventory/products/prod-flour");
    const packages = await screen.findByRole("list", { name: "Packages" });
    const first = within(packages).getAllByRole("listitem")[0];
    if (!first) throw new Error("no package");
    await user.click(within(first).getByRole("button", { name: "Use" }));
    await user.click(within(first).getByRole("button", { name: "Use all" }));
    const alert = await within(first).findByRole("alert");
    expect(alert).toHaveTextContent("changed since you opened it");
    const before = batchFetches;
    await user.click(within(alert).getByRole("button", { name: "Refresh" }));
    await waitFor(() => {
      expect(batchFetches).toBeGreaterThan(before);
    });
  });

  it("discards with a reason and offers only real alternatives", async () => {
    const { calls } = fakeApi(
      routes({
        "POST /api/v1/households/:hid/batches/:id/discard": () =>
          json(200, { batch: { ...MAY, status: "discarded" }, event_id: "e" }),
      }),
    );
    const user = userEvent.setup();
    renderApp("/inventory/products/prod-flour");
    const packages = await screen.findByRole("list", { name: "Packages" });
    const first = within(packages).getAllByRole("listitem")[0];
    if (!first) throw new Error("no package");
    await user.click(within(first).getByRole("button", { name: "Discard" }));
    await user.selectOptions(within(first).getByLabelText("Why?"), "Spoiled");
    await user.click(within(first).getByRole("button", { name: "Discard all" }));
    await waitFor(() => {
      expect(posts(calls, "/discard")).toHaveLength(1);
    });
    expect(posts(calls, "/discard")[0]?.body).toEqual({
      expected_version: 1,
      all_remaining: true,
      reason: "Spoiled",
    });
  });
});

describe("product dropdown on add groceries", () => {
  it("lists saved products and prefills from the chosen one", async () => {
    const OATS = { ...FLOUR, id: "prod-oats", name: "Oats", brand: "Acme", package_quantity: null };
    fakeApi(
      routes({
        "GET /api/v1/households/:hid/products": () =>
          json(200, { items: [FLOUR, OATS], next_cursor: null }),
      }),
    );
    const user = userEvent.setup();
    renderApp("/inventory/new");
    const dropdown = await screen.findByLabelText("Find a product you've added before");
    await screen.findByRole("option", { name: "Oats · Acme" });
    expect(
      within(dropdown)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["Choose a product…", "Flour", "Oats · Acme"]);
    await user.selectOptions(dropdown, "prod-flour");
    expect(screen.getByRole("button", { name: "Change product" })).toBeInTheDocument();
    expect(screen.getByLabelText("Amount per package")).toHaveValue("1000");
    expect(screen.getByLabelText("Stored in")).toHaveValue("loc-pantry");
  });
});

describe("single-item barcode entry", () => {
  it("picks the saved product for a known barcode", async () => {
    fakeApi(
      routes({
        "GET /api/v1/households/:hid/barcodes/:code": () =>
          json(200, {
            normalized_barcode: "00036000291452",
            status: "local",
            product: FLOUR,
            candidate: null,
          }),
      }),
    );
    const user = userEvent.setup();
    renderApp("/inventory/new");
    await user.type(await screen.findByLabelText("Barcode (optional)"), "036000291452");
    await user.click(screen.getByRole("button", { name: "Look up" }));
    expect(await screen.findByRole("button", { name: "Change product" })).toBeInTheDocument();
    expect(screen.getByText("Flour")).toBeInTheDocument();
    expect(screen.getByLabelText("Amount per package")).toHaveValue("1000");
  });

  it("starts a new product with the barcode for an unknown code", async () => {
    fakeApi(
      routes({
        "GET /api/v1/households/:hid/barcodes/:code": () =>
          json(200, {
            normalized_barcode: "04006381333931",
            status: "disabled",
            product: null,
            candidate: null,
          }),
      }),
    );
    const user = userEvent.setup();
    renderApp("/inventory/new");
    await user.type(await screen.findByLabelText("Barcode (optional)"), "4006381333931");
    await user.click(screen.getByRole("button", { name: "Look up" }));
    expect(await screen.findByLabelText("Product name")).toHaveValue("");
    expect(screen.getByLabelText("Barcode (optional)")).toHaveValue("4006381333931");
  });
});

describe("product barcode", () => {
  it("shows Not set and lets the item page add a barcode", async () => {
    const { calls } = fakeApi(
      routes({
        "PATCH /api/v1/households/:hid/products/:id": ({ body }) =>
          json(200, { ...FLOUR, barcode: "00036000291452", ...(body as object) }),
      }),
    );
    const user = userEvent.setup();
    renderApp("/inventory/products/prod-flour");
    const details = await screen.findByRole("region", { name: "Product details" });
    expect(within(details).getByText("Barcode").nextElementSibling).toHaveTextContent("Not set");
    await user.click(within(details).getByRole("button", { name: "Edit product" }));
    await user.type(within(details).getByLabelText("Barcode (optional)"), "036000291452");
    await user.click(within(details).getByRole("button", { name: "Save product" }));
    await waitFor(() => {
      expect(calls.some((c) => c.method === "PATCH")).toBe(true);
    });
    expect(calls.find((c) => c.method === "PATCH")?.body).toMatchObject({
      barcode: "036000291452",
    });
  });

  it("shows a rejected barcode's reason", async () => {
    fakeApi(
      routes({
        "PATCH /api/v1/households/:hid/products/:id": () =>
          apiError(422, "VALIDATION_ERROR", "barcode check digit is invalid"),
      }),
    );
    const user = userEvent.setup();
    renderApp("/inventory/products/prod-flour");
    const details = await screen.findByRole("region", { name: "Product details" });
    await user.click(within(details).getByRole("button", { name: "Edit product" }));
    await user.type(within(details).getByLabelText("Barcode (optional)"), "036000291453");
    await user.click(within(details).getByRole("button", { name: "Save product" }));
    expect(await within(details).findByRole("alert")).toHaveTextContent(
      "barcode check digit is invalid",
    );
  });
});

describe("inventory selection (Heart-inbox style)", () => {
  it("selects products and packages, then marks the ticked packages used up", async () => {
    const { calls } = fakeApi(
      routes({
        "POST /api/v1/households/:hid/batches/:bid/consume": () =>
          json(200, { batch: MAY, event_id: "e1" }),
      }),
    );
    const user = userEvent.setup();
    renderApp("/inventory");
    await screen.findByRole("link", { name: "Flour" });
    await user.click(screen.getByRole("button", { name: "Select" }));
    const pick = screen.getByRole("checkbox", { name: "Select Flour" });
    await user.click(pick);
    expect(pick).toBeChecked();
    const bar = screen.getByRole("region", { name: "Selection" });
    expect(bar).toHaveTextContent("1 product · 2 packages selected");

    // Untick one package: the product becomes partly selected.
    await user.click(screen.getByRole("button", { name: "Show packages for Flour" }));
    await user.click(screen.getByRole("checkbox", { name: "Select package 2 of Flour" }));
    expect(bar).toHaveTextContent("1 product · 1 package selected");
    expect(pick).not.toBeChecked();
    expect((pick as HTMLInputElement).indeterminate).toBe(true);

    // Confirm inline, then exactly the ticked package is used up.
    await user.click(within(bar).getByRole("button", { name: "Used up" }));
    expect(bar).toHaveTextContent("Mark 1 package used up?");
    expect(posts(calls, "/consume")).toHaveLength(0);
    await user.click(within(bar).getByRole("button", { name: "Mark used up" }));
    await waitFor(() => {
      expect(posts(calls, "/consume")).toHaveLength(1);
    });
    const call = posts(calls, "/consume")[0];
    expect(call?.path).toContain(`/batches/${MAY.id}/consume`);
    expect(call?.body).toEqual({ expected_version: MAY.version, all_remaining: true });
    expect(call?.headers.get("Idempotency-Key")).toBeTruthy();
    expect(await screen.findByRole("status")).toHaveTextContent("1 package used up.");
  });

  it("Ctrl/Cmd-click toggles without select mode, and Escape clears", async () => {
    fakeApi(routes());
    const user = userEvent.setup();
    renderApp("/inventory");
    await screen.findByRole("link", { name: "Flour" });
    await user.keyboard("{Control>}");
    await user.click(screen.getByText("about 1½ bags · 2 packages"));
    await user.keyboard("{/Control}");
    expect(screen.getByRole("checkbox", { name: "Select Flour" })).toBeChecked();
    expect(screen.getByRole("region", { name: "Selection" })).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("region", { name: "Selection" })).not.toBeInTheDocument();
  });

  it("adds the selection to the shopping list and moves packages", async () => {
    const { calls } = fakeApi(
      routes({
        "GET /api/v1/households/:hid/shopping-lists": () =>
          json(200, {
            items: [
              {
                id: "list-1",
                name: "Shopping list",
                status: "active",
                open_count: 0,
                checked_count: 0,
                created_at: "",
                updated_at: "",
              },
            ],
            next_cursor: null,
          }),
        "POST /api/v1/households/:hid/shopping-lists/:lid/items": () =>
          apiError(409, "ALREADY_EXISTS", "Flour is already on this list.", { item_id: "i1" }),
        "POST /api/v1/households/:hid/batches/:bid/move": () =>
          json(200, { source: MAY, destination: MAY, event_ids: [] }),
      }),
    );
    const user = userEvent.setup();
    renderApp("/inventory");
    await screen.findByRole("link", { name: "Flour" });
    await user.click(screen.getByRole("button", { name: "Select" }));
    await user.click(screen.getByRole("button", { name: "Select all" }));
    const bar = screen.getByRole("region", { name: "Selection" });
    await user.click(within(bar).getByRole("button", { name: "Add to list" }));
    expect(await screen.findByRole("status")).toHaveTextContent(
      "0 products added to the shopping list, 1 already on it.",
    );

    await user.click(screen.getByRole("button", { name: "Select" }));
    await user.click(screen.getByRole("checkbox", { name: "Select Flour" }));
    await user.click(
      within(screen.getByRole("region", { name: "Selection" })).getByRole("button", {
        name: "Move to…",
      }),
    );
    await user.selectOptions(screen.getByLabelText("Move to"), FRIDGE.id);
    await user.click(screen.getByRole("button", { name: "Move" }));
    await waitFor(() => {
      expect(posts(calls, "/move")).toHaveLength(2);
    });
    expect(posts(calls, "/move")[0]?.body).toMatchObject({
      destination_location_id: FRIDGE.id,
      all_remaining: true,
    });
  });
});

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
  it("shows one row per product with combined packages, earliest expiry first", async () => {
    fakeApi(routes());
    const user = userEvent.setup();
    renderApp("/inventory");
    const list = await screen.findByRole("list", { name: "Products in stock" });
    expect(await within(list).findByRole("link", { name: "Flour" })).toHaveAttribute(
      "href",
      "/inventory/products/prod-flour",
    );
    expect(within(list).getByText("about 1½ bags · 2 packages")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Show packages for Flour" }));
    const packages = screen.getByRole("list", { name: "Flour packages" });
    const items = within(packages).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("about 500 g");
    expect(items[0]).toHaveTextContent("Use first");
    expect(items[1]).toHaveTextContent("about 1 kg");
  });

  it("keeps filters in the URL and sends them to the API", async () => {
    const { calls } = fakeApi(routes());
    const user = userEvent.setup();
    const { router } = renderApp("/inventory");
    await screen.findByRole("option", { name: "Fridge" }); // locations loaded
    await user.selectOptions(screen.getByLabelText("Location"), "loc-fridge");
    await user.selectOptions(screen.getByLabelText("Expiry"), "within_3_days");
    expect(router.state.location.search).toContain("location=loc-fridge");
    expect(router.state.location.search).toContain("expiry=within_3_days");
    await waitFor(() => {
      const last = calls.filter((c) => c.path.endsWith("/inventory")).at(-1);
      expect(last).toBeDefined();
    });
    const urls = (globalThis.fetch as unknown as { mock: { calls: [Request][] } }).mock.calls.map(
      ([r]) => r.url,
    );
    expect(
      urls.some((u) => u.includes("location_id=loc-fridge") && u.includes("expiry=within_3_days")),
    ).toBe(true);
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

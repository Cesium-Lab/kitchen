import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Schemas } from "../src/api/client";
import { totalText } from "../src/features/trips/format";
import { fakeApi, json, signedInRoutes, type Call, type Handler } from "./fakeApi";
import { renderApp } from "./render";

type Trip = Schemas["ReceiptOut"];

const TRIP: Trip = {
  id: "trip-1",
  merchant: "Corner shop",
  occurred_at: "2026-12-20T12:00:00Z",
  updated_at: "2026-12-20T12:00:00Z",
  actor_display_name: "Test Owner",
  line_count: 2,
  priced_line_count: 1,
  recorded_total: "4.99",
  currency: "USD",
  lines: [
    {
      id: "l1",
      label: "Eggs",
      product_id: "prod-eggs",
      batch_id: "b1",
      shopping_item_id: "i1",
      stocked: true,
      quantity: "12.000000",
      unit: "each",
      recorded_total: "4.99",
      currency: "USD",
    },
    {
      id: "l2",
      label: "Towels",
      product_id: null,
      batch_id: null,
      shopping_item_id: "i2",
      stocked: false,
      quantity: null,
      unit: null,
      recorded_total: null,
      currency: null,
    },
  ],
  images: [
    {
      id: "img-1",
      url: "/api/v1/households/h/purchase-images/img-1",
      width: 600,
      height: 2400,
      created_at: "2026-12-20T12:05:00Z",
    },
  ],
};

function routes(extra: Record<string, Handler> = {}): Record<string, Handler> {
  return {
    ...signedInRoutes(),
    "GET /api/v1/households/:hid/purchases": () => json(200, { items: [TRIP], next_cursor: null }),
    "GET /api/v1/households/:hid/purchases/:tid": () => json(200, TRIP),
    ...extra,
  };
}

const by = (calls: Call[], method: string, suffix: string): Call[] =>
  calls.filter((c) => c.method === method && c.path.endsWith(suffix));

describe("trips", () => {
  it("labels recorded spend and price coverage", () => {
    expect(totalText(TRIP)).toBe("4.99 USD recorded (1 of 2 priced)");
    expect(totalText({ ...TRIP, recorded_total: null })).toBe("No prices recorded");
  });

  it("lists trips with their photo count", async () => {
    fakeApi(routes());
    renderApp("/shopping/trips");
    const list = await screen.findByRole("list", { name: "Shopping trips" });
    const link = await within(list).findByRole("link", { name: /Corner shop/ });
    expect(link).toHaveAttribute("href", "/shopping/trips/trip-1");
    expect(link).toHaveTextContent("2 items · 4.99 USD recorded (1 of 2 priced) · 1 receipt photo");
  });

  it("shows a trip's items and receipt photos, and removes a photo", async () => {
    const { calls } = fakeApi(
      routes({
        "DELETE /api/v1/households/:hid/purchases/:tid/images/:iid": () => json(204, null),
      }),
    );
    renderApp("/shopping/trips/trip-1");
    const items = await screen.findByRole("list", { name: "Items" });
    expect(within(items).getByText(/not tracked in inventory/)).toBeInTheDocument();
    expect(within(items).getByRole("link", { name: "Eggs" })).toHaveAttribute(
      "href",
      "/inventory/products/prod-eggs",
    );
    const photo = screen.getByRole("img", { name: "Receipt photo 1" });
    expect(photo).toHaveAttribute("src", TRIP.images[0]?.url);
    expect(screen.getByText(/Only people in your household can see these/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove receipt photo 1" }));
    await waitFor(() => {
      expect(by(calls, "DELETE", "/images/img-1")).toHaveLength(1);
    });
  });

  it("edits the store and date", async () => {
    const { calls } = fakeApi(
      routes({
        "PATCH /api/v1/households/:hid/purchases/:tid": () =>
          json(200, { ...TRIP, merchant: "Big Market" }),
      }),
    );
    renderApp("/shopping/trips/trip-1");
    await userEvent.click(await screen.findByRole("button", { name: "Edit store or date" }));
    const store = screen.getByLabelText("Store");
    await userEvent.clear(store);
    await userEvent.type(store, "Big Market");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(by(calls, "PATCH", "/purchases/trip-1")[0]?.body).toEqual({ merchant: "Big Market" });
    });
  });

  it("explains a receipt photo that failed during checkout", async () => {
    fakeApi(routes());
    renderApp("/shopping/trips/trip-1?photo=failed");
    expect(await screen.findByRole("alert")).toHaveTextContent(/receipt photo couldn't be saved/);
  });
});

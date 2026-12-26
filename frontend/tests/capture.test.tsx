import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { Schemas } from "../src/api/client";
import { CameraScanner } from "../src/features/scanner/CameraScanner";
import { createCooldown } from "../src/features/scanner/cooldown";
import type { Detection, StartDecoder } from "../src/features/scanner/decoder";
import {
  EMPTY_DASHBOARD,
  fakeApi,
  HID as HID_FOR_TESTS,
  json,
  signedInRoutes,
  TODAY,
  type Call,
  type Handler,
} from "./fakeApi";
import { renderApp } from "./render";

const posts = (calls: Call[], suffix: string): Call[] =>
  calls.filter((c) => c.method === "POST" && c.path.endsWith(suffix));

describe("scan cooldown", () => {
  it("ignores the same code briefly, then counts it again", () => {
    let t = 0;
    const accept = createCooldown(2000, () => t);
    expect(accept("A")).toBe(true);
    t = 500;
    expect(accept("A")).toBe(false);
    expect(accept("B")).toBe(true); // other codes are independent
    t = 2600;
    expect(accept("A")).toBe(true);
  });
});

function fakeDecoder(): {
  decoder: StartDecoder;
  emit: (d: Detection) => void;
  stop: ReturnType<typeof vi.fn>;
} {
  let handler: ((d: Detection) => void) | null = null;
  const stop = vi.fn();
  const decoder: StartDecoder = (_video, onDetect) => {
    handler = onDetect;
    return Promise.resolve(stop);
  };
  return {
    decoder,
    stop,
    emit: (d) => {
      handler?.(d);
    },
  };
}

describe("camera scanner", () => {
  it("starts only on a gesture, dedupes repeats and releases the camera on unmount", async () => {
    const fake = fakeDecoder();
    const seen: string[] = [];
    const { unmount } = render(
      <CameraScanner
        mode="batch"
        decoder={fake.decoder}
        cooldownMs={10_000}
        onDetect={(d) => seen.push(d.code)}
      />,
    );
    expect(fake.stop).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Start camera" }));
    act(() => {
      fake.emit({ code: "036000291452", format: "upc_a" });
      fake.emit({ code: "036000291452", format: "upc_a" }); // same item still in view
      fake.emit({ code: "4006381333931", format: "ean_13" });
    });
    expect(seen).toEqual(["036000291452", "4006381333931"]);
    expect(screen.getByRole("status")).toHaveTextContent("Scanned 4006381333931");
    unmount();
    expect(fake.stop).toHaveBeenCalledTimes(1);
  });

  it("stops after the first code in single mode", async () => {
    const fake = fakeDecoder();
    const seen: string[] = [];
    render(
      <CameraScanner mode="single" decoder={fake.decoder} onDetect={(d) => seen.push(d.code)} />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Scan with camera" }));
    act(() => {
      fake.emit({ code: "96385074", format: "ean_8" });
    });
    expect(seen).toEqual(["96385074"]);
    expect(fake.stop).toHaveBeenCalledTimes(1);
  });

  it("explains a denied camera and leaves manual entry to the page", async () => {
    const decoder: StartDecoder = () =>
      Promise.reject(new DOMException("denied", "NotAllowedError"));
    render(<CameraScanner mode="batch" decoder={decoder} onDetect={() => undefined} />);
    await userEvent.click(screen.getByRole("button", { name: "Start camera" }));
    expect(await screen.findByText(/Camera unavailable or permission denied/)).toBeInTheDocument();
  });
});

type Batch = Schemas["BatchOut"];
const LEFTOVER_BATCH: Batch = {
  id: "b-chili",
  product_id: "p-chili",
  location_id: "loc-fridge",
  quantity_mode: "unknown",
  quantity_remaining: null,
  unit: "each",
  quantity_estimated: false,
  status: "active",
  purchased_at: null,
  expires_on: null,
  opened_at: null,
  origin_batch_id: null,
  remind_on: TODAY,
  version: 3,
  notes: null,
  expiry_bucket: "unknown",
  days_until_expiry: null,
  created_at: "2026-12-25T00:00:00Z",
  updated_at: "2026-12-25T00:00:00Z",
};
const REMINDER = {
  batch: LEFTOVER_BATCH,
  product_id: "p-chili",
  product_name: "Chili",
  location_name: "Fridge",
};

function withReminders(
  count: number,
  extra: Record<string, Handler> = {},
): Record<string, Handler> {
  const due = Array.from({ length: count }, () => REMINDER);
  return {
    ...signedInRoutes(),
    "GET /api/v1/households/:hid/reminders": () =>
      json(200, { today: TODAY, due_count: count, due, upcoming: [] }),
    "GET /api/v1/households/:hid/dashboard": () =>
      json(200, { ...EMPTY_DASHBOARD, reminders_due: due, reminders_due_count: count }),
    "GET /api/v1/households/:hid/locations": () =>
      json(200, {
        items: [{ id: "loc-fridge", name: "Fridge", kind: "fridge", archived_at: null }],
        next_cursor: null,
      }),
    ...extra,
  };
}

describe("leftover reminders", () => {
  it("badges Home with the due count, readable by screen readers", async () => {
    fakeApi(withReminders(2));
    renderApp("/inventory");
    const nav = await screen.findByRole("navigation", { name: "Primary" });
    expect(
      await within(nav).findByRole("link", { name: "Home, 2 reminders due" }),
    ).toBeInTheDocument();
  });

  it("shows no badge when nothing is due", async () => {
    fakeApi(withReminders(0));
    renderApp("/inventory");
    const nav = await screen.findByRole("navigation", { name: "Primary" });
    await waitFor(() => {
      expect(within(nav).getByRole("link", { name: "Home" })).toBeInTheDocument();
    });
  });

  it("snoozes or uses up a reminder from Home", async () => {
    const { calls } = fakeApi(
      withReminders(1, {
        "PATCH /api/v1/households/:hid/batches/:id": () =>
          json(200, { ...LEFTOVER_BATCH, version: 4 }),
        "POST /api/v1/households/:hid/batches/:id/consume": () =>
          json(200, { batch: LEFTOVER_BATCH, event_id: "e" }),
      }),
    );
    const user = userEvent.setup();
    renderApp("/");
    const list = await screen.findByRole("list", { name: "Leftover reminders" });
    await user.click(within(list).getByRole("button", { name: "Snooze a day" }));
    await waitFor(() => {
      expect(calls.some((c) => c.method === "PATCH")).toBe(true);
    });
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({
      expected_version: 3,
      remind_on: "2026-12-27",
    });
    await user.click(within(list).getByRole("button", { name: "Used it" }));
    await waitFor(() => {
      expect(posts(calls, "/consume")).toHaveLength(1);
    });
    expect(posts(calls, "/consume")[0]?.body).toEqual({ expected_version: 3, close_unknown: true });
  });

  it("adds a leftover with a reminder for tomorrow", async () => {
    const { calls } = fakeApi(
      withReminders(0, {
        "POST /api/v1/households/:hid/leftovers": () =>
          json(201, { product: {}, batch: LEFTOVER_BATCH, event_id: "e" }),
      }),
    );
    const user = userEvent.setup();
    const { router } = renderApp("/leftovers/new");
    await screen.findByRole("option", { name: "Fridge" });
    await user.type(screen.getByLabelText("What is it?"), "Chicken tinga");
    await user.click(screen.getByRole("button", { name: "Save leftover" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/");
    });
    const [post] = posts(calls, "/leftovers");
    expect(post?.headers.get("Idempotency-Key")).toBeTruthy();
    expect(post?.body).toEqual({
      name: "Chicken tinga",
      location_id: "loc-fridge",
      expires_on: null,
      remind_on: "2026-12-27",
      quantity_mode: "unknown",
    });
  });
});

describe("batch scanning page", () => {
  it("starts a batch, adds typed codes, names an unknown item and saves the batch", async () => {
    const product = {
      id: "p-new",
      name: "Rye flour",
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
      created_at: "",
      updated_at: "",
    };
    let item: Record<string, unknown> = {
      id: "i1",
      raw_code: "4006381333931",
      normalized_barcode: "04006381333931",
      product: null,
      candidate: null,
      lookup_status: "disabled",
      quantity_mode: "measured",
      quantity: null,
      quantity_estimated: true,
      expires_on: null,
      location_id: null,
      count: 1,
      ready: false,
    };
    let committed = false;
    const session = () =>
      json(200, {
        id: "s1",
        status: committed ? "committed" : "open",
        items: [item],
        created_at: "",
        committed_at: null,
      });
    const { calls } = fakeApi({
      ...withReminders(0),
      "POST /api/v1/households/:hid/scan-sessions": () =>
        json(201, { id: "s1", status: "open", items: [], created_at: "", committed_at: null }),
      "GET /api/v1/households/:hid/scan-sessions/:sid": session,
      "POST /api/v1/households/:hid/scan-sessions/:sid/items": () => json(201, item),
      "GET /api/v1/households/:hid/products": () => json(200, { items: [], next_cursor: null }),
      "POST /api/v1/households/:hid/products": () => json(201, product),
      "PATCH /api/v1/households/:hid/scan-sessions/:sid/items/:iid": ({ body }) => {
        const b = body as Record<string, unknown>;
        item = b.product_id
          ? { ...item, product, quantity: null }
          : { ...item, quantity: "1000.000000", location_id: "loc-fridge", ready: true };
        return json(200, item);
      },
      "POST /api/v1/households/:hid/scan-sessions/:sid/commit": () => {
        committed = true;
        return json(200, { session: {}, batches: [], event_ids: [] });
      },
    });
    const user = userEvent.setup();
    const { router } = renderApp("/inventory/scan");
    await user.click(await screen.findByRole("button", { name: "Start a batch" }));
    await waitFor(() => {
      expect(router.state.location.search).toBe("?session=s1");
    });

    await user.type(await screen.findByLabelText("Or type a barcode"), "4006381333931");
    await user.click(screen.getByRole("button", { name: "Add" }));
    await waitFor(() => {
      expect(posts(calls, "/items")[0]?.body).toEqual({ code: "4006381333931" });
    });
    const tray = await screen.findByRole("list", { name: "Scanned items" });
    expect(await within(tray).findByText("Unknown barcode")).toBeInTheDocument();
    expect(within(tray).getByText("Needs details")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save batch to inventory" })).toBeDisabled();

    // Name it as a new product, then give amount and place.
    await user.click(within(tray).getByRole("button", { name: "New product" }));
    await user.type(within(tray).getByLabelText("Name this product"), "Rye flour");
    await user.selectOptions(within(tray).getByLabelText("Track it by"), "g");
    await user.click(within(tray).getByRole("button", { name: "Create" }));
    expect(await within(tray).findByText("Rye flour")).toBeInTheDocument();
    await user.type(await within(tray).findByLabelText("Amount per package"), "1");
    await user.selectOptions(within(tray).getByLabelText("Unit"), "kg");
    await user.selectOptions(within(tray).getByLabelText("Stored in"), "loc-fridge");
    await user.click(within(tray).getByRole("button", { name: "Save item" }));
    await waitFor(() => {
      expect(calls.filter((c) => c.method === "PATCH")).toHaveLength(2);
    });
    const patches = calls.filter((c) => c.method === "PATCH");
    expect(patches[0]?.body).toEqual({ product_id: "p-new" });
    expect(patches[1]?.body).toMatchObject({
      quantity_mode: "measured",
      quantity: "1",
      unit: "kg",
      location_id: "loc-fridge",
    });

    const save = await screen.findByRole("button", { name: "Save batch to inventory" });
    await waitFor(() => {
      expect(save).toBeEnabled();
    });
    await user.click(save);
    await waitFor(() => {
      expect(posts(calls, "/commit")).toHaveLength(1);
    });
    expect(posts(calls, "/commit")[0]?.headers.get("Idempotency-Key")).toBeTruthy();
    expect(await screen.findByRole("heading", { name: "Batch saved" })).toBeInTheDocument();
  });
});

describe("food finds", () => {
  it("captures what, where and when as an ISO timestamp", async () => {
    const { calls } = fakeApi({
      ...withReminders(0),
      "GET /api/v1/households/:hid/food-finds": () => json(200, { items: [], next_cursor: null }),
      "POST /api/v1/households/:hid/food-finds": ({ body }) =>
        json(201, { id: "f1", ...(body as object) }),
    });
    const user = userEvent.setup();
    renderApp("/food-finds");
    await user.type(await screen.findByLabelText("What"), "Pizza after the talk");
    await user.type(screen.getByLabelText("Where"), "Gates lobby");
    await user.clear(screen.getByLabelText("When"));
    await user.type(screen.getByLabelText("When"), "2026-12-26T18:30");
    await user.click(screen.getByRole("button", { name: "Save find" }));
    await waitFor(() => {
      expect(posts(calls, "/food-finds")).toHaveLength(1);
    });
    const body = posts(calls, "/food-finds")[0]?.body as Record<string, unknown>;
    expect(body.title).toBe("Pizza after the talk");
    expect(body.location_text).toBe("Gates lobby");
    expect(body.starts_at).toBe(new Date("2026-12-26T18:30").toISOString());
    expect(body.ends_at).toBeNull();
  });
});

describe("home use-soon boxes", () => {
  it("shows each use-soon item as its own box linking to the item", async () => {
    const soon = {
      ...LEFTOVER_BATCH,
      id: "b-milk",
      product_id: "p-milk",
      quantity_mode: "measured" as const,
      quantity_remaining: "500.000000",
      unit: "ml" as const,
      quantity_estimated: true,
      remind_on: null,
      expires_on: "2026-12-27",
      expiry_bucket: "within_3_days" as const,
      days_until_expiry: 1,
    };
    fakeApi({
      ...withReminders(0),
      "GET /api/v1/households/:hid/dashboard": () =>
        json(200, {
          ...EMPTY_DASHBOARD,
          expiring_soon: [{ product_id: "p-milk", product_name: "Milk", batch: soon }],
        }),
    });
    renderApp("/");
    const list = await screen.findByRole("list", { name: "Use soon" });
    const box = await within(list).findByRole("link", { name: /Milk/ });
    expect(box).toHaveAttribute("href", "/inventory/products/p-milk");
    expect(box).toHaveTextContent("about 500 ml");
    expect(box).toHaveTextContent("Date is tomorrow");
  });
});

describe("food find details and photos", () => {
  const FIND = {
    id: "f1",
    title: "Pizza",
    location_text: "Gates",
    starts_at: "2026-12-26T18:00:00Z",
    ends_at: null,
    notes: null,
    status: "upcoming",
    happening_now: false,
    created_at: "2026-12-26T17:00:00Z",
    images: [],
  };

  it("shows What, Where, When and Photo up front; Ends and Notes in More details", async () => {
    fakeApi({
      ...withReminders(0),
      "GET /api/v1/households/:hid/food-finds": () => json(200, { items: [] }),
    });
    renderApp("/food-finds");
    const summary = await screen.findByText("More details (optional)");
    const details = summary.closest("details");
    expect(details).not.toHaveAttribute("open");
    for (const label of ["What", "Where", "When", "Photo (optional)"]) {
      expect(details).not.toContainElement(screen.getByLabelText(label));
    }
    expect(screen.getByLabelText("Photo (optional)")).toHaveAttribute("type", "file");
    expect(details).toContainElement(screen.getByLabelText("Ends"));
    expect(details).toContainElement(screen.getByLabelText("Notes"));
    await userEvent.click(summary);
    expect(details).toHaveAttribute("open");
  });

  it("saves notes from More details with the find", async () => {
    // The multipart photo upload itself is covered by E2E in real browsers: jsdom's
    // File/FormData can't be turned into a Node Request.
    const { calls } = fakeApi({
      ...withReminders(0),
      "GET /api/v1/households/:hid/food-finds": () => json(200, { items: [] }),
      "POST /api/v1/households/:hid/food-finds": () => json(201, FIND),
    });
    const user = userEvent.setup();
    renderApp("/food-finds");
    await user.type(await screen.findByLabelText("What"), "Pizza");
    await user.type(screen.getByLabelText("Where"), "Gates");
    await user.click(screen.getByText("More details (optional)"));
    await user.type(screen.getByLabelText("Notes"), "veggie slices");
    await user.click(screen.getByRole("button", { name: "Save find" }));
    await waitFor(() => {
      expect(posts(calls, "/food-finds")).toHaveLength(1);
    });
    expect(posts(calls, "/food-finds")[0]?.body).toMatchObject({
      title: "Pizza",
      notes: "veggie slices",
      ends_at: null,
    });
    expect(posts(calls, "/images")).toHaveLength(0); // no photo chosen, no upload
  });

  it("shows photos with alt text and removes one", async () => {
    const withPhoto = {
      ...FIND,
      images: [{ id: "img1", url: "/api/v1/food-find-images/img1", width: 40, height: 30 }],
    };
    const { calls } = fakeApi({
      ...withReminders(0),
      "GET /api/v1/households/:hid/food-finds": () => json(200, { items: [withPhoto] }),
      "DELETE /api/v1/households/:hid/food-finds/:fid/images/:iid": () =>
        new Response(null, { status: 204 }),
    });
    const user = userEvent.setup();
    renderApp("/food-finds");
    const img = await screen.findAllByRole("img", { name: "Photo 1 of Pizza" });
    expect(img[0]).toHaveAttribute("src", "/api/v1/food-find-images/img1");
    await user.click(
      screen.getAllByRole("button", { name: "Remove photo 1 of Pizza" })[0] as HTMLElement,
    );
    await waitFor(() => {
      expect(calls.some((c) => c.method === "DELETE")).toBe(true);
    });
    expect(calls.find((c) => c.method === "DELETE")?.path).toBe(
      `/api/v1/households/${HID_FOR_TESTS}/food-finds/f1/images/img1`,
    );
  });
});

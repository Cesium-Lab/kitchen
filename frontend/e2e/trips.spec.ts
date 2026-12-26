import { expect, test } from "@playwright/test";

import { expectNoHorizontalOverflow, signIn, uniqueName } from "./fixtures";

// A tiny valid PNG (8×8, light grey): the server re-encodes it as JPEG.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAgAAAAICAIAAABLbSncAAAAFUlEQVR4nGO8c+cOAzbAhFV00EoAAAWeAqRQOUbFAAAAAElFTkSuQmCC",
  "base64",
);

test("check out with a receipt photo, then edit the trip", async ({ page }) => {
  const item = uniqueName("Napkins");
  const store = uniqueName("Market");
  await signIn(page, "/shopping");

  await page.getByLabel("What to buy").fill(item);
  await page.getByRole("button", { name: "Add to list" }).click();
  const toBuy = page.getByRole("list", { name: "To buy" });
  await toBuy.getByRole("checkbox", { name: new RegExp(item) }).click();
  const cart = page.getByRole("list", { name: "In the cart" });
  await expect(cart.getByRole("listitem").filter({ hasText: item })).toBeVisible();
  await page.getByRole("button", { name: /Check out 1 item/ }).click();

  // Not food: bought but not tracked; a receipt photo goes with the trip.
  await expect(page.getByRole("heading", { name: "Check out" })).toBeVisible();
  await page
    .getByRole("region", { name: item })
    .getByLabel("Stock it as")
    .selectOption({ label: "Bought it, but don't track it in inventory" });
  await page.getByLabel("Store (optional)").fill(store);
  await page.getByLabel("Receipt photo (optional)").setInputFiles({
    name: "receipt.png",
    mimeType: "image/png",
    buffer: PNG,
  });
  await page.getByRole("button", { name: "Confirm 1 item" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Checked out 1 item" })).toBeVisible();

  // The trip, with its photo.
  await page.getByRole("link", { name: "All trips and receipt photos" }).click();
  await page.getByRole("link", { name: new RegExp(store) }).click();
  await expect(page.getByRole("heading", { level: 1, name: store })).toBeVisible();
  await expect(page.getByRole("img", { name: "Receipt photo 1" })).toBeVisible();
  await expect(page.getByRole("list", { name: "Items" })).toContainText("not tracked in inventory");
  await expectNoHorizontalOverflow(page);

  // Rename the store; add a second photo, then remove the first.
  await page.getByRole("button", { name: "Edit store or date" }).click();
  await page.getByLabel("Store", { exact: true }).fill(`${store} North`);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("heading", { level: 1, name: `${store} North` })).toBeVisible();
  await page.getByLabel("Add a receipt photo").setInputFiles({
    name: "receipt2.png",
    mimeType: "image/png",
    buffer: PNG,
  });
  await expect(page.getByRole("img", { name: "Receipt photo 2" })).toBeVisible();
  await page.getByRole("button", { name: "Remove receipt photo 1" }).click();
  await expect(page.getByRole("img", { name: "Receipt photo 2" })).toHaveCount(0);
  await expect(page.getByRole("img", { name: "Receipt photo 1" })).toBeVisible();
});

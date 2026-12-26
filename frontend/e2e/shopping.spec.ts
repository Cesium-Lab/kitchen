import { expect, test } from "@playwright/test";

import { expectNoHorizontalOverflow, signIn, uniqueName } from "./fixtures";

test("low-stock alert, suggestion, tick, checkout into inventory", async ({ page }) => {
  const eggs = uniqueName("Eggs");
  const foil = uniqueName("Foil");
  await signIn(page, "/inventory/new");

  // A product sold by the carton, one carton in stock.
  await page.getByRole("button", { name: "New product" }).click();
  await page.getByLabel("Product name").fill(eggs);
  await page.getByLabel("Track it by").selectOption("each");
  await page.getByLabel(/Package size/).fill("12");
  await page.getByLabel("Package name (optional)").fill("carton");
  await page.getByLabel("Amount per package").fill("12");
  await page.getByLabel("Stored in").selectOption({ label: "Fridge" });
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("heading", { level: 1, name: eggs })).toBeVisible();

  // Keep at least 2 cartons: now it's running low.
  await page.getByRole("button", { name: "Set a low-stock alert" }).click();
  await page.getByLabel("Keep at least").fill("2");
  await expect(page.getByLabel("Unit")).toHaveValue("package");
  await page.getByRole("button", { name: "Save alert" }).click();
  await expect(page.getByText("Running low")).toBeVisible();
  await expect(page.getByText(/Keep at least 2 cartons/)).toBeVisible();

  // Home shows it too.
  await page.getByRole("link", { name: "Home", exact: false }).first().click();
  const homeLow = page.getByRole("list", { name: "Running low" });
  await expect(homeLow.getByRole("listitem").filter({ hasText: eggs })).toContainText(
    "Have 1 carton · keep 2 cartons",
  );

  // Shopping suggests one more carton; adding is an explicit tap.
  await page.goto("/shopping");
  const low = page.getByRole("list", { name: "Running low" });
  await low.getByRole("button", { name: `Add 1 carton: ${eggs}` }).click();
  const toBuy = page.getByRole("list", { name: "To buy" });
  await expect(toBuy.getByRole("listitem").filter({ hasText: eggs })).toContainText("1 carton");
  await expect(low.getByRole("listitem").filter({ hasText: eggs })).toHaveCount(0);

  // A non-food item as free text.
  await page.getByLabel("What to buy").fill(foil);
  await page.getByRole("button", { name: "Add to list" }).click();
  await expect(toBuy.getByRole("listitem").filter({ hasText: foil })).toBeVisible();
  await expectNoHorizontalOverflow(page);

  // Tick both into the cart. Ticking alone doesn't add stock. Ticks are sent once the
  // box has stayed unchanged for a second; count the saves before reloading the page.
  let tickSaves = 0;
  page.on("response", (r) => {
    if (r.request().method() === "PATCH" && /\/shopping-lists\/[^/]+\/items\//.test(r.url()))
      tickSaves += 1;
  });
  await toBuy.getByRole("checkbox", { name: new RegExp(eggs) }).click();
  const cart = page.getByRole("list", { name: "In the cart" });
  await expect(cart.getByRole("listitem").filter({ hasText: eggs })).toBeVisible();
  await page
    .getByRole("list", { name: "To buy" })
    .getByRole("checkbox", { name: new RegExp(foil) })
    .click();
  await expect(cart.getByRole("listitem")).toHaveCount(2);
  await expect.poll(() => tickSaves, { timeout: 5000 }).toBe(2);
  await page.goto("/");
  await expect(
    page.getByRole("list", { name: "Running low" }).getByRole("listitem").filter({ hasText: eggs }),
  ).toContainText("On your list");

  // Checkout review: eggs prefilled with one 12-egg carton; foil not tracked.
  await page.goto("/shopping");
  await page.getByRole("button", { name: "Check out 2 items" }).click();
  await expect(page.getByRole("heading", { name: "Check out" })).toBeVisible();
  const eggCard = page.getByRole("region", { name: eggs });
  await expect(eggCard.getByLabel("Amount per package")).toHaveValue("12");
  await expect(eggCard.getByLabel("Packages")).toHaveValue("1");
  await eggCard.getByLabel(/Best-before/).fill("2027-01-20");
  await eggCard.getByLabel("Price paid (optional)").fill("4.99");
  const foilCard = page.getByRole("region", { name: foil });
  await foilCard.getByLabel("Stock it as").selectOption({
    label: "Bought it, but don't track it in inventory",
  });
  await page.getByLabel("Store (optional)").fill("Example grocer");
  await expectNoHorizontalOverflow(page);
  await page.getByRole("button", { name: "Confirm 2 items" }).click();

  await expect(page).toHaveURL(/\/shopping/);
  await expect(page.getByRole("status").filter({ hasText: "Checked out 2 items" })).toContainText(
    "1 package added to inventory",
  );
  await expect(page.getByRole("list", { name: "Recently bought" })).toContainText(eggs);
  const trips = page.getByRole("list", { name: "Shopping trips" });
  await expect(trips.getByRole("listitem").first()).toContainText("Example grocer");
  await expect(trips.getByRole("listitem").first()).toContainText("4.99 USD recorded");

  // The new carton is in inventory, and eggs are no longer low.
  await page.goto("/inventory");
  await page.getByRole("link", { name: eggs, exact: true }).first().click();
  await expect(page.getByText(/2 cartons/).first()).toBeVisible();
  await expect(page.getByRole("list", { name: "Packages" }).getByRole("listitem")).toHaveCount(2);
  await expect(page.getByText(/Keep at least 2 cartons/)).toBeVisible();
  await expect(page.getByText("Running low")).toHaveCount(0);
});

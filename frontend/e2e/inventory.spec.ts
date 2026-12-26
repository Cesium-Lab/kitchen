import { expect, test } from "@playwright/test";

import { expectNoHorizontalOverflow, signIn, uniqueName } from "./fixtures";

test("add groceries as packages, then use, update, move and discard them", async ({ page }) => {
  const name = uniqueName("Oats");
  await signIn(page, "/inventory/new");

  // New product with a package size, two packages bought together.
  await page.getByRole("button", { name: "New product" }).click();
  await page.getByLabel("Product name").fill(name);
  await page.getByLabel("Track it by").selectOption("g");
  await page.getByLabel(/Package size/).fill("500");
  await page.getByLabel("Package name (optional)").fill("bag");
  await page.getByLabel("Amount per package").fill("500");
  await page.getByLabel("Number of packages").fill("2");
  await page.getByLabel("Stored in").selectOption({ label: "Pantry" });
  await page.getByLabel(/Best-before/).fill("2027-05-01");
  await expectNoHorizontalOverflow(page);
  await page.getByRole("button", { name: "Save" }).click();

  await expect(page).toHaveURL(/\/inventory\/products\//);
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  await expect(page.getByText("about 2 bags · about 1 kg · 2 packages")).toBeVisible();
  const packages = page.getByRole("list", { name: "Packages" });
  await expect(packages.getByRole("listitem")).toHaveCount(2);
  await expectNoHorizontalOverflow(page);

  // Use half of the first package.
  const first = packages.getByRole("listitem").first();
  await first.getByRole("button", { name: "Use", exact: true }).click();
  await first.getByRole("button", { name: "Use half" }).click();
  await expect(packages).toContainText("about 250 g");
  await expect(packages).toContainText("about 500 g");

  // Quick estimate update on the other one: "about half left".
  const full = packages.getByRole("listitem").filter({ hasText: "about 500 g" });
  await full.getByRole("button", { name: "Update amount" }).click();
  await full.getByRole("button", { name: "About half left" }).click();
  await expect(packages.getByText("about 250 g")).toHaveCount(2);
  await expect(page.getByText("about 1 bag · about 500 g · 2 packages")).toBeVisible();

  // Move one package to the fridge; total stays the same.
  const toMove = packages.getByRole("listitem").first();
  await toMove.getByRole("button", { name: "Move" }).click();
  await toMove.getByLabel("Move to").selectOption({ label: "Fridge" });
  await toMove.getByRole("button", { name: "Move whole package" }).click();
  // Wait for the move itself (the open panel's own "Fridge" option would match too early).
  await expect(page.getByRole("list", { name: "Activity history" })).toContainText(
    "Moved in 250 g",
  );
  await expect(packages.getByRole("listitem").filter({ hasText: "Fridge" })).toHaveCount(1);
  await expect(page.getByText("about 1 bag · about 500 g · 2 packages")).toBeVisible();

  // Discard the one still in the pantry.
  const inPantry = packages.getByRole("listitem").filter({ hasText: "Pantry" });
  await inPantry.getByRole("button", { name: "Discard" }).click();
  await inPantry.getByLabel("Why?").selectOption("Spoiled");
  await inPantry.getByRole("button", { name: "Discard all" }).click();
  await expect(packages.getByRole("listitem")).toHaveCount(1);

  // History records every step, newest first.
  const history = page.getByRole("list", { name: "Activity history" });
  await expect(history).toContainText("Discarded 250 g (Spoiled)");
  await expect(history).toContainText("Moved in 250 g");
  await expect(history).toContainText("updated estimate");
  await expect(history).toContainText("Used 250 g");
  await expect(history.getByText("Added 500 g")).toHaveCount(2);

  // The inventory list groups it into one row.
  await page.goto("/inventory");
  await page.getByPlaceholder("Search food").fill(name);
  const row = page.getByRole("list", { name: "Products in stock" }).getByRole("listitem").first();
  await expect(row).toContainText(name);
  // One package left: the row shows its own quantity line, with nothing to expand.
  await expect(row).toContainText("about 250 g");
  await expect(row).toContainText("Fridge");
  await expect(row.getByRole("button")).toHaveCount(0);
  await row.getByRole("link", { name: `Open ${name}` }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  await expectNoHorizontalOverflow(page);
});

test("track food without an amount and mark it used up", async ({ page }) => {
  const name = uniqueName("Mystery spice");
  await signIn(page, "/inventory/new");
  await page.getByRole("button", { name: "New product" }).click();
  await page.getByLabel("Product name").fill(name);
  await page.getByLabel("Track it by").selectOption("g");
  await page.getByLabel(/I don't know how much/).check();
  await page.getByRole("button", { name: "Save" }).click();

  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  const packages = page.getByRole("list", { name: "Packages" });
  await expect(packages).toContainText("Amount unknown");
  await expect(packages.getByRole("button", { name: "Update amount" })).toHaveCount(0);
  await packages.getByRole("button", { name: "Use", exact: true }).click();
  await packages.getByRole("button", { name: "Mark used up" }).click();
  await expect(page.getByText("Not in stock")).toBeVisible();
  await expect(page.getByRole("list", { name: "Activity history" })).toContainText(
    "Marked used up",
  );
});

test("inventory filters and sort live in the URL and survive reload", async ({ page }) => {
  await signIn(page, "/inventory");
  const panelToggle = page.getByRole("button", { name: /^Filters/ });
  // Phones show the panel behind a toggle; decide by width, not a racy isVisible().
  const phone = (page.viewportSize()?.width ?? 1280) < 768;
  if (phone) await panelToggle.click();
  const panel = page.getByRole("region", { name: "Filter results" });
  await panel.getByRole("button", { name: "Location" }).click();
  await panel.getByRole("checkbox", { name: "Fridge" }).check();
  await expect(page).toHaveURL(/location=/);
  await page.getByRole("button", { name: /Sort: / }).click();
  await page.getByRole("menuitemradio", { name: "Name (A–Z)" }).click();
  await expect(page).toHaveURL(/sort=name/);
  await page.reload();
  if (phone) await panelToggle.click();
  await expect(panel.getByRole("checkbox", { name: "Fridge" })).toBeChecked();
  await expect(page.getByRole("button", { name: "Sort: Name (A–Z)" })).toBeVisible();
  await expectNoHorizontalOverflow(page);
});

test("keyboard users can reach inventory actions", async ({ page, browserName }) => {
  await signIn(page, "/inventory");
  // Safari/WebKit only tabs to links with Option+Tab unless the user changes a setting.
  await page.keyboard.press(browserName === "webkit" ? "Alt+Tab" : "Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.getByRole("link", { name: "Add groceries" }).focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/inventory\/new/);
});

test("select several products, then mark them used up from the bar", async ({ page }, testInfo) => {
  const a = uniqueName("Rice");
  const b = uniqueName("Beans");
  await signIn(page, "/inventory/new");
  for (const name of [a, b]) {
    await page.goto("/inventory/new");
    await page.getByRole("button", { name: "New product" }).click();
    await page.getByLabel("Product name").fill(name);
    await page.getByLabel("Track it by").selectOption("each");
    await page.getByLabel("Amount per package").fill("2");
    await page.getByLabel("Stored in").selectOption({ label: "Pantry" });
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  }
  await page.goto("/inventory");
  await page.getByRole("button", { name: "Select" }).click();
  await page.getByRole("checkbox", { name: `Select ${a}` }).check();
  await page.getByRole("checkbox", { name: `Select ${b}` }).check();
  const bar = page.getByRole("region", { name: "Selection" });
  await expect(bar).toContainText("2 products · 2 packages selected");
  await expectNoHorizontalOverflow(page);
  if (testInfo.project.name === "chromium-desktop") {
    await page.screenshot({ path: testInfo.outputPath("inventory-select.png") });
  }
  await bar.getByRole("button", { name: "Used up" }).click();
  await bar.getByRole("button", { name: "Mark used up" }).click();
  await expect(page.getByRole("status").filter({ hasText: "2 packages used up." })).toBeVisible();
  const list = page.getByRole("list", { name: "Products in stock" });
  await expect(list.getByRole("link", { name: a, exact: true })).toHaveCount(0);
  await expect(list.getByRole("link", { name: b, exact: true })).toHaveCount(0);
});

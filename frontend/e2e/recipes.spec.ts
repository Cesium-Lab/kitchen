import { expect, test } from "@playwright/test";

import { expectNoHorizontalOverflow, signIn, uniqueName } from "./fixtures";

test("write a recipe, cook it, review packages, save leftovers", async ({ page }) => {
  const oats = uniqueName("Oats");
  const porridge = uniqueName("Porridge");
  await signIn(page, "/inventory/new");

  // 500 g of oats in the pantry, weighed exactly.
  await page.getByRole("button", { name: "New product" }).click();
  await page.getByLabel("Product name").fill(oats);
  await page.getByLabel("Track it by").selectOption("g");
  await page.getByLabel("Amount per package").fill("500");
  await page.getByLabel("Rough estimate").uncheck();
  await page.getByLabel("Stored in").selectOption({ label: "Pantry" });
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("heading", { level: 1, name: oats })).toBeVisible();

  // A recipe with one linked ingredient and one free-text note.
  await page.goto("/recipes/new");
  await page.getByLabel("Title").fill(porridge);
  await page.getByLabel("Servings").fill("2");
  await page.getByLabel("Tags (comma separated)").fill("breakfast, quick");
  await page.getByLabel("Ingredient 1", { exact: true }).fill("oats");
  await page.getByLabel("Amount for ingredient 1").fill("100");
  await page.getByLabel("Unit for ingredient 1").selectOption("g");
  await page.getByLabel("Product for ingredient 1").selectOption({ label: oats });
  await page.getByRole("button", { name: "Add ingredient" }).click();
  await page.getByLabel("Ingredient 2", { exact: true }).fill("salt");
  await page
    .getByRole("textbox", { name: "Instructions" })
    .fill("1. Simmer the oats in water.\n2. Salt to taste.");
  await expectNoHorizontalOverflow(page);
  await page.getByRole("button", { name: "Save recipe" }).click();

  await expect(page.getByRole("heading", { level: 1, name: porridge })).toBeVisible();
  const ingredients = page.getByRole("list", { name: "Ingredients" });
  await expect(ingredients).toContainText("Have enough");
  await expect(ingredients).toContainText("Not linked to stock");

  // Double it: 200 g needed, still covered.
  await page.getByLabel("Servings").fill("4");
  await expect(ingredients).toContainText("200 g");
  await expectNoHorizontalOverflow(page);
  await page.getByRole("button", { name: "Cook it" }).click();

  // Post-cook review: the oats package now shows 300 g left.
  await expect(page.getByText(/Recorded the cook of 4 servings/)).toBeVisible();
  await expect(page.getByText(/Deducted 200 g/)).toBeVisible();
  await expect(page.getByRole("list", { name: "Packages" })).toContainText("300 g");
  await page.getByRole("link", { name: "Save leftovers" }).click();
  await expect(page.getByLabel("What is it?")).toHaveValue(porridge);
  await page.getByRole("button", { name: /Save/ }).click();
  await expect(page).toHaveURL(/\/$/);

  // Home: "Make something now" offers it again (100 g × 2 still fits in 300 g).
  const now = page.getByRole("list", { name: "Can make now" });
  await expect(now.getByRole("link", { name: new RegExp(porridge) })).toBeVisible();
  await expectNoHorizontalOverflow(page);
});

// Each browser project copies a different starter: they share one database.
const STARTERS: Record<string, { search: string; title: string; tags: string }> = {
  "chromium-desktop": {
    search: "cinnamon",
    title: "Peanut butter, banana, and cinnamon toast",
    tags: "Pantry · sweet · pantry · quick · snack",
  },
  "webkit-mobile": {
    search: "white bean",
    title: "White bean and garlic toast",
    tags: "Pantry · savory · pantry · quick · snack",
  },
};

test("copy a starter recipe into my recipes", async ({ page }, testInfo) => {
  const starter = STARTERS[testInfo.project.name] ?? STARTERS["chromium-desktop"];
  await signIn(page, "/recipes?tab=starters");
  await page.getByPlaceholder("Search starters or ingredients").fill(starter.search);
  await page.getByRole("link", { name: new RegExp(starter.title) }).click();
  await expect(page.getByRole("heading", { level: 1, name: starter.title })).toBeVisible();
  await expect(page.getByText(`Starter recipe · ${starter.tags}`, { exact: false })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await page.getByRole("button", { name: "Copy to my recipes" }).click();
  await expect(page).toHaveURL(/\/recipes\/[0-9a-f-]{36}$/);
  await expect(page.getByRole("link", { name: "Edit" })).toBeVisible();
  await page.goto("/recipes");
  await expect(
    page.getByRole("list", { name: "My recipes" }).getByText(starter.title),
  ).toBeVisible();
});

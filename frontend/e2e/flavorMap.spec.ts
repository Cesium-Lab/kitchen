import { expect, test } from "@playwright/test";

import { expectNoHorizontalOverflow, signIn } from "./fixtures";

test("flavor map: pick a cuisine, follow a flavor, open the recipe", async ({ page }) => {
  await signIn(page, "/recipes");
  await page.getByRole("link", { name: "Flavor map" }).click();
  await expect(page).toHaveURL(/\/recipes\/flavor-map$/);
  await expect(page.getByRole("heading", { level: 1, name: "Flavor map" })).toBeVisible();
  await expectNoHorizontalOverflow(page);

  // Choosing a cuisine zooms the map onto its dishes (starters show as "Needs more").
  await page
    .getByRole("group", { name: "Cuisines" })
    .getByRole("button", { name: "Mexican" })
    .click();
  const tacos = page.getByRole("button", {
    name: /^Carne asada tacos with habanero sauce, Mexican:/,
  });
  await expect(tacos).toBeVisible();
  await tacos.click();

  const details = page.getByRole("region", { name: "Selected dish" });
  await expect(
    details.getByRole("heading", { name: "Carne asada tacos with habanero sauce" }),
  ).toBeVisible();
  await expect(details).toContainText("Mexican");

  // Follow the shared "charred" flavor into another cuisine.
  await details.getByRole("button", { name: /^Follow charred → / }).click();
  await expect(
    details.getByRole("heading", { name: "Carne asada tacos with habanero sauce" }),
  ).toHaveCount(0);
  const followed = (await details.getByRole("heading").first().textContent()) ?? "";
  expect(followed).not.toBe("");
  await expect(details).not.toContainText("Mexican ·");

  // Open it: a starter goes to its starter page.
  await details.getByRole("button", { name: "Open recipe" }).click();
  await expect(page).toHaveURL(/\/recipes\/(starters\/[a-z0-9-]+|[0-9a-f-]{36})$/);
  await expect(page.getByRole("heading", { level: 1, name: followed })).toBeVisible();

  // The list view shows the same dishes, filtered by a craving.
  await page.goBack();
  await page.getByRole("group", { name: "View" }).getByRole("button", { name: "List" }).click();
  await page.getByLabel("What sounds good?").fill("charred");
  const mexican = page.getByRole("region", { name: "Mexican" });
  await expect(
    mexican.getByRole("button", { name: /Carne asada tacos with habanero sauce/ }),
  ).toBeVisible();
  await expect(page.getByRole("region", { name: "Pantry" })).toHaveCount(0);
  await expectNoHorizontalOverflow(page);
});

test("flavor map: fills the screen, drags without selecting text, previews on hover", async ({
  page,
}, testInfo) => {
  await signIn(page, "/recipes/flavor-map");
  const map = page.getByRole("group", { name: /^Flavor map\./ });
  await expect(map).toBeVisible();

  // Fills the rest of the window (at least 420 px).
  const box = await map.boundingBox();
  const viewport = page.viewportSize();
  expect(box).not.toBeNull();
  expect(viewport).not.toBeNull();
  if (box && viewport) {
    expect(box.height).toBeGreaterThanOrEqual(420);
    expect(box.y + box.height).toBeGreaterThan(viewport.height * 0.75);
  }

  // Dragging across tiles and captions pans the map but selects no text.
  if (box) {
    await page.mouse.move(box.x + 40, box.y + 40);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width - 40, box.y + box.height - 40, { steps: 8 });
    await page.mouse.up();
  }
  expect(await page.evaluate(() => window.getSelection()?.toString() ?? "")).toBe("");

  // Hover (desktop only): a preview card names the dish and its status.
  if (testInfo.project.name === "chromium-desktop") {
    await page.getByRole("button", { name: "Overview" }).click();
    const dish = page.getByRole("button", { name: /^Carne asada tacos with habanero sauce,/ });
    await dish.hover();
    const tip = page.getByRole("tooltip");
    await expect(tip).toContainText("Carne asada tacos with habanero sauce");
    await expect(tip).toContainText("Needs");
    const tipBox = await tip.boundingBox();
    expect(tipBox?.width ?? 999).toBeLessThanOrEqual(180);
    await page.screenshot({ path: testInfo.outputPath("flavor-map-hover.png") });
    await page.mouse.move(2, 2);
    await expect(page.getByRole("tooltip")).toHaveCount(0);
  }
});

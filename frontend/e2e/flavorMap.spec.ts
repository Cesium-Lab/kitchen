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

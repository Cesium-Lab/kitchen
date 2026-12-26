import { expect, test } from "@playwright/test";

import { expectNoHorizontalOverflow, signIn, uniqueName } from "./fixtures";

/** A valid EAN-13 that is unique per run (synthetic: 200-prefix is "in-store" use). */
function uniqueEan13(): string {
  const body = `200${String(Math.floor(Math.random() * 1e9)).padStart(9, "0")}`;
  const sum = Array.from(body).reduce((acc, d, i) => acc + Number(d) * (i % 2 === 0 ? 1 : 3), 0);
  return body + String((10 - (sum % 10)) % 10);
}

test("batch scan: unknown barcode -> name it -> save -> next scan matches", async ({ page }) => {
  const code = uniqueEan13();
  const name = uniqueName("Scanned rice");
  await signIn(page, "/inventory/scan");
  await page.getByRole("button", { name: "Start a batch" }).click();
  await expect(page).toHaveURL(/session=/);

  await page.getByLabel("Or type a barcode").fill(code);
  await page.getByRole("button", { name: "Add", exact: true }).click();
  const tray = page.getByRole("list", { name: "Scanned items" });
  await expect(tray).toContainText("Unknown barcode");
  // Same code again counts twice instead of adding a second row.
  await page.getByLabel("Or type a barcode").fill(code);
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(tray).toContainText("×2");
  await expect(page.getByRole("button", { name: "Save batch to inventory" })).toBeDisabled();

  // A reload keeps the batch (it lives on the server).
  await page.reload();
  await expect(tray).toContainText("×2");

  await tray.getByRole("button", { name: "New product" }).click();
  await tray.getByLabel("Name this product").fill(name);
  await tray.getByLabel("Track it by").selectOption("g");
  await tray.getByRole("button", { name: "Create" }).click();
  await expect(tray).toContainText(name);
  await tray.getByLabel("Amount per package").fill("2");
  await tray.getByLabel("Unit").selectOption("lb");
  await tray.getByLabel("Stored in").selectOption({ label: "Pantry" });
  await tray.getByRole("button", { name: "Save item" }).click();
  await expect(tray).toContainText("Ready");
  await expectNoHorizontalOverflow(page);

  await page.getByRole("button", { name: "Save batch to inventory" }).click();
  await expect(page.getByRole("heading", { name: "Batch saved" })).toBeVisible();

  // Two packages of ~907 g now in inventory.
  await page.goto("/inventory");
  await page.getByPlaceholder("Search food").fill(name);
  await expect(page.getByRole("list", { name: "Products in stock" })).toContainText("2 packages");

  // The barcode is now remembered.
  await page.goto("/inventory/scan");
  await page.getByRole("button", { name: "Start a batch" }).click();
  await page.getByLabel("Or type a barcode").fill(code);
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByRole("list", { name: "Scanned items" })).toContainText(name);
  await expect(page.getByRole("list", { name: "Scanned items" })).toContainText("Ready");
});

test("leftover with a reminder due today shows on Home and badges the nav", async ({ page }) => {
  const name = uniqueName("Chicken tinga");
  await signIn(page, "/leftovers/new");
  await page.getByLabel("What is it?").fill(name);
  await page.getByLabel("Pick a date").check();
  // "Today" in the household time zone (America/Los_Angeles), as the server computes it.
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Los_Angeles" }).format(
    new Date(),
  );
  await page.getByLabel("Reminder date").fill(today);
  await page.getByRole("button", { name: "Save leftover" }).click();

  await expect(page).toHaveURL(/\/$/);
  const reminders = page.getByRole("list", { name: "Leftover reminders" });
  await expect(reminders).toContainText(name);
  await expect(
    page.getByRole("link", { name: /^Home, \d+ reminders? due$/ }).first(),
  ).toBeVisible();
  await expectNoHorizontalOverflow(page);

  await reminders
    .getByRole("listitem")
    .filter({ hasText: name })
    .getByRole("button", { name: "Used it" })
    .click();
  await expect(reminders.getByText(name)).toHaveCount(0);
});

test("food find captured now appears on Home", async ({ page }) => {
  const title = uniqueName("Free bagels");
  await signIn(page, "/food-finds");
  await page.getByLabel("What").fill(title);
  await page.getByLabel("Where").fill("Engineering quad");
  await page.getByRole("button", { name: "Save find" }).click();
  const upcoming = page.getByRole("list", { name: "Upcoming food finds" });
  await expect(upcoming).toContainText(title);
  await expect(upcoming).toContainText("happening now");
  await page.goto("/");
  await expect(page.getByRole("list", { name: "Food finds today" })).toContainText(title);
  await page.goto("/food-finds");
  await upcoming
    .getByRole("listitem")
    .filter({ hasText: title })
    .getByRole("button", { name: "Went" })
    .click();
  await expect(page.getByRole("list", { name: "Recent food finds" })).toContainText(title);
  await expectNoHorizontalOverflow(page);
});

test("food find with a photo: uploaded, re-encoded, hidden from signed-out visitors", async ({
  page,
  browser,
}) => {
  const title = uniqueName("Sushi platter");
  await signIn(page, "/food-finds");
  await page.getByLabel("What").fill(title);
  await page.getByLabel("Where").fill("Packard atrium");
  await page.getByText("More details (optional)").click();
  await page.getByLabel("Notes").fill("leftover from a lab lunch");
  // A real PNG made in the page (canvas), uploaded through the file input.
  const png = await page.evaluate(async () => {
    const canvas = document.createElement("canvas");
    canvas.width = 300;
    canvas.height = 200;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("no canvas");
    ctx.fillStyle = "#2f6b4f";
    ctx.fillRect(0, 0, 300, 200);
    const blob: Blob = await new Promise((resolve, reject) => {
      canvas.toBlob((b) => {
        if (b) resolve(b);
        else reject(new Error("toBlob"));
      }, "image/png");
    });
    return Array.from(new Uint8Array(await blob.arrayBuffer()));
  });
  await page
    .getByLabel("Photo (optional)", { exact: true })
    .setInputFiles({ name: "sushi.png", mimeType: "image/png", buffer: Buffer.from(png) });
  await expect(page.getByAltText("Selected photo preview")).toBeVisible();
  await page.getByRole("button", { name: "Save find" }).click();

  const photo = page.getByRole("img", { name: `Photo 1 of ${title}` }).first();
  await expect(photo).toBeVisible();
  await expect.poll(() => photo.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(300);
  const src = await photo.getAttribute("src");
  expect(src).toMatch(/^\/api\/v1\/food-find-images\/[0-9a-f-]{36}$/);
  const served = await page.request.get(src ?? "");
  expect(served.status()).toBe(200);
  expect(served.headers()["content-type"]).toBe("image/jpeg"); // re-encoded, not the PNG we sent

  // Signed out (fresh context): the photo is not viewable.
  const anonymous = await browser.newContext();
  const outside = await anonymous.request.get(new URL(src ?? "", page.url()).toString());
  expect(outside.status()).toBe(401);
  await anonymous.close();

  // Remove it again.
  await page
    .getByRole("button", { name: `Remove photo 1 of ${title}` })
    .first()
    .click();
  await expect(page.getByRole("img", { name: `Photo 1 of ${title}` })).toHaveCount(0);
  await expectNoHorizontalOverflow(page);
});

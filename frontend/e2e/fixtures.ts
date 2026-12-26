import { expect, type Page } from "@playwright/test";

// Synthetic credentials created by scripts/e2e-api.sh for a throwaway database.
export const E2E_EMAIL = "e2e-owner@example.test";
export const E2E_PASSWORD = "e2e synthetic password";

export async function signIn(page: Page, path = "/"): Promise<void> {
  await page.goto(path);
  await page.getByLabel("Email").fill(E2E_EMAIL);
  await page.getByLabel("Password").fill(E2E_PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("button", { name: "Cesium apps" })).toBeVisible();
}

/** A unique product name per test run so serial tests never collide. */
export function uniqueName(base: string): string {
  return `${base} ${Math.random().toString(36).slice(2, 7)}`;
}

export async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
}

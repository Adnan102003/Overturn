import { expect, test } from "@playwright/test";

test("register, load synthetic demo, and verify alert inbox", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Create Account" }).click();
  await page.locator("#f-name").fill("E2E Tester");
  await page.locator("#f-email").fill(`e2e_${Date.now()}@example.org`);
  await page.locator("#f-pass").fill("StrongPass123");
  await page.getByRole("button", { name: "Register & Launch Workspace" }).click();

  await expect(page.getByText("Overview Dashboard")).toBeVisible();
  await page.getByRole("button", { name: "Load Synthetic Demo Scenario" }).click();
  await expect(page.getByText("Alert Inbox")).toBeVisible();
  await expect(page.getByText("NARROWS").first()).toBeVisible();
});

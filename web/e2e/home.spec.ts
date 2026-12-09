/** Home page smoke: hero, objectives, animated network graph, ring preview. */
import { expect, test } from "@playwright/test";

test("home page shows the platform story and live stats", async ({ page }) => {
  await page.goto("/");

  await expect(page.getByTestId("home-page")).toBeVisible();
  await expect(page.getByRole("heading", { name: /without sharing customer data/i })).toBeVisible();
  await expect(page.getByTestId("network-hero")).toBeVisible();

  // the seven objectives
  await expect(page.getByText("Privacy-preserving detection")).toBeVisible();
  await expect(page.getByText("Explainable AI")).toBeVisible();

  // live stats from /api/health
  await expect(page.getByText("rings detected")).toBeVisible();

  // top rings preview links into the case workspace
  await expect(page.getByRole("link", { name: "ring_9f2c41a0b7d3" })).toBeVisible();

  // navigation to the workbench
  await page.getByRole("link", { name: "explainability workbench" }).click();
  await expect(page.getByTestId("explain-page")).toBeVisible();
});

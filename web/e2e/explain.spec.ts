/** Explainability workbench smoke: risk decomposition tree, SHAP bars,
 *  reasons tree with cited evidence, grounded narrative. */
import { expect, test } from "@playwright/test";

test("explainability workbench decomposes risk and attributes features", async ({ page }) => {
  await page.goto("/explain");

  await expect(page.getByTestId("explain-page")).toBeVisible();

  // risk decomposition tree — exact contract formula
  await expect(page.getByTestId("risk-tree")).toBeVisible();
  await expect(page.getByText(/= Σ weight × component × 100/i)).toBeVisible();
  await expect(page.getByText(/87\/100/).first()).toBeVisible();

  // SHAP diverging bars for the selected account
  await expect(page.getByTestId("shap-bars")).toBeVisible();
  await expect(page.getByText("flow_through_ratio").first()).toBeVisible();

  // reasons tree with cited evidence
  await expect(page.getByTestId("reasons-tree")).toBeVisible();
  await expect(page.getByTestId("reason-RAPID_PASS_THROUGH")).toBeVisible();
  await expect(page.getByTestId("evidence-value").first()).toBeVisible();

  // grounded narrative with validation badge
  await expect(page.getByText(/grounded narrative/i)).toBeVisible();
});

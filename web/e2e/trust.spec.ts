/** Trust page: the four evaluation charts + per-bank uplift render real numbers. */
import { expect, test } from "@playwright/test";

test("trust page renders all four evaluation charts", async ({ page }) => {
  await page.goto("/trust");
  await expect(page.getByRole("heading", { name: "Trust and evaluation" })).toBeVisible();

  // chart 1 — three-arm grouped bars
  const threeArm = page.getByRole("img", { name: /grouped bar chart of ring recall/i });
  await expect(threeArm).toBeVisible();
  await expect(threeArm.locator("rect")).not.toHaveCount(0);

  // chart 2 — privacy tradeoff lines
  const privacy = page.getByRole("img", { name: /line chart of AUROC and ring recall/i });
  await expect(privacy).toBeVisible();
  await expect(privacy.locator("path")).not.toHaveCount(0);

  // chart 3 — poisoning curves
  const poison = page.getByRole("img", { name: /attack success rate over federated rounds/i });
  await expect(poison).toBeVisible();

  // chart 4 — discovery quality with ablation
  const discovery = page.getByRole("img", { name: /louvain ablation/i });
  await expect(discovery).toBeVisible();

  // per-bank uplift table carries tabular numbers
  await expect(page.getByRole("table")).toContainText("SBI");
  await expect(page.getByRole("table")).toContainText("+8.0 pts");
});

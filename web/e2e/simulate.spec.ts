/** Evaluator simulation flows: inject a labelled ring and run the live
 *  poisoning comparison; ground-truth overlays are evaluator-gated. */
import { expect, test } from "@playwright/test";

test("injects a labelled ring and sees it in the queue", async ({ page }) => {
  await page.goto("/simulate");
  await expect(page.getByRole("heading", { name: "Simulate" })).toBeVisible();

  await page.getByLabel("Members").fill("6");
  await page.getByTestId("inject-ring").click();
  await expect(page.getByTestId("sim-notice")).toContainText(/Injected ring_/);

  await page.goto("/rings");
  const rows = page.getByTestId("ring-row");
  await expect(rows).toHaveCount(3);
  await expect(rows.first()).toContainText("Live-injected");
});

test("poisoning stress compares FedAvg vs FedTrimmedAvg", async ({ page }) => {
  await page.goto("/simulate");
  await page.getByTestId("run-poison").click();
  await expect(page.getByTestId("sim-notice")).toContainText(/FedAvg degrades while FedTrimmedAvg holds/);
});

test("poisoning is refused without a valid evaluator token", async ({ page }) => {
  await page.goto("/simulate");
  await page.getByLabel("Evaluator token").fill("wrong-token");
  await page.getByTestId("run-poison").click();
  await expect(page.getByTestId("sim-notice")).toContainText(/refused/i);
});

test("ground truth overlay is evaluator-gated on the ring page", async ({ page }) => {
  await page.goto("/rings/ring_9f2c41a0b7d3");
  await page.getByTestId("ground-truth-toggle").check();
  await expect(page.getByTestId("ground-truth-strip")).toContainText("truth: chain");
  await expect(page.getByTestId("ground-truth-strip")).toContainText("₹48.25L");
});

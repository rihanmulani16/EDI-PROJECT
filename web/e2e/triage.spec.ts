/** Core triage flow: Queue → Ring → Why → "Show on graph" → Money Trail →
 *  Account Drawer → Decision (blocked until reason ≥ 10 chars). */
import { expect, test } from "@playwright/test";

test("triage flow: queue to decision", async ({ page }) => {
  await page.goto("/rings");

  // 1 — the queue lists ranked rings with exact scores and the privacy note
  await expect(page.getByRole("heading", { name: "Ring queue" })).toBeVisible();
  await expect(page.getByText(/no raw PII crosses a bank boundary/i)).toBeVisible();
  const row = page.getByTestId("ring-row").first();
  await expect(row).toContainText("87/100");
  await expect(row).toContainText("₹48.25L");

  // 2 — open the top ring
  await page.getByRole("link", { name: /three-bank chain moved/i }).click();
  await expect(page.getByText("Ring risk 87/100 · critical · 3 banks")).toBeVisible();
  await expect(page.getByTestId("transaction-graph")).toBeVisible();

  // 3 — the Why panel: cited evidence, then "Show on graph"
  const reason = page.getByTestId("reason-RAPID_PASS_THROUGH");
  await expect(reason).toContainText("Funds forwarded nearly intact");
  await expect(reason.getByTestId("evidence-value").first()).toHaveText("11 min");
  await reason.getByRole("button", { name: /show median_dwell_sec on graph/i }).click();

  // 4 — Money trail shows arcs with amounts
  await expect(page.getByRole("img", { name: /money trail/i })).toBeVisible();
  await expect(page.getByRole("img", { name: /money trail/i })).toContainText("₹48.25L");

  // 5 — account drawer opens from the member table
  await page.getByRole("button", { name: "Open account" }).first().click();
  await expect(page.getByTestId("account-drawer")).toBeVisible();

  // 6 — decision is blocked until a sufficient reason exists
  const record = page.getByTestId("record-decision");
  await expect(record).toBeDisabled();
  await page.getByLabel(/reason/i).fill("short");
  await expect(record).toBeDisabled();
  await page.getByLabel(/reason/i).fill("Entry forwarded 99.8% within 11 minutes across three banks.");
  await expect(record).toBeEnabled();
  await record.click();
  await expect(page.getByTestId("decision-recorded")).toContainText("recorded immutably");
});

test("keyboard-only triage", async ({ page }) => {
  await page.goto("/rings/ring_9f2c41a0b7d3");
  await expect(page.getByTestId("member-table")).toBeVisible();

  // tab into the member table and select a row with the keyboard only
  const firstRow = page.getByTestId("member-table").locator("tbody tr").first();
  await firstRow.focus();
  await page.keyboard.press("Enter");
  await expect(firstRow).toHaveAttribute("data-selected", "true");

  // escape closes the account drawer when open
  await page.getByRole("button", { name: "Open account" }).first().click();
  await expect(page.getByTestId("account-drawer")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("account-drawer")).toBeHidden();
});

test("bank lens privacy fragmentation counterfactual", async ({ page }) => {
  await page.goto("/rings/ring_9f2c41a0b7d3");
  await page.getByTestId("lens-bank-B").click();
  const lens = page.getByTestId("lens-panel");
  await expect(lens).toBeVisible();
  await expect(page.getByTestId("lens-banner")).toContainText(/redacted stubs/i);
  await expect(lens).toContainText("Hidden edges");
  // external account tokens never appear in the bank lens
  await expect(page.getByTestId("lens-panel")).not.toContainText("acc_8f2c9b41");
});

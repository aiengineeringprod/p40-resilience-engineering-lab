import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import path from "node:path";

// Captures the documented screens into docs/screenshots. Run with P40_API_KEY and P40_SCREENSHOTS=1.
const apiKey = process.env.P40_API_KEY || "";
const outDir = path.resolve(process.cwd(), "../docs/screenshots");
test.skip(!apiKey || process.env.P40_SCREENSHOTS !== "1", "screenshot capture is opt-in");

async function connect(page: import("@playwright/test").Page) {
  await page.goto("/");
  await page.getByLabel("API key").fill(apiKey);
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByText("Connected workspace")).toBeVisible();
}

test("capture screenshots", async ({ page }) => {
  test.setTimeout(240000);
  mkdirSync(outDir, { recursive: true });
  await page.setViewportSize({ width: 1440, height: 1100 });
  await connect(page);

  await page.getByRole("button", { name: "Run fault injection" }).click();
  await expect(page.getByRole("list", { name: "Request outcomes" })).toBeVisible({ timeout: 15000 });
  const skip = page.getByRole("button", { name: "Skip to end" });
  if (await skip.isEnabled()) await skip.click(); // reduced motion reveals the whole run at once
  await expect(page.getByRole("list", { name: "Request outcomes" }).getByRole("listitem")).toHaveCount(40);
  await page.screenshot({ path: path.join(outDir, "fault-lab-outage-run.png"), fullPage: true });

  await page.getByRole("checkbox", { name: "Pattern retry" }).uncheck();
  await page.getByRole("checkbox", { name: "Pattern breaker" }).uncheck();
  await page.getByRole("button", { name: "Run fault injection" }).click();
  await expect(page.getByRole("list", { name: "Request outcomes" })).toBeVisible({ timeout: 15000 });
  const skipAgain = page.getByRole("button", { name: "Skip to end" });
  if (await skipAgain.isEnabled()) await skipAgain.click(); // reduced motion reveals the whole run at once
  await page.screenshot({ path: path.join(outDir, "fault-lab-without-retry-and-breaker.png"), fullPage: true });

  await page.getByRole("button", { name: "Run History" }).click();
  await expect(page.getByRole("table")).toBeVisible();
  await page.screenshot({ path: path.join(outDir, "run-history.png"), fullPage: true });

  await page.getByRole("button", { name: "About this Project" }).click();
  await expect(page.getByLabel("Breaker state machine")).toBeVisible();
  await page.screenshot({ path: path.join(outDir, "knowledge-base-about.png"), fullPage: true });

  await page.getByRole("button", { name: "Code Explained" }).click();
  await expect(page.locator(".source-code")).toContainText("def run_lab", { timeout: 10000 });
  await page.screenshot({ path: path.join(outDir, "code-explained.png"), fullPage: true });

  await page.getByRole("button", { name: "Check My Understanding" }).click();
  await page.screenshot({ path: path.join(outDir, "check-my-understanding.png"), fullPage: true });

  await page.getByRole("button", { name: "API Explorer" }).click();
  await expect(page.getByText("/api/v1/fault-runs").first()).toBeVisible();
  await page.screenshot({ path: path.join(outDir, "api-explorer.png"), fullPage: true });
});

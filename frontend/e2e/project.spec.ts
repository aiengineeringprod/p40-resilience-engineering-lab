import { expect, test } from "@playwright/test";

// End-to-end smoke test against the running stack. Needs P40_API_KEY (an engineer or operator key).
const apiKey = process.env.P40_API_KEY || "";
test.beforeAll(() => {
  if (!apiKey) throw new Error("P40_API_KEY is required for engineer browser scenarios");
});

test("connect, run an animated fault injection, and read the knowledge base", async ({ page }) => {
  test.setTimeout(120000);
  await page.goto("/");
  await page.getByLabel("API key").fill(apiKey);
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByText("Connected workspace")).toBeVisible();

  for (const label of ["Fault Lab", "Run History", "About this Project", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer", "Check My Understanding"]) {
    await expect(page.getByRole("button", { name: label }).first()).toBeVisible();
  }

  await page.getByRole("button", { name: "Run fault injection" }).click();
  await expect(page.getByRole("list", { name: "Request outcomes" })).toBeVisible({ timeout: 15000 });
  const skip = page.getByRole("button", { name: "Skip to end" });
  if (await skip.isEnabled()) await skip.click(); // reduced motion reveals the whole run at once
  await expect(page.getByRole("list", { name: "Request outcomes" }).getByRole("listitem")).toHaveCount(40);
  await expect(page.getByLabel("Circuit breaker state")).toBeVisible();

  await page.getByRole("button", { name: "Code Explained" }).click();
  await expect(page.locator(".source-code")).toContainText("def run_lab", { timeout: 10000 });

  await page.getByRole("button", { name: "Check My Understanding" }).click();
  await expect(page.getByRole("button", { name: "Check all 7 answers" })).toBeVisible();
});

test.describe("animation when motion is allowed", () => {
  test.use({ reducedMotion: "no-preference" });

  test("the run steps through attempts one at a time", async ({ page }) => {
    test.setTimeout(120000);
    await page.goto("/");
    await page.getByLabel("API key").fill(apiKey);
    await page.getByRole("button", { name: "Connect" }).click();
    await expect(page.getByText("Connected workspace")).toBeVisible();
    await page.getByRole("button", { name: "Run fault injection" }).click();
    const progress = page.getByText(/Attempt \d+ of \d+/);
    await expect(progress).toBeVisible({ timeout: 15000 });
    const first = Number((await progress.innerText()).match(/Attempt (\d+)/)?.[1]);
    await expect(async () => {
      const later = Number((await progress.innerText()).match(/Attempt (\d+)/)?.[1]);
      expect(later).toBeGreaterThan(first);
    }).toPass({ timeout: 10000 });
    await expect(page.getByText("Run complete")).toBeVisible({ timeout: 60000 });
  });
});

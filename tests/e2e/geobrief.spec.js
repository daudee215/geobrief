const { test, expect } = require("@playwright/test");

test("GeoBrief web page analyzes and assesses a GIS question", async ({ page }) => {
  const consoleErrors = [];
  page.on("console", (message) => {
    if (message.type() === "error") {
      consoleErrors.push(message.text());
    }
  });

  await page.goto("http://127.0.0.1:8765/geobrief", { waitUntil: "networkidle" });

  await expect(page.getByRole("heading", { name: "GeoBrief" })).toBeVisible();
  await expect(page.locator("#themeValue")).toContainText("public services");
  await expect(page.locator("#entityValue")).toContainText("point locations");
  await expect(page.locator(".question-card")).toHaveCount(8);

  await page.getByRole("button", { name: "Assess question" }).click();
  await expect(page.locator("#askResult")).toContainText("partially answerable");
  await expect(page.locator("#askResult")).toContainText("population");

  await page.screenshot({ path: "reports/geobrief-ui.png", fullPage: true });
  expect(consoleErrors).toEqual([]);
});


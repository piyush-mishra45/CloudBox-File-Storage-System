import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";
test("portfolio, pinned download, revoke, trash and restore", async ({
  page,
  browser,
}) => {
  page.on("pageerror", (e) => console.error(e.message));
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Sample Student");
  await page.getByLabel("Email address").fill(randomUUID() + "@example.org");
  await page.getByLabel("Password", { exact: true }).fill(randomUUID());
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  await click("Create account");
  await click("New folder");
  await page.getByLabel("Name", { exact: true }).fill("Portfolio");
  await click("Create folder");
  await click("Portfolio");
  const file = {
    name: "project.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("first"),
  };
  await page.getByLabel("Upload files").setInputFiles(file);
  await expect(
    page.getByRole("button", { name: "project.txt", exact: true }),
  ).toBeVisible();
  await page.reload();
  const download = page.waitForEvent("download");
  await page.getByLabel("Download project.txt").click();
  expect((await download).suggestedFilename()).toBe("project.txt");
  await click("project.txt");
  await click("Share");
  await click("Create share");
  const url = await page.getByLabel("Share link").inputValue();
  await page
    .getByRole("dialog", { name: "Share version 1" })
    .getByLabel("Close", { exact: true })
    .click();
  await page
    .getByLabel("Upload new version")
    .setInputFiles({ ...file, buffer: Buffer.from("second") });
  await expect(page.getByLabel("Dismiss")).toHaveCount(1);
  await click("project.txt");
  await expect(page.getByText("Version 2 · Current")).toBeVisible();
  await page.getByLabel("Close details").click();
  const visitor = await browser.newPage();
  await visitor.goto(url);
  const publicDownload = visitor.waitForEvent("download");
  await visitor.getByText("Download file").click();
  const stream = await (await publicDownload).createReadStream();
  let content = "";
  for await (const chunk of stream) content += chunk;
  expect(content).toBe("first");
  await page.getByText("Shared by me").click();
  await click("Revoke");
  await expect(page.getByText("No shares yet.")).toBeVisible();
  await visitor.reload();
  await visitor.getByText("Download file").click();
  await expect(visitor.getByRole("alert")).toContainText("revoked");
  await visitor.close();
  await page.getByRole("link", { name: "My Drive" }).click();
  await page.getByLabel("Select Portfolio").check();
  await click("Trash");
  await page.getByRole("link", { name: "Trash" }).click();
  await page.getByLabel("Select Portfolio").check();
  await click("Restore");
  await page
    .getByRole("dialog")
    .getByText("Restore", { exact: true })
    .last()
    .click();
  await page.getByRole("link", { name: "My Drive" }).click();
  await click("Portfolio");
  await expect(
    page.getByText("project.txt", { exact: true }).first(),
  ).toBeVisible();
});

test("resume on mobile after a failed part and refresh", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Taylor");
  await page.getByLabel("Email address").fill(randomUUID() + "@example.org");
  await page.getByLabel("Password", { exact: true }).fill(randomUUID());
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("button", { name: "Navigation" })).toBeVisible();
  const file = {
    name: "large.bin",
    mimeType: "application/octet-stream",
    buffer: Buffer.alloc(6291457, 49),
  };
  await page.route("**/parts/2", (route) => route.abort(), { times: 1 });
  await page.getByLabel("Upload files").setInputFiles(file);
  await expect(page.getByLabel("Retry")).toBeVisible({ timeout: 15000 });
  await page.reload();
  let repeated = false;
  page.on("request", (req) => {
    if (req.url().endsWith("/parts/1")) repeated = true;
  });
  await page.getByLabel("Resume").setInputFiles(file);
  await expect(
    page.getByRole("button", { name: "large.bin", exact: true }),
  ).toBeVisible({ timeout: 15000 });
  expect(repeated).toBe(false);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
});

// Run against a local preview and the synthetic fixture described in docs/enterprise-improvements-2026-10-19.md.
import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
const { chromium } = await import(process.env.LEARNMATE_PLAYWRIGHT_MODULE || "playwright");
const base = process.env.LEARNMATE_WEB_URL || "http://127.0.0.1:15179";
const api = process.env.LEARNMATE_API_URL || "http://127.0.0.1:18020";
const output = process.env.LEARNMATE_SCREENSHOT_DIR || "/tmp/learnmate-browser-results-20261019";
await mkdir(output, { recursive: true });
const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, reducedMotion: "reduce" });
const errors = [];
page.on("pageerror", error => errors.push(error.message));
let forceFailure = false;
await page.route("**/api/**", async route => {
  if (forceFailure && route.request().url().includes("/courses/page")) {
    await route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: "模拟临时故障" }) });
    return;
  }
  const url = new URL(route.request().url());
  const response = await route.fetch({ url: api + url.pathname + url.search });
  await route.fulfill({ response });
});
async function waitCards(count) {
  await page.waitForFunction(n => document.querySelectorAll(".course-card").length === n, count);
}
try {
  await page.goto(base + "/courses");
  await waitCards(12);
  assert.match(await page.locator("body").innerText(), /共 26 门课程/);
  assert.doesNotMatch(await page.locator("body").innerText(), /不可见的测试草稿/);
  await page.screenshot({ path: output + "/courses-desktop.png", fullPage: true });
  const pageTwoResponse = page.waitForResponse(response => response.url().includes("/courses/page?page=2"));
  await page.locator(".ant-pagination-item-2").click();
  await pageTwoResponse;
  await page.getByRole("heading", { name: "课程 14 · 数据结构与实践", exact: true }).waitFor();
  await page.waitForURL("**/courses?page=2");
  await waitCards(12);
  const secondPage = await page.locator(".course-card").first().innerText();
  await page.reload();
  await waitCards(12);
  assert.equal(await page.locator(".course-card").first().innerText(), secondPage);
  await page.getByPlaceholder("搜索课程、教师或关键词").fill("100%");
  await page.getByRole("button", { name: /搜\s*索/ }).click();
  await waitCards(1);
  assert.match(await page.locator(".course-card").innerText(), /100% SQL/);
  await page.getByPlaceholder("搜索课程、教师或关键词").fill("完全不存在的课程");
  await page.getByRole("button", { name: /搜\s*索/ }).click();
  await page.getByText("没有找到匹配的课程，试试其他关键词").waitFor();
  forceFailure = true;
  await page.goto(base + "/courses");
  await page.getByText("模拟临时故障").waitFor();
  forceFailure = false;
  await page.getByRole("button", { name: /重\s*试/ }).click();
  await waitCards(12);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: output + "/courses-mobile.png", fullPage: true });
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), "mobile viewport must not overflow horizontally");
  await page.goto(base + "/missing-page");
  await page.getByText("页面不存在", { exact: true }).waitFor();
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ passed: ["12-item pagination", "URL refresh", "literal wildcard search", "draft privacy", "empty state", "failure and retry", "390px viewport", "404 route", "no browser runtime errors"], screenshots: output }, null, 2));
} catch (error) {
  // Diagnostic collection must never hide the original browser failure.
  const pageText = await page.locator("body").innerText({ timeout: 1500 }).catch(() => "[page unavailable]");
  console.error(JSON.stringify({ runtimeErrors: errors, pageText: pageText.slice(0, 1000) }));
  await page.screenshot({ path: output + "/failure.png", fullPage: true, timeout: 3000 }).catch(() => {});
  throw error;
} finally {
  await browser.close();
}

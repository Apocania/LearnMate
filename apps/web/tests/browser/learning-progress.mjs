// Real backend + synthetic SQLite fixture. The first nonzero time update commits, but its response is intentionally lost.
import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
const { chromium } = await import(process.env.LEARNMATE_PLAYWRIGHT_MODULE || "playwright");
const base = process.env.LEARNMATE_WEB_URL || "http://127.0.0.1:15179";
const api = process.env.LEARNMATE_API_URL || "http://127.0.0.1:18020";
const output = process.env.LEARNMATE_SCREENSHOT_DIR || "/tmp/learnmate-browser-results-20261020";
await mkdir(output, { recursive: true });
const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, reducedMotion: "reduce" });
const errors = [], attempts = [];
page.on("pageerror", error => errors.push(error.message));
let dropped = false;
let progressStarted = false;
async function waitUntil(predicate) {
  const deadline = Date.now() + 10000;
  while (!predicate()) {
    assert.ok(Date.now() < deadline, "timed out waiting for progress submission");
    await new Promise(resolve => setTimeout(resolve, 50));
  }
}
try {
  const signup = await page.request.post(api + "/api/auth/register", { data: {
    username: "browser_progress_student", password: "browser-fixture-password", role: "student"
  } });
  assert.equal(signup.status(), 200);
  const account = await signup.json();
  const headers = { Authorization: `Bearer ${account.access_token}` };
  assert.equal((await page.request.post(api + "/api/courses/26/enroll", { headers })).status(), 200);
  await page.addInitScript(({ access_token, user }) => {
    localStorage.setItem("learnmate_access_token", access_token);
    localStorage.setItem("learnmate_current_user", JSON.stringify(user));
  }, account);
  await page.route("**/api/**", async route => {
    const url = new URL(route.request().url());
    if (url.pathname === "/api/learning-records/course-progress") progressStarted = true;
    const response = await route.fetch({ url: api + url.pathname + url.search });
    if (url.pathname === "/api/learning-records/course-progress") {
      assert.equal(response.status(), 200);
      attempts.push({ payload: route.request().postDataJSON(), result: await response.json() });
      if (!dropped && attempts.at(-1).payload.study_seconds_delta > 0) {
        dropped = true;
        await route.abort("failed"); // Backend committed successfully; the client never receives the acknowledgement.
        return;
      }
    }
    await route.fulfill({ response });
  });
  const frozenTime = new Date("2026-10-20T08:00:00Z");
  await page.clock.install({ time: frozenTime });
  await page.clock.pauseAt(frozenTime); // Only runFor advances the study timer; network latency must not affect it.
  await page.goto(base + "/courses/26");
  // Let lazy-route Suspense and initial API loading settle with controlled time.
  for (let step = 0; step < 100 && !progressStarted; step++) {
    await page.clock.runFor(100);
    await new Promise(resolve => setTimeout(resolve, 50));
  }
  await page.getByText("学习进度已同步", { exact: true }).waitFor();
  await page.clock.runFor(30000);
  await page.getByText("进度暂未同步，将自动重试", { exact: true }).waitFor();
  assert.equal(attempts[1].result.study_seconds, 30);
  await page.clock.runFor(30000);
  await waitUntil(() => attempts.length >= 3);
  assert.deepEqual(attempts[1].payload, attempts[2].payload);
  assert.equal(attempts[2].result.study_seconds, 30); // Lost acknowledgement must not double the first 30 seconds.
  await page.getByText("正在记录学习进度", { exact: true }).waitFor();
  await page.clock.runFor(30000);
  await waitUntil(() => attempts.length >= 4);
  await page.getByText("学习进度已同步", { exact: true }).waitFor();
  assert.equal(attempts[3].result.study_seconds, 90);
  assert.notEqual(attempts[3].payload.request_id, attempts[1].payload.request_id);
  await page.evaluate(() => {
    Object.defineProperty(document, "hidden", { configurable: true, get: () => true });
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await page.clock.runFor(60000);
  assert.equal(attempts.at(-1).result.study_seconds, 90);
  await page.evaluate(() => {
    Object.defineProperty(document, "hidden", { configurable: true, get: () => false });
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await page.clock.runFor(30000);
  await waitUntil(() => attempts.at(-1).result.study_seconds === 120);
  await page.getByText("学习进度已同步", { exact: true }).waitFor();
  await page.screenshot({ path: output + "/learning-progress.png", fullPage: true });
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ progressChecks: ["lost acknowledgement retries same payload", "new time uses new request id", "background time not accumulated", "successful sync visible"], studySeconds: attempts.at(-1).result.study_seconds }));
} catch (error) {
  console.error(JSON.stringify({ attempts, errors }));
  throw error;
} finally {
  await page.unrouteAll({ behavior: "wait" });
  await browser.close();
}

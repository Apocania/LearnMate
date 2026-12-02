import test from "node:test";
import assert from "node:assert/strict";
import { ProgressSync } from "../src/shared/utils/progressSync.ts";

test("an ambiguous failure retries the original id and payload before sending new time", async () => {
  const sent = [], states = [];
  let fail = true;
  const sync = new ProgressSync(12, async payload => {
    sent.push(payload);
    if (fail) { fail = false; throw new Error("response was lost after server commit"); }
  }, state => states.push(state));
  sync.add(30, 40);
  await sync.flush();
  sync.add(20, 70);
  await sync.flush();
  assert.deepEqual(sent[1], sent[0]);
  await sync.flush();
  assert.notEqual(sent[2].request_id, sent[0].request_id);
  assert.equal(sent[2].study_seconds_delta, 20);
  assert.equal(sent[2].progress_percent, 70);
  assert.match(sent[0].request_id, /^[0-9a-f-]{36}$/);
  assert.ok(states.includes("retrying"));
  assert.equal(states.at(-1), "saved");
});

test("overlapping flushes send only one request", async () => {
  let release;
  const sent = [];
  const sync = new ProgressSync(1, payload => {
    sent.push(payload);
    return new Promise(resolve => { release = resolve; });
  });
  sync.add(30, 10);
  const first = sync.flush();
  const second = sync.flush();
  await Promise.resolve();
  assert.equal(sent.length, 1);
  release();
  await Promise.all([first, second]);
  await sync.flush();
  assert.equal(sent.length, 1);
});

test("long backlogs are split into API-sized batches and progress never regresses", async () => {
  const sent = [];
  const sync = new ProgressSync(1, async payload => { sent.push(payload); });
  sync.add(1300, 80);
  sync.add(0, 20);
  for (let i = 0; i < 4; i++) await sync.flush();
  assert.deepEqual(sent.map(p => p.study_seconds_delta), [600, 600, 100]);
  assert.ok(sent.every(p => p.progress_percent === 80));
  assert.equal(new Set(sent.map(p => p.request_id)).size, 3);
});

test("closing a page drains its tail without sending it under another course", async () => {
  const sent = [];
  let release;
  const oldCourse = new ProgressSync(1, payload => {
    sent.push(payload);
    if (sent.length === 1) return new Promise(resolve => { release = resolve; });
    return Promise.resolve();
  });
  oldCourse.add(30, 40);
  const first = oldCourse.flush();
  await Promise.resolve();
  oldCourse.add(10, 50);
  void oldCourse.close();
  oldCourse.add(999, 90); // Closed queue ignores subsequent events.
  const next = new ProgressSync(2, async payload => { sent.push(payload); });
  next.add(5, 10);
  await next.flush();
  release();
  await first;
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(sent.filter(p => p.course_id === 1).map(p => p.study_seconds_delta), [30, 10]);
  assert.deepEqual(sent.filter(p => p.course_id === 2).map(p => p.study_seconds_delta), [5]);
});

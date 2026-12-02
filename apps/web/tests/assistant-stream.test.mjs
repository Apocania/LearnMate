import assert from "node:assert/strict";
import test from "node:test";
import { consumeAssistantStream } from "../src/api/assistantStream.ts";

function streamOf(text, chunkSize = 5) {
  const bytes = new TextEncoder().encode(text);
  return new ReadableStream({
    start(controller) {
      for (let i = 0; i < bytes.length; i += chunkSize) controller.enqueue(bytes.slice(i, i + chunkSize));
      controller.close();
    }
  });
}

test("decodes split UTF-8 and NDJSON frames, completes exactly once", async () => {
  const events = [
    { type: "meta", session_id: 7, citations: [] },
    { type: "delta", content: "你好，课程！" },
    { type: "done" }
  ];
  const output = [];
  const body = streamOf(events.map(JSON.stringify).join("\n") + "\n", 2);
  await consumeAssistantStream(body, {
    onMeta: event => output.push(event.session_id),
    onDelta: value => output.push(value),
    onDone: () => output.push("done")
  });
  assert.deepEqual(output, [7, "你好，课程！", "done"]);
  assert.equal(body.locked, false);
});

test("accepts final done frame without trailing newline", async () => {
  let done = false;
  await consumeAssistantStream(streamOf('{"type":"done"}'), { onDone: () => { done = true; } });
  assert.equal(done, true);
});

test("EOF without done is an interrupted answer", async () => {
  let done = false;
  await assert.rejects(
    consumeAssistantStream(streamOf('{"type":"delta","content":"partial"}\n'), {
      onDone: () => { done = true; }
    }), /连接提前结束/
  );
  assert.equal(done, false);
});

test("error frame cancels reader and releases lock", async () => {
  let cancelled = false;
  const body = new ReadableStream({
    start(controller) {
      controller.enqueue(new TextEncoder().encode('{"type":"error","message":"回答中断"}\n'));
    },
    cancel() { cancelled = true; }
  });
  await assert.rejects(consumeAssistantStream(body), /回答中断/);
  assert.equal(cancelled, true);
  assert.equal(body.locked, false);
});

test("malformed JSON fails without reporting success", async () => {
  const body = streamOf('not-json\n');
  await assert.rejects(consumeAssistantStream(body), SyntaxError);
  assert.equal(body.locked, false);
});

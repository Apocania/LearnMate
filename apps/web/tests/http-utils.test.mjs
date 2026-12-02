import test from "node:test";
import assert from "node:assert/strict";
import { buildRequestHeaders, apiErrorMessage } from "../src/api/httpUtils.ts";

test("custom Headers and tuple headers preserve authorization and content type", () => {
  for (const input of [new Headers({ "X-Request-Mode": "test" }), [["X-Request-Mode", "test"]]]) {
    const headers = buildRequestHeaders("example-token", input);
    assert.equal(headers.get("Authorization"), "Bearer example-token");
    assert.equal(headers.get("Content-Type"), "application/json");
    assert.equal(headers.get("X-Request-Mode"), "test");
  }
});
test("multipart does not get a JSON content type", () => {
  assert.equal(buildRequestHeaders(null, undefined, true).get("Content-Type"), null);
});
test("FastAPI validation arrays render as text rather than object Object", () => {
  const message = apiErrorMessage([{ loc: ["body", "title"], msg: "Field required", input: "never-display-input" }], 422);
  assert.match(message, /标题/);
  assert.match(message, /Field required/);
  assert.doesNotMatch(message, /object Object|never-display-input/);
  assert.match(apiErrorMessage({}, 503), /服务暂时不可用/);
});

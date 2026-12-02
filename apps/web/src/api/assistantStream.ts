import type { AssistantMessageResponse } from "./assistant";

type AssistantStreamEvent =
  | { type: "meta"; session_id?: number | null; citations: AssistantMessageResponse["citations"] }
  | { type: "delta"; content: string }
  | { type: "done" }
  | { type: "error"; message: string };

export type AssistantStreamHandlers = {
  onMeta?: (event: Extract<AssistantStreamEvent, { type: "meta" }>) => void;
  onDelta?: (content: string) => void;
  onDone?: () => void;
};

export async function consumeAssistantStream(
  body: ReadableStream<Uint8Array>,
  handlers: AssistantStreamHandlers = {}
) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let completed = false;

  function handleLine(line: string) {
    if (!line.trim()) return;
    const event = JSON.parse(line) as AssistantStreamEvent;
    if (event.type === "meta") {
      handlers.onMeta?.(event);
    } else if (event.type === "delta") {
      handlers.onDelta?.(event.content);
    } else if (event.type === "done") {
      completed = true;
      handlers.onDone?.();
    } else if (event.type === "error") {
      throw new Error(event.message);
    }
  }

  try {
    while (!completed) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const line of lines) {
        handleLine(line);
        if (completed) break;
      }
    }
    if (!completed) handleLine(buffer + decoder.decode());
    if (!completed) throw new Error("回答连接提前结束，请重试。");
  } finally {
    try {
      await reader.cancel();
    } catch {
      // A disconnected stream may already be closed or errored.
    }
    reader.releaseLock();
  }
}

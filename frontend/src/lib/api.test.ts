import { describe, expect, it, vi } from "vitest";

import { streamChat } from "./api";

function streamFromText(text: string): ReadableStream<Uint8Array> {
  return new ReadableStream({
    start(controller) {
      controller.enqueue(new TextEncoder().encode(text));
      controller.close();
    },
  });
}

describe("streamChat", () => {
  it("dispatches SSE error events to the error handler", async () => {
    const onError = vi.fn();
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        body: streamFromText(
          'event: error\ndata: {"message":"回答生成失败","assistant_message_id":"assistant-1","error_type":"RuntimeError"}\n\n',
        ),
      }),
    );

    await streamChat(
      { session_id: "session-1", question: "hello" },
      {
        onError,
      },
    );

    expect(onError).toHaveBeenCalledWith({
      message: "回答生成失败",
      assistant_message_id: "assistant-1",
      error_type: "RuntimeError",
    });
  });
});

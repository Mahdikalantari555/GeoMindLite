import { describe, expect, it, vi } from "vitest";
import { readSseStream } from "./api";

function streamOf(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
      }
      controller.close();
    },
  });
}

describe("readSseStream", () => {
  it("parses data frames across chunk boundaries", async () => {
    const frames: string[] = [];
    let conversationId: string | null = null;
    conversationId = await readSseStream(
      streamOf([
        'data: {"type":"status","stage":"thin',
        'king"}\n\ndata: {"type":"message","text":"hi"}\n\ndata: {"type":"done","conversation_id":"c1"}\n\n',
      ]),
      (payload) => frames.push(payload),
    );
    expect(frames).toHaveLength(3);
    expect(JSON.parse(frames[0])).toEqual({ type: "status", stage: "thinking" });
    expect(conversationId).toBe("c1");
  });

  it("ignores heartbeats and malformed lines", async () => {
    const frames: string[] = [];
    const last = await readSseStream(
      streamOf([": heartbeat\n\ndata: not-json\n\ndata: {\"type\":\"done\"}\n\n"]),
      (payload) => frames.push(payload),
    );
    expect(frames).toEqual(["not-json", '{"type":"done"}']);
    expect(last).toBeNull();
  });

  it("returns null when no conversation id appears", async () => {
    const last = await readSseStream(streamOf(["data: {\"ok\":1}\n\n"]), () => undefined);
    expect(last).toBeNull();
  });

  it("resolves with null on empty stream", async () => {
    const frames = vi.fn();
    const last = await readSseStream(streamOf([]), frames);
    expect(last).toBeNull();
    expect(frames).not.toHaveBeenCalled();
  });
});

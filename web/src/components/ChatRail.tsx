import { useEffect, useRef, useState } from "react";
import { api, streamChat } from "../lib/api";
import { useStore } from "../lib/store";
import { Badge, Button, Spinner } from "./ui";
import type { MapHandle } from "./MapCanvas";

interface ChatMessage {
  role: "user" | "assistant" | "tool" | "error";
  text: string;
  toolName?: string;
}

export function ChatRail(props: { map: MapHandle | null }) {
  const { state, dispatch, refresh } = useStore();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const inputRef = useRef(input);
  inputRef.current = input;
  const busy = state.chatBusy;

  useEffect(() => {
    void api.conversations().then((convs) => {
      dispatch({ type: "conversations", conversations: convs });
    }).catch(() => undefined);
  }, [dispatch]);

  async function send() {
    const message = inputRef.current.trim();
    if (!message || busy) return;
    setInput("");
    dispatch({ type: "chat-busy", busy: true });
    setMessages((prev) => [...prev, { role: "user", text: message }]);

    const handleEvent = (raw: unknown) => {
      const event = raw as import("../lib/types").AgentEvent;
      switch (event.type) {
        case "tool_call":
          setMessages((prev) => [
            ...prev,
            { role: "tool", text: `→ ${event.name}`, toolName: event.name },
          ]);
          break;
        case "tool_result":
          setMessages((prev) => [
            ...prev,
            { role: "tool", text: `← ${event.name}: ${event.result.slice(0, 300)}`, toolName: event.name },
          ]);
          break;
        case "map_action": {
          if (event.action === "focus" && event.bounds && props.map) {
            props.map.fitBounds(event.bounds as [number, number, number, number]);
          }
          if (event.action === "add_roi") {
            void refresh();
          }
          if (event.action === "job_started") {
            void refresh();
          }
          break;
        }
        case "message":
          setMessages((prev) => [...prev, { role: "assistant", text: event.text }]);
          break;
        case "error":
          setMessages((prev) => [...prev, { role: "error", text: event.code }]);
          break;
        case "done":
          dispatch({ type: "active-conversation", id: event.conversation_id });
          break;
      }
    };

    try {
      const conversationId = await streamChat(
        message,
        state.activeConversationId,
        handleEvent,
      );
      if (conversationId) {
        dispatch({ type: "active-conversation", id: conversationId });
        void api.conversations().then((convs) => {
          dispatch({ type: "conversations", conversations: convs });
        }).catch(() => undefined);
      }
    } catch (error) {
      const code = (error as { code?: string }).code ?? "network_error";
      setMessages((prev) => [...prev, { role: "error", text: code }]);
    } finally {
      dispatch({ type: "chat-busy", busy: false });
    }
  }

  async function openConversation(id: string) {
    dispatch({ type: "active-conversation", id });
    try {
      const detail = await api.conversation(id);
      setMessages(
        detail.turns
          .filter((t) => t.role !== "tool")
          .map((t) => ({
            role: t.role === "user" ? ("user" as const) : ("assistant" as const),
            text: t.content,
          })),
      );
    } catch {
      /* stale conversation */
    }
  }

  return (
    <aside className="flex h-full w-full flex-col border-s border-neutral-800 bg-neutral-900/40">
      <div className="flex items-center gap-2 border-b border-neutral-800 px-3 py-2">
        <span className="text-sm font-medium">Agent</span>
        {busy && <Spinner />}
        <div className="ms-auto flex gap-1 overflow-x-auto">
          {state.conversations.slice(0, 5).map((conv) => (
            <button
              key={conv.id}
              title={conv.title ?? conv.id}
              onClick={() => void openConversation(conv.id)}
              className={`rounded px-1.5 py-0.5 text-[10px] ${
                state.activeConversationId === conv.id
                  ? "bg-emerald-800 text-emerald-200"
                  : "bg-neutral-800 text-neutral-400 hover:bg-neutral-700"
              }`}
            >
              {conv.id.slice(0, 6)}
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 space-y-2 overflow-y-auto p-3">
        {messages.length === 0 && (
          <p className="text-xs text-neutral-500">
            Ask anything. The agent can draw ROIs, search and download
            scenes, ingest documents, and answer with citations — watch the
            map move.
          </p>
        )}
        {messages.map((message, index) => (
          <div key={index} className="text-sm">
            {message.role === "user" && (
              <div className="ms-auto w-fit max-w-[90%] rounded-lg bg-emerald-900/50 px-3 py-1.5">
                {message.text}
              </div>
            )}
            {message.role === "assistant" && (
              <div className="w-fit max-w-[95%] rounded-lg bg-neutral-800 px-3 py-1.5 whitespace-pre-wrap">
                {message.text}
              </div>
            )}
            {message.role === "tool" && (
              <div className="rounded border border-neutral-800 bg-neutral-900 px-2 py-1 font-mono text-[11px] text-neutral-400">
                {message.text}
              </div>
            )}
            {message.role === "error" && (
              <div className="w-fit rounded-lg bg-red-900/50 px-3 py-1.5 text-xs text-red-300">
                error: {message.text}
              </div>
            )}
          </div>
        ))}
      </div>

      <div className="flex gap-2 border-t border-neutral-800 p-3">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void send();
            }
          }}
          placeholder={busy ? "agent working…" : "Ask the agent…"}
          disabled={busy}
          className="flex-1 rounded-md border border-neutral-700 bg-neutral-900 px-2.5 py-1.5 text-sm focus:border-emerald-600 focus:outline-none disabled:opacity-40"
        />
        <Button onClick={() => void send()} disabled={busy}>
          Send
        </Button>
      </div>
    </aside>
  );
}

export function AbstentionBadge({ reason }: { reason: string }) {
  const tone = reason === "llm_unconfigured" ? "info" : "warn";
  return <Badge tone={tone}>abstained: {reason}</Badge>;
}

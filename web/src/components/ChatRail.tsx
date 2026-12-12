import { useChat } from "@ai-sdk/react";
import { DefaultChatTransport, type UIMessage } from "ai";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, streamAgentRunEvents } from "../lib/api";
import { useStore } from "../lib/store";
import { Badge, Button, Spinner } from "./ui";
import type { MapHandle } from "./MapCanvas";
import type { AgentEvent } from "../lib/types";

interface ActivityItem {
  id: string;
  label: string;
  status: "running" | "completed";
  startedAt: number;
  finishedAt?: number;
  detail?: string;
}

interface ChatMessage {
  role: "user" | "assistant";
  text: string;
  stage?: string;
  activity: ActivityItem[];
  runId?: string;
}

interface DataPart {
  type: string;
  data?: Record<string, unknown>;
}

function toDisplayMessages(messages: UIMessage[]): ChatMessage[] {
  return messages
    .filter((message) => message.role === "user" || message.role === "assistant")
    .map((message) => {
      const parts = message.parts as unknown as Array<{
        type: string;
        text?: string;
        data?: Record<string, unknown>;
      }>;
      const text = parts.filter((part) => part.type === "text")
        .map((part) => part.text ?? "").join("");
      const activity: ActivityItem[] = [];
      let stage: string | undefined;
      let runId: string | undefined;

      for (const [index, part] of parts.entries()) {
        const data = part.data ?? {};
        const at = typeof data.timestamp === "number" ? data.timestamp * 1000 : Date.now();
        if (part.type === "data-run" && typeof data.run_id === "string") {
          runId = data.run_id;
        } else if (part.type === "data-agent-status") {
          stage = String(data.stage ?? "Working");
          activity.push({
            id: `status-${String(data.sequence ?? index)}`,
            label: stage.replaceAll("_", " "),
            status: "completed",
            startedAt: at,
            finishedAt: at,
          });
        } else if (part.type === "data-tool-call") {
          const name = String(data.name ?? "Tool");
          stage = `Running ${name}`;
          activity.push({
            id: String(data.sequence ?? `tool-${index}`),
            label: name,
            status: "running",
            startedAt: at,
            detail: Array.isArray((data.arguments as {parameter_names?: unknown[]})?.parameter_names)
              ? `Parameters: ${((data.arguments as {parameter_names: string[]}).parameter_names).join(", ")}`
              : undefined,
          });
        } else if (part.type === "data-tool-result") {
          const name = String(data.name ?? "Tool");
          let target = -1;
          for (let cursor = activity.length - 1; cursor >= 0; cursor -= 1) {
            if (activity[cursor].label === name && activity[cursor].status === "running") {
              target = cursor;
              break;
            }
          }
          const detail = typeof data.result === "string" ? data.result.slice(0, 240) : undefined;
          if (target >= 0) {
            activity[target] = { ...activity[target], status: "completed", finishedAt: at, detail };
          } else {
            activity.push({
              id: String(data.sequence ?? `result-${index}`),
              label: name,
              status: "completed",
              startedAt: at,
              finishedAt: at,
              detail,
            });
          }
        } else if (part.type === "data-memory-proposal") {
          stage = "Awaiting your approval";
          activity.push({
            id: String(data.sequence ?? `memory-${index}`),
            label: "Memory proposal created",
            status: "completed",
            startedAt: at,
            finishedAt: at,
            detail: `Category: ${String(data.category ?? "general")} · Proposal: ${String(data.proposal_id ?? "")}`,
          });
        } else if (part.type === "data-agent-error") {
          stage = `Failed: ${String(data.code ?? "agent_failed")}`;
          activity.push({
            id: String(data.sequence ?? `error-${index}`),
            label: stage,
            status: "completed",
            startedAt: at,
            finishedAt: at,
          });
        }
      }
      return { role: message.role as "user" | "assistant", text, stage, activity, runId };
    });
}

function toUiMessages(
  turns: Array<{role: string; content: string}>,
  prefix: string,
): UIMessage[] {
  return turns
    .filter((turn) => turn.role === "user" || turn.role === "assistant")
    .map((turn, index) => ({
      id: `${prefix}-${index}`,
      role: turn.role as "user" | "assistant",
      parts: [{ type: "text" as const, text: turn.content }],
    }));
}

export function ChatRail(props: { map: MapHandle | null }) {
  const { state, dispatch, refresh } = useStore();
  const [input, setInput] = useState("");
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [stopError, setStopError] = useState<string | null>(null);
  const [restoring, setRestoring] = useState(false);
  const conversationIdRef = useRef(state.activeConversationId);
  conversationIdRef.current = state.activeConversationId;

  const transport = useMemo(() => new DefaultChatTransport({
    api: api.agentUiChatUrl(),
    headers: () => api.authHeaders(),
    body: () => ({ conversation_id: conversationIdRef.current }),
  }), []);

  const {
    messages: sdkMessages,
    sendMessage,
    setMessages,
    status,
    stop,
  } = useChat({
    transport,
    onData: (part) => {
      const item = part as unknown as DataPart;
      const data = item.data ?? {};
      if (item.type === "data-run" && typeof data.run_id === "string") {
        setActiveRunId(data.run_id);
      }
      if (item.type === "data-conversation" && typeof data.conversation_id === "string") {
        dispatch({ type: "active-conversation", id: data.conversation_id });
      }
      if (item.type === "data-map-action") {
        if (data.action === "focus" && Array.isArray(data.bounds) && data.bounds.length === 4) {
          props.map?.fitBounds(data.bounds as [number, number, number, number]);
        }
        if (data.action === "add_roi" || data.action === "job_started") void refresh();
      }
    },
    onFinish: () => {
      setActiveRunId(null);
      dispatch({ type: "chat-busy", busy: false });
      void api.conversations().then((conversations) => {
        dispatch({ type: "conversations", conversations });
      }).catch(() => undefined);
    },
    onError: (error) => setStopError(error.message),
  });

  const busy = status === "submitted" || status === "streaming" || restoring;
  const messages = useMemo(() => toDisplayMessages(sdkMessages), [sdkMessages]);

  useEffect(() => {
    dispatch({ type: "chat-busy", busy });
  }, [busy, dispatch]);

  useEffect(() => {
    void api.conversations().then((conversations) => {
      dispatch({ type: "conversations", conversations });
    }).catch(() => undefined);
  }, [dispatch]);

  useEffect(() => {
    let disposed = false;
    async function restoreActiveRun() {
      try {
        const { runs } = await api.listAgentRuns();
        const run = runs.find((item) => item.status === "pending" || item.status === "running");
        if (!run || disposed) return;
        const detail = await api.conversation(run.conversation_id);
        if (disposed) return;
        dispatch({ type: "active-conversation", id: run.conversation_id });
        const restored = toUiMessages(detail.turns, run.conversation_id);
        restored.push({
          id: run.run_id,
          role: "assistant",
          parts: [],
        });
        setMessages(restored);
        setActiveRunId(run.run_id);
        setRestoring(true);

        const appendPart = (part: Record<string, unknown>) => {
          if (disposed) return;
          setMessages((previous) => {
            const next = [...previous];
            let index = next.length - 1;
            while (index >= 0 && next[index].role !== "assistant") index -= 1;
            if (index < 0) {
              next.push({ id: run.run_id, role: "assistant", parts: [part] } as UIMessage);
            } else {
              const message = next[index] as UIMessage & {parts: Array<Record<string, unknown>>};
              next[index] = { ...message, parts: [...message.parts, part] } as UIMessage;
            }
            return next;
          });
        };

        await streamAgentRunEvents(run.run_id, 0, (raw: unknown) => {
          if (disposed) return;
          const event = raw as AgentEvent & {run_id?:string;sequence?:number;timestamp?:number};
          const data = { ...event, timestamp: event.timestamp ?? Date.now() / 1000 };
          if (event.type === "message") {
            setMessages((previous) => {
              const next = [...previous];
              let index = next.length - 1;
              while (index >= 0 && next[index].role !== "assistant") index -= 1;
              if (index >= 0) {
                const message = next[index];
                const parts = [...message.parts];
                const textIndex = parts.findIndex((part) => part.type === "text");
                if (textIndex >= 0) parts[textIndex] = { type: "text", text: event.text };
                else parts.push({ type: "text", text: event.text });
                next[index] = { ...message, parts };
              }
              return next;
            });
          } else if (event.type === "done") {
            appendPart({ type: "data-conversation", data: { conversation_id: event.conversation_id, ...data } });
          } else {
            const type = event.type === "status" ? "agent-status"
              : event.type === "tool_call" ? "tool-call"
              : event.type === "tool_result" ? "tool-result"
              : event.type === "memory_proposal" ? "memory-proposal"
              : event.type === "map_action" ? "map-action"
              : event.type === "error" ? "agent-error" : "agent-event";
            appendPart({ type: `data-${type}`, data });
          }
        });
      } catch {
        if (!disposed) setStopError("Could not restore the active Agent run. Open Jobs to inspect its status.");
      } finally {
        if (!disposed) {
          setRestoring(false);
          setActiveRunId(null);
        }
      }
    }
    void restoreActiveRun();
    return () => { disposed = true; };
  }, [dispatch, setMessages]);

  function send() {
    const message = input.trim();
    if (!message || busy) return;
    setInput("");
    setStopError(null);
    sendMessage({ text: message });
  }

  async function stopRun() {
    if (!activeRunId) return;
    setStopError(null);
    try {
      await api.cancelAgentRun(activeRunId);
      stop();
    } catch (error) {
      setStopError((error as { message?: string }).message ?? "Unable to stop this run.");
    }
  }

  async function openConversation(id: string) {
    dispatch({ type: "active-conversation", id });
    setActiveRunId(null);
    try {
      const detail = await api.conversation(id);
      setMessages(toUiMessages(detail.turns, id));
    } catch {
      /* stale conversation */
    }
  }

  return (
    <aside className="flex h-full w-full flex-col border-s border-neutral-800 bg-neutral-900/40">
      <div className="flex items-center gap-2 border-b border-neutral-800 px-3 py-2">
        <span className="text-sm font-medium">Agent</span>
        {busy && <Spinner />}
        {busy && <Button variant="danger" className="ms-auto px-2 py-1 text-xs" disabled={!activeRunId} onClick={() => void stopRun()}>Stop</Button>}
        <div className="ms-auto flex gap-1 overflow-x-auto">
          {state.conversations.slice(0, 5).map((conversation) => (
            <button
              key={conversation.id}
              title={conversation.title ?? conversation.id}
              onClick={() => void openConversation(conversation.id)}
              className={`rounded px-1.5 py-0.5 text-[10px] ${
                state.activeConversationId === conversation.id
                  ? "bg-emerald-800 text-emerald-200"
                  : "bg-neutral-800 text-neutral-400 hover:bg-neutral-700"
              }`}
            >
              {conversation.id.slice(0, 6)}
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 space-y-2 overflow-y-auto p-3">
        {messages.length === 0 && (
          <p className="text-xs text-neutral-500">
            Ask anything. The agent can draw ROIs, search and download scenes,
            ingest documents, and answer with citations — watch the map move.
          </p>
        )}
        {messages.map((message, index) => (
          <div key={sdkMessages[index]?.id ?? index} className="text-sm">
            {message.role === "user" && (
              <div className="ms-auto w-fit max-w-[90%] rounded-lg bg-emerald-900/50 px-3 py-1.5">
                {message.text}
              </div>
            )}
            {message.role === "assistant" && (
              <div className="max-w-[95%] space-y-1.5">
                {(message.text || message.stage) && (
                  <div className="w-fit rounded-lg bg-neutral-800 px-3 py-1.5 whitespace-pre-wrap">
                    {message.text || <span className="text-xs text-neutral-400">{message.stage}…</span>}
                  </div>
                )}
                {message.activity.length > 0 && (
                  <details className="rounded border border-neutral-800 bg-neutral-950/70 px-2 py-1.5">
                    <summary className="cursor-pointer text-[11px] text-neutral-400">
                      Activity timeline · {message.activity.length} events
                      {message.stage && <span className="ms-2 text-emerald-400">{message.stage}</span>}
                    </summary>
                    <ol className="mt-2 space-y-2 border-s border-neutral-700 ps-3">
                      {message.activity.map((item) => (
                        <li key={item.id} className="relative text-[11px]">
                          <span className={`absolute -start-[17px] top-1 h-1.5 w-1.5 rounded-full ${item.status === "running" ? "bg-amber-400" : "bg-emerald-500"}`} />
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-neutral-300">{item.label}</span>
                            <span className="shrink-0 text-neutral-500">
                              {item.status === "running"
                                ? "In progress"
                                : item.finishedAt != null
                                  ? `${Math.max(0, (item.finishedAt - item.startedAt) / 1000).toFixed(1)}s`
                                  : "Recorded"}
                            </span>
                          </div>
                          {item.detail && <p className="mt-1 whitespace-pre-wrap break-words text-neutral-500">{item.detail}</p>}
                        </li>
                      ))}
                    </ol>
                  </details>
                )}
              </div>
            )}
          </div>
        ))}
      </div>

      {stopError && <p role="alert" className="px-3 pb-2 text-xs text-red-400">{stopError}</p>}
      <div className="flex gap-2 border-t border-neutral-800 p-3">
        <input
          value={input}
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              send();
            }
          }}
          placeholder={busy ? "agent working…" : "Ask the agent…"}
          disabled={busy}
          className="flex-1 rounded-md border border-neutral-700 bg-neutral-900 px-2.5 py-1.5 text-sm focus:border-emerald-600 focus:outline-none disabled:opacity-40"
        />
        <Button onClick={send} disabled={busy}>Send</Button>
      </div>
    </aside>
  );
}

export function AbstentionBadge({ reason }: { reason: string }) {
  const tone = reason === "llm_unconfigured" ? "info" : "warn";
  return <Badge tone={tone}>abstained: {reason}</Badge>;
}

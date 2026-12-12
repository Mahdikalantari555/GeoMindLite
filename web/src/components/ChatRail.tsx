import { useEffect, useRef, useState } from "react";
import { api, streamAgentRunEvents, streamChat } from "../lib/api";
import { useStore } from "../lib/store";
import { Badge, Button, Spinner } from "./ui";
import type { MapHandle } from "./MapCanvas";

interface ActivityItem {
  id: string;
  label: string;
  status: "running" | "completed";
  startedAt: number;
  finishedAt?: number;
  detail?: string;
}

interface ChatMessage {
  role: "user" | "assistant" | "error";
  text: string;
  stage?: string;
  activity?: ActivityItem[];
  startedAt?: number;
  finishedAt?: number;
  runId?: string;
}

export function ChatRail(props: { map: MapHandle | null }) {
  const { state, dispatch, refresh } = useStore();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [stopError, setStopError] = useState<string | null>(null);
  const inputRef = useRef(input);
  inputRef.current = input;
  const busy = state.chatBusy;

  useEffect(() => {
    void api.conversations().then((convs) => {
      dispatch({ type: "conversations", conversations: convs });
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
        setMessages(detail.turns.filter((turn) => turn.role !== "tool").map((turn) => ({
          role: turn.role === "user" ? ("user" as const) : ("assistant" as const),
          text: turn.content,
        })));
        const startedAt = Date.now();
        setMessages((previous) => [...previous, {
          role: "assistant", text: "", stage: "Reconnecting", activity: [],
          startedAt, runId: run.run_id,
        }]);
        setActiveRunId(run.run_id);
        dispatch({ type: "chat-busy", busy: true });
        const update = (change: (message: ChatMessage) => ChatMessage) => {
          setMessages((previous) => {
            const next = [...previous];
            const index = next.findIndex((message) => message.role === "assistant" && message.startedAt === startedAt);
            if (index >= 0) next[index] = change(next[index]);
            return next;
          });
        };
        await streamAgentRunEvents(run.run_id, 0, (raw: unknown) => {
          const event = raw as import("../lib/types").AgentEvent;
          if (event.type === "status") update((message) => ({ ...message, stage: event.stage, activity: [...(message.activity ?? []), { id: `restore-stage-${message.activity?.length ?? 0}`, label: event.stage.replaceAll("_", " "), status: "completed", startedAt: Date.now(), finishedAt: Date.now() }] }));
          if (event.type === "tool_call") update((message) => ({ ...message, stage: `Running ${event.name}`, activity: [...(message.activity ?? []), { id: `restore-tool-${message.activity?.length ?? 0}`, label: event.name, status: "running", startedAt: Date.now() }] }));
          if (event.type === "tool_result") update((message) => {
            const activity = [...(message.activity ?? [])];
            let index = -1;
            for (let cursor = activity.length - 1; cursor >= 0; cursor -= 1) {
              if (activity[cursor].label === event.name && activity[cursor].status === "running") {
                index = cursor;
                break;
              }
            }
            if (index >= 0) activity[index] = { ...activity[index], status: "completed", finishedAt: Date.now(), detail: event.result.slice(0, 240) };
            return { ...message, activity };
          });
          if (event.type === "message") update((message) => ({ ...message, text: event.text }));
          if (event.type === "error") update((message) => ({ ...message, stage: `Failed: ${event.code}`, finishedAt: Date.now() }));
          if (event.type === "done") update((message) => ({ ...message, stage: message.stage?.startsWith("Failed") ? message.stage : "Completed", finishedAt: Date.now() }));
        });
      } catch {
        if (!disposed) setMessages((previous) => previous.map((message) => message.runId ? { ...message, stage: "Reconnect unavailable" } : message));
      } finally {
        if (!disposed) {
          dispatch({ type: "chat-busy", busy: false });
          setActiveRunId(null);
        }
      }
    }
    void restoreActiveRun();
    return () => { disposed = true; };
  }, [dispatch]);

  async function send() {
    const message = inputRef.current.trim();
    if (!message || busy) return;
    setInput("");
    dispatch({ type: "chat-busy", busy: true });
    const runStartedAt = Date.now();
    setMessages((prev) => [
      ...prev,
      { role: "user", text: message },
      { role: "assistant", text: "", stage: "Starting", activity: [], startedAt: runStartedAt },
    ]);

    const updateRun = (update: (run: ChatMessage) => ChatMessage) => {
      setMessages((prev) => {
        const next = [...prev];
        for (let index = next.length - 1; index >= 0; index -= 1) {
          if (next[index].role === "assistant" && next[index].startedAt === runStartedAt) {
            next[index] = update(next[index]);
            break;
          }
        }
        return next;
      });
    };

    const handleEvent = (raw: unknown) => {
      const event = raw as import("../lib/types").AgentEvent & {run_id?:string;sequence?:number};
      if (event.run_id) {
        setActiveRunId(event.run_id);
        updateRun((run) => ({ ...run, runId: event.run_id }));
      }
      switch (event.type) {
        case "status": {
          updateRun((run) => ({
            ...run,
            stage: event.stage,
            activity: [
              ...(run.activity ?? []),
              {
                id: `stage-${run.activity?.length ?? 0}-${runStartedAt}`,
                label: event.stage.replaceAll("_", " "),
                status: "completed",
                startedAt: Date.now(),
                finishedAt: Date.now(),
              },
            ],
          }));
          break;
        }
        case "tool_call":
          updateRun((run) => ({
            ...run,
            stage: `Running ${event.name}`,
            activity: [
              ...(run.activity ?? []),
              {
                id: `tool-${run.activity?.length ?? 0}-${runStartedAt}`,
                label: event.name,
                status: "running",
                startedAt: Date.now(),
              },
            ],
          }));
          break;
        case "tool_result":
          updateRun((run) => {
            const activity = [...(run.activity ?? [])];
            let index = -1;
            for (let cursor = activity.length - 1; cursor >= 0; cursor -= 1) {
              if (activity[cursor].label === event.name && activity[cursor].status === "running") {
                index = cursor;
                break;
              }
            }
            if (index >= 0) {
              activity[index] = {
                ...activity[index],
                status: "completed",
                finishedAt: Date.now(),
                detail: event.result.slice(0, 240),
              };
            } else {
              activity.push({
                id: `tool-result-${activity.length}-${runStartedAt}`,
                label: event.name,
                status: "completed",
                startedAt: Date.now(),
                finishedAt: Date.now(),
                detail: event.result.slice(0, 240),
              });
            }
            return { ...run, activity };
          });
          break;
        case "memory_proposal":
          updateRun((run) => ({
            ...run,
            stage: "Awaiting your approval",
            activity: [
              ...(run.activity ?? []),
              {
                id: `memory-proposal-${run.activity?.length ?? 0}-${runStartedAt}`,
                label: "Memory proposal created",
                status: "completed",
                startedAt: Date.now(),
                finishedAt: Date.now(),
                detail: `Category: ${event.category} · Proposal: ${event.proposal_id}`,
              },
            ],
          }));
          break;
        case "map_action": {
          if (event.action === "focus" && event.bounds && props.map) {
            props.map.fitBounds(event.bounds as [number, number, number, number]);
          }
          if (event.action === "add_roi" || event.action === "job_started") {
            void refresh();
          }
          break;
        }
        case "message":
          updateRun((run) => ({ ...run, text: event.text, stage: "Completed", finishedAt: Date.now() }));
          break;
        case "error":
          updateRun((run) => ({
            ...run,
            stage: "Failed",
            finishedAt: Date.now(),
            activity: [
              ...(run.activity ?? []),
              {
                id: `error-${run.activity?.length ?? 0}-${runStartedAt}`,
                label: `Failed: ${event.code}`,
                status: "completed",
                startedAt: Date.now(),
                finishedAt: Date.now(),
              },
            ],
          }));
          break;
        case "done":
          dispatch({ type: "active-conversation", id: event.conversation_id });
          updateRun((run) => ({
            ...run,
            stage: run.stage === "Failed" ? run.stage : "Completed",
            finishedAt: run.finishedAt ?? Date.now(),
          }));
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
      updateRun((run) => ({ ...run, stage: "Connection failed", finishedAt: Date.now() }));
      setMessages((prev) => [...prev, { role: "error", text: code }]);
    } finally {
      dispatch({ type: "chat-busy", busy: false });
      setActiveRunId(null);
    }
  }

  async function stopRun() {
    if (!activeRunId) return;
    setStopError(null);
    try {
      await api.cancelAgentRun(activeRunId);
    } catch (error) {
      setStopError((error as { message?: string }).message ?? "Unable to stop this run.");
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
        {busy && <Button variant="danger" className="ms-auto px-2 py-1 text-xs" disabled={!activeRunId} onClick={() => void stopRun()}>Stop</Button>}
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
              <div className="max-w-[95%] space-y-1.5">
                {(message.text || message.stage) && (
                  <div className="w-fit rounded-lg bg-neutral-800 px-3 py-1.5 whitespace-pre-wrap">
                    {message.text || <span className="text-xs text-neutral-400">{message.stage}…</span>}
                  </div>
                )}
                {message.activity && message.activity.length > 0 && (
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
            {message.role === "error" && (
              <div className="w-fit rounded-lg bg-red-900/50 px-3 py-1.5 text-xs text-red-300">
                error: {message.text}
              </div>
            )}
          </div>
        ))}
      </div>

      {stopError && <p role="alert" className="px-3 pb-2 text-xs text-red-400">{stopError}</p>}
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

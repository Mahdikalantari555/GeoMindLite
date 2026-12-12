import { useEffect, useState } from "react";
import { api, ApiError, streamEvents } from "../lib/api";
import { Badge, Button, Card, Input, Spinner } from "../components/ui";
import type { MemoryItem, MemoryProposal } from "../lib/types";

function errorText(error: unknown): string {
  return error instanceof ApiError ? `${error.code}: ${error.message}` : String(error);
}

export function TeachView() {
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [proposals, setProposals] = useState<MemoryProposal[]>([]);
  const [content, setContent] = useState("");
  const [category, setCategory] = useState("preference");
  const [rationale, setRationale] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editContent, setEditContent] = useState("");
  const [editCategory, setEditCategory] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function reload() {
    try {
      const [nextMemories, nextProposals] = await Promise.all([
        api.listMemories(true),
        api.listMemoryProposals("pending"),
      ]);
      setMemories(nextMemories);
      setProposals(nextProposals);
      setError(null);
    } catch (cause) {
      setError(errorText(cause));
    }
  }

  useEffect(() => {
    let disposed = false;
    let retry: number | undefined;
    const controller = new AbortController();
    void reload();
    async function connect() {
      try {
        await streamEvents((raw: unknown) => {
          const event = raw as {type?:string;payload?:{type?:string}};
          if (event.type === "agent_run" && event.payload?.type === "memory_proposal") {
            void reload();
          }
        }, controller.signal);
      } catch {
        // Reconnect unless this panel has unmounted.
      }
      if (!disposed) retry = window.setTimeout(() => void connect(), 1500);
    }
    void connect();
    return () => {
      disposed = true;
      controller.abort();
      if (retry !== undefined) window.clearTimeout(retry);
    };
  }, []);

  async function propose() {
    if (!content.trim()) return;
    setBusy(true);
    try {
      await api.createMemoryProposal({ content: content.trim(), category: category.trim() || "general", rationale: rationale.trim() });
      setContent("");
      setRationale("");
      await reload();
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setBusy(false);
    }
  }

  async function approve(proposal: MemoryProposal) {
    setBusy(true);
    try {
      await api.approveMemoryProposal(proposal.id);
      await reload();
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setBusy(false);
    }
  }

  async function reject(proposal: MemoryProposal) {
    setBusy(true);
    try {
      await api.rejectMemoryProposal(proposal.id);
      await reload();
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setBusy(false);
    }
  }

  async function saveEdit(memory: MemoryItem) {
    setBusy(true);
    try {
      await api.updateMemory(memory.id, { content: editContent.trim(), category: editCategory.trim() });
      setEditingId(null);
      await reload();
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setBusy(false);
    }
  }

  async function setStatus(memory: MemoryItem, status: "active" | "disabled") {
    setBusy(true);
    try {
      await api.updateMemory(memory.id, { status });
      await reload();
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setBusy(false);
    }
  }

  async function remove(memory: MemoryItem) {
    if (!window.confirm("Delete this approved Memory item?")) return;
    setBusy(true);
    try {
      await api.deleteMemory(memory.id);
      await reload();
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3 p-3">
      <Card>
        <div className="mb-2 text-sm font-medium">Teach Agent · Memory</div>
        <p className="mb-3 text-xs text-neutral-500">
          Approved Memory stores concise preferences and workspace context. It is separate from ingested documents and executable Skills. Nothing becomes active until you approve it.
        </p>
        <label className="mb-1 block text-xs text-neutral-400">Proposed memory</label>
        <textarea
          value={content}
          onChange={(event) => setContent(event.target.value)}
          maxLength={2000}
          rows={3}
          placeholder="e.g. Prefer Sentinel-2 imagery when cloud cover is below 20%."
          className="w-full rounded border border-neutral-700 bg-neutral-950 p-2 text-sm"
        />
        <div className="mt-2 grid grid-cols-2 gap-2">
          <label className="text-xs text-neutral-400">Category
            <Input value={category} onChange={setCategory} placeholder="preference" />
          </label>
          <label className="text-xs text-neutral-400">Why remember this?
            <Input value={rationale} onChange={setRationale} placeholder="Optional rationale" />
          </label>
        </div>
        <div className="mt-2 flex justify-end">
          <Button disabled={busy || !content.trim()} onClick={() => void propose()}>
            {busy ? <Spinner /> : "Create proposal"}
          </Button>
        </div>
      </Card>

      <Card>
        <div className="mb-2 flex items-center justify-between">
          <span className="text-sm font-medium">Pending approval</span>
          <Badge>{proposals.length}</Badge>
        </div>
        {proposals.length === 0 && <p className="text-xs text-neutral-500">No pending proposals.</p>}
        <div className="space-y-2">
          {proposals.map((proposal) => (
            <div key={proposal.id} className="rounded border border-amber-900/50 p-2">
              <div className="mb-1 flex items-center gap-2">
                <Badge tone="warn">Pending</Badge>
                <span className="text-xs text-neutral-400">{proposal.category}</span>
              </div>
              <p className="whitespace-pre-wrap text-sm">{proposal.content}</p>
              {proposal.rationale && <p className="mt-1 text-xs text-neutral-500">{proposal.rationale}</p>}
              <p className="mt-1 text-[10px] text-neutral-600">
                {proposal.source_run_id ? `Agent run ${proposal.source_run_id}` : "Manually proposed"}
              </p>
              <div className="mt-2 flex justify-end gap-2">
                <Button variant="ghost" className="px-2 py-1 text-xs" disabled={busy} onClick={() => void reject(proposal)}>Reject</Button>
                <Button className="px-2 py-1 text-xs" disabled={busy} onClick={() => void approve(proposal)}>Approve Memory</Button>
              </div>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <div className="mb-2 flex items-center justify-between">
          <span className="text-sm font-medium">Approved Memory</span>
          <Badge>{memories.length}</Badge>
        </div>
        {memories.length === 0 && <p className="text-xs text-neutral-500">No approved Memory yet.</p>}
        <div className="space-y-2">
          {memories.map((memory) => (
            <div key={memory.id} className="rounded border border-neutral-800 p-2">
              <div className="mb-1 flex items-center gap-2">
                <Badge tone={memory.status === "active" ? "ok" : "warn"}>{memory.status}</Badge>
                <span className="text-xs text-neutral-400">{memory.category}</span>
              </div>
              {editingId === memory.id ? (
                <>
                  <Input value={editCategory} onChange={setEditCategory} placeholder="Category" />
                  <textarea value={editContent} onChange={(event) => setEditContent(event.target.value)} rows={3} className="mt-2 w-full rounded border border-neutral-700 bg-neutral-950 p-2 text-sm" />
                  <div className="mt-2 flex justify-end gap-2">
                    <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => setEditingId(null)}>Cancel</Button>
                    <Button className="px-2 py-1 text-xs" disabled={busy || !editContent.trim()} onClick={() => void saveEdit(memory)}>Save</Button>
                  </div>
                </>
              ) : (
                <>
                  <p className="whitespace-pre-wrap text-sm">{memory.content}</p>
                  <p className="mt-1 text-[10px] text-neutral-600">
                    {memory.source_run_id ? `Source run ${memory.source_run_id}` : "Manual"} · Updated {new Date(memory.updated_at * 1000).toLocaleDateString()}
                  </p>
                  <div className="mt-2 flex flex-wrap justify-end gap-2">
                    <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => { setEditingId(memory.id); setEditContent(memory.content); setEditCategory(memory.category); }}>Edit</Button>
                    <Button variant="ghost" className="px-2 py-1 text-xs" disabled={busy} onClick={() => void setStatus(memory, memory.status === "active" ? "disabled" : "active")}>{memory.status === "active" ? "Disable" : "Enable"}</Button>
                    <Button variant="danger" className="px-2 py-1 text-xs" disabled={busy} onClick={() => void remove(memory)}>Delete</Button>
                  </div>
                </>
              )}
            </div>
          ))}
        </div>
      </Card>
      {error && <p role="alert" className="text-xs text-red-400">{error}</p>}
    </div>
  );
}

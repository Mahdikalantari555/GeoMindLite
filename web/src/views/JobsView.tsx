import { useEffect, useState } from "react";
import { api, ApiError, streamEvents } from "../lib/api";
import { Badge, Button, Card, Spinner } from "../components/ui";
import type { AgentRun, Job } from "../lib/types";

function errorText(error: unknown): string {
  return error instanceof ApiError ? `${error.code}: ${error.message}` : String(error);
}

function timestamp(value?: number): string {
  return value ? new Date(value * 1000).toLocaleString() : "—";
}

export function JobsView() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState<string | null>(null);

  async function reload() {
    try {
      const [nextJobs, runResult] = await Promise.all([api.listJobs(100), api.listAgentRuns(100)]);
      setJobs(nextJobs);
      setRuns(runResult.runs);
      setError(null);
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let disposed = false;
    let retry: number | undefined;
    const controller = new AbortController();
    void reload();
    async function connect() {
      try {
        await streamEvents((raw) => {
          const event = raw as {type?:string;job_id?:string;kind?:string;status?:Job["status"];progress?:number;stage?:string|null;error_code?:string|null;payload?:{type?:string;stage?:string}};
          if (event.type === "job" && event.job_id) {
            setJobs((current) => {
              const existing = current.find((job) => job.job_id === event.job_id);
              const next: Job = {
                job_id: event.job_id!,
                kind: event.kind ?? existing?.kind ?? "background",
                status: event.status ?? existing?.status ?? "pending",
                progress: event.progress ?? existing?.progress ?? 0,
                stage: event.stage ?? existing?.stage ?? null,
                error_code: event.error_code ?? existing?.error_code ?? null,
                created_at: existing?.created_at,
                updated_at: Date.now() / 1000,
              };
              return existing
                ? current.map((job) => job.job_id === event.job_id ? next : job)
                : [next, ...current].slice(0, 100);
            });
          }
          if (event.type === "agent_run" && (
            event.payload?.type === "done" ||
            (event.payload?.type === "status" && event.payload.stage === "starting")
          )) void reload();
        }, controller.signal);
      } catch {
        // Reconnect below unless this view has unmounted.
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

  async function cancel(run: AgentRun) {
    setCancelling(run.run_id);
    try {
      await api.cancelAgentRun(run.run_id);
      await reload();
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setCancelling(null);
    }
  }

  return (
    <div className="space-y-3 p-3">
      <Card>
        <div className="mb-2 flex items-center justify-between">
          <span className="text-sm font-medium">Background jobs</span>
          <div className="flex items-center gap-2">
            <Badge>{jobs.length}</Badge>
            <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => void reload()}>Refresh</Button>
          </div>
        </div>
        {loading && <Spinner />}
        {!loading && jobs.length === 0 && <p className="text-xs text-neutral-500">No background jobs recorded.</p>}
        <div className="space-y-2">
          {jobs.map((job) => (
            <div key={job.job_id} className="rounded border border-neutral-800 p-2">
              <div className="flex items-center gap-2">
                <span className="min-w-0 flex-1 truncate text-xs font-medium">{job.kind}</span>
                <Badge tone={job.status === "succeeded" ? "ok" : job.status === "failed" ? "bad" : job.status === "running" ? "info" : "warn"}>{job.status}</Badge>
              </div>
              <div className="mt-1 h-1.5 overflow-hidden rounded bg-neutral-800">
                <div className="h-full bg-emerald-500" style={{ width: `${Math.max(0, Math.min(100, job.progress * 100))}%` }} />
              </div>
              <div className="mt-1 flex justify-between gap-2 text-[10px] text-neutral-500">
                <span>{job.stage ?? job.error_code ?? job.job_id}</span>
                <span>{Math.round(job.progress * 100)}%</span>
              </div>
              <p className="mt-1 text-[10px] text-neutral-600">{timestamp(job.updated_at)}</p>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <div className="mb-2 flex items-center justify-between">
          <span className="text-sm font-medium">Agent runs</span>
          <Badge>{runs.length}</Badge>
        </div>
        {runs.length === 0 && <p className="text-xs text-neutral-500">No Agent runs recorded.</p>}
        <div className="space-y-2">
          {runs.map((run) => (
            <div key={run.run_id} className="rounded border border-neutral-800 p-2">
              <div className="flex items-center gap-2">
                <span className="min-w-0 flex-1 truncate font-mono text-[10px]">{run.run_id}</span>
                <Badge tone={run.status === "completed" ? "ok" : run.status === "failed" || run.status === "interrupted" ? "bad" : run.status === "running" ? "info" : "warn"}>{run.status}</Badge>
              </div>
              <p className="mt-1 text-[10px] text-neutral-500">Conversation {run.conversation_id} · {run.last_sequence} events · {timestamp(run.updated_at)}</p>
              {run.error_code && <p className="mt-1 text-[10px] text-red-400">{run.error_code}</p>}
              {(run.status === "pending" || run.status === "running") && (
                <div className="mt-2 flex justify-end">
                  <Button variant="danger" className="px-2 py-1 text-[10px]" disabled={cancelling === run.run_id} onClick={() => void cancel(run)}>
                    {cancelling === run.run_id ? <Spinner /> : "Stop run"}
                  </Button>
                </div>
              )}
            </div>
          ))}
        </div>
      </Card>
      {error && <p role="alert" className="text-xs text-red-400">{error}</p>}
    </div>
  );
}

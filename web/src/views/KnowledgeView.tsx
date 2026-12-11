import { useEffect, useState } from "react";
import { api, ApiError } from "../lib/api";
import { Badge, Button, Card, Input, Spinner } from "../components/ui";
import type { AnswerReply, Asset, Job, SearchHit } from "../lib/types";

const ABSTENTION_HINTS: Record<string, string> = {
  llm_unconfigured: "No LLM endpoint configured — set it in Settings, or use the agent chat with a configured model.",
  no_evidence: "Nothing in memory matched this question.",
  citation_required: "The model produced an answer without valid citations — discarded.",
  llm_unavailable: "The LLM endpoint could not be reached.",
  insufficient_evidence: "The model judged the evidence insufficient.",
};

export function KnowledgeView() {
  const [assets, setAssets] = useState<Asset[]>([]);
  const [ingestPath, setIngestPath] = useState("");
  const [ingestJob, setIngestJob] = useState<Job | null>(null);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<AnswerReply | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadAssets() {
    try {
      setAssets(await api.listAssets());
    } catch {
      /* gateway offline */
    }
  }

  useEffect(() => {
    void loadAssets();
  }, []);

  async function ingest() {
    if (!ingestPath) return;
    setBusy(true);
    setError(null);
    try {
      const { job_id } = await api.ingest(ingestPath);
      const poll = setInterval(async () => {
        const job = await api.getJob(job_id);
        setIngestJob(job);
        if (job.status === "succeeded" || job.status === "failed") {
          clearInterval(poll);
          setBusy(false);
          await loadAssets();
        }
      }, 800);
    } catch (e) {
      setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));
      setBusy(false);
    }
  }

  async function runSearch() {
    if (!query) return;
    setError(null);
    try {
      setHits(await api.search(query));
    } catch (e) {
      setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));
    }
  }

  async function runAsk() {
    if (!question) return;
    setBusy(true);
    setError(null);
    setAnswer(null);
    try {
      setAnswer(await api.ask(question));
    } catch (e) {
      setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3 overflow-y-auto p-3">
      <Card>
        <div className="mb-2 text-sm font-medium">Ingest</div>
        <div className="flex gap-2">
          <Input
            value={ingestPath}
            onChange={setIngestPath}
            placeholder="workspace path, e.g. /home/me/docs/report.md"
          />
          <Button onClick={() => void ingest()} disabled={busy}>
            {busy ? <Spinner /> : "Ingest"}
          </Button>
        </div>
        {ingestJob && (
          <div className="mt-2 text-xs">
            <Badge tone={ingestJob.status === "succeeded" ? "ok" : ingestJob.status === "failed" ? "bad" : "info"}>
              {ingestJob.status} {ingestJob.stage ?? ""}{" "}
              {ingestJob.progress ? `${Math.round(ingestJob.progress * 100)}%` : ""}
            </Badge>
            {ingestJob.status === "failed" && (
              <span className="ms-2 text-red-400">{ingestJob.error_code}</span>
            )}
          </div>
        )}
      </Card>

      <Card>
        <div className="mb-2 text-sm font-medium">Assets ({assets.length})</div>
        <div className="max-h-44 space-y-1 overflow-y-auto">
          {assets.map((asset) => (
            <div key={asset.id} className="flex items-center gap-2 text-xs">
              <Badge tone="info">{asset.kind}</Badge>
              <span className="truncate">{asset.title ?? asset.source_path}</span>
              <span className="text-neutral-500">{asset.segments} seg</span>
              <Button
                variant="danger"
                className="ms-auto px-2 py-0.5 text-[10px]"
                onClick={() => void api.deleteAsset(asset.id).then(() => void loadAssets())}
              >
                delete
              </Button>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <div className="mb-2 text-sm font-medium">Search</div>
        <div className="flex gap-2">
          <Input value={query} onChange={setQuery} placeholder="hybrid search…" />
          <Button onClick={() => void runSearch()}>Search</Button>
        </div>
        <div className="mt-3 space-y-2">
          {hits.map((hit) => (
            <div key={hit.segment_id} className="rounded border border-neutral-800 p-2">
              <div className="mb-1 flex items-center gap-2 text-[11px] text-neutral-500">
                <span>{hit.title ?? hit.source_path}</span>
                <span className="ms-auto">{Math.round(hit.relevance * 100)}%</span>
              </div>
              <div className="h-1 w-full rounded bg-neutral-800">
                <div className="h-1 rounded bg-emerald-600" style={{ width: `${Math.round(hit.relevance * 100)}%` }} />
              </div>
              <p className="mt-1.5 line-clamp-3 text-xs text-neutral-300">{hit.text}</p>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <div className="mb-2 text-sm font-medium">Ask (citations or abstention)</div>
        <div className="flex gap-2">
          <Input value={question} onChange={setQuestion} placeholder="Question over your documents…" />
          <Button onClick={() => void runAsk()} disabled={busy}>
            {busy ? <Spinner /> : "Ask"}
          </Button>
        </div>
        {answer && (
          <div className="mt-3 rounded border border-neutral-800 p-2">
            {answer.abstained ? (
              <div>
                <Badge tone="warn">abstained: {answer.abstention_reason}</Badge>
                <p className="mt-1 text-xs text-neutral-400">
                  {ABSTENTION_HINTS[answer.abstention_reason ?? ""] ?? ""}
                </p>
              </div>
            ) : (
              <div>
                <p className="whitespace-pre-wrap text-sm text-neutral-200">{answer.text}</p>
                <div className="mt-2 flex flex-wrap gap-1">
                  {answer.citations.map((c, index) => {
                    const evidence = answer.evidence.find((e) => e.segment_id === c.segment_id);
                    return (
                      <Badge key={index} tone="ok">
                        {evidence?.title ?? c.segment_id}{" "}
                        {typeof c.locator === "object" && "page" in c.locator ? `p.${c.locator.page}` : ""}
                      </Badge>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        )}
      </Card>

      {error && <p className="text-xs text-red-400">{error}</p>}
    </div>
  );
}

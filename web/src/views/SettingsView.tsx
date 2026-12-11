import { useEffect, useState } from "react";
import { api, setToken, ApiError } from "../lib/api";
import { getRuntimeMode, pickWorkspaceFolder } from "../lib/runtime";
import { useStore } from "../lib/store";
import { Badge, Button, Card, Input } from "../components/ui";
import type { Settings } from "../lib/types";

export function SettingsView() {
  const { state, refresh } = useStore();
  const [settings, setSettings] = useState<Settings | null>(null);
  const [baseUrl, setBaseUrl] = useState("");
  const [modelId, setModelId] = useState("");
  const [keyEnv, setKeyEnv] = useState("GEOMINDLITE_LLM_API_KEY");
  const [runtimeKey, setRuntimeKey] = useState("");
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [workspacePath, setWorkspacePath] = useState("");
  const [workspaceBusy, setWorkspaceBusy] = useState(false);
  const desktop = getRuntimeMode() === "desktop";
  const health = state.health;

  useEffect(() => {
    api.getSettings().then((s) => {
      setSettings(s);
      setBaseUrl(s.llm_api_base_url);
      setModelId(s.llm_model_id);
      setKeyEnv(s.llm_api_key_env);
    }).catch(() => undefined);
  }, []);

  async function save() {
    setError(null);
    try {
      const patch: Partial<Settings> & { llm_api_key?: string } = {
        llm_api_base_url: baseUrl,
        llm_model_id: modelId,
        llm_api_key_env: keyEnv,
      };
      if (runtimeKey) patch.llm_api_key = runtimeKey;
      const updated = await api.updateSettings(patch);
      setSettings(updated);
      setRuntimeKey("");
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
      await refresh();
    } catch (e) {
      setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));
    }
  }

  async function browseWorkspace() {
    setError(null);
    try {
      const selected = await pickWorkspaceFolder();
      if (selected) setWorkspacePath(selected);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  async function createWorkspace() {
    if (!workspacePath.trim()) return;
    setWorkspaceBusy(true);
    setError(null);
    try {
      await api.createWorkspace(workspacePath);
      await refresh();
    } catch (e) {
      setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));
    } finally {
      setWorkspaceBusy(false);
    }
  }

  return (
    <div className="space-y-3 overflow-y-auto p-3">
      <Card>
        <div className="mb-2 text-sm font-medium">Workspace</div>
        {health?.workspace.configured ? (
          <div className="space-y-1 text-xs text-neutral-400">
            <p className="font-mono">{health.workspace.path}</p>
            <div className="flex gap-2">
              <Badge tone={health.search_readiness === "full" ? "ok" : "warn"}>
                search: {health.search_readiness}
              </Badge>
              <Badge tone="info">schema v{health.workspace.schema_version}</Badge>
            </div>
          </div>
        ) : (
          <div className="space-y-2">
            <div className="flex gap-2">
              <Input
                value={workspacePath}
                onChange={setWorkspacePath}
                placeholder="absolute path for the workspace…"
              />
              {desktop && <Button variant="secondary" onClick={() => void browseWorkspace()}>Browse</Button>}
            </div>
            <Button disabled={workspaceBusy || !workspacePath.trim()} onClick={() => void createWorkspace()}>
              {workspaceBusy ? "Creating…" : "Create workspace"}
            </Button>
          </div>
        )}
      </Card>

      <Card>
        <div className="mb-2 text-sm font-medium">LLM (OpenAI-compatible, free tiers work)</div>
        <div className="space-y-2">
          <label className="block text-xs text-neutral-400">
            base URL
            <Input value={baseUrl} onChange={setBaseUrl} placeholder="https://openrouter.ai/api/v1" />
          </label>
          <label className="block text-xs text-neutral-400">
            model id
            <Input value={modelId} onChange={setModelId} placeholder="provider/model:free" />
          </label>
          <label className="block text-xs text-neutral-400">
            key env var name
            <Input value={keyEnv} onChange={setKeyEnv} />
          </label>
          <label className="block text-xs text-neutral-400">
            runtime API key (write-only, never stored or echoed back)
            <Input value={runtimeKey} onChange={setRuntimeKey} type="password" placeholder="sk-…" />
          </label>
          <div className="flex items-center gap-2">
            <Button onClick={() => void save()}>Apply</Button>
            {saved && <Badge tone="ok">applied</Badge>}
            {settings && <Badge tone="info">provider: {settings.llm_provider}</Badge>}
          </div>
        </div>
      </Card>

      <Card>
        <div className="mb-2 text-sm font-medium">Gateway token (optional)</div>
        <div className="flex gap-2">
          <TokenInput />
        </div>
      </Card>

      {error && <p className="text-xs text-red-400">{error}</p>}
    </div>
  );
}


function TokenInput() {
  const [value, setValue] = useState("");
  return (
    <Input
      value={value}
      onChange={(next) => {
        setValue(next);
        setToken(next || null);
      }}
      placeholder="bearer token if GEOMINDLITE_API_TOKEN is set"
      type="password"
    />
  );
}

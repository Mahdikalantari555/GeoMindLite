import { useStore } from "../lib/store";
import { Badge } from "./ui";

export function Topbar() {
  const { state } = useStore();
  const health = state.health;
  const project = health?.project;
  return (
    <header className="flex items-center gap-3 border-b border-neutral-800 bg-neutral-900 px-4 py-2">
      <span className="text-sm font-semibold tracking-wide text-emerald-400">
        GeoMindLite
      </span>
      {health === null ? (
        <Badge tone="bad">gateway offline</Badge>
      ) : (
        <>
          <Badge tone="info">v{health.version}</Badge>
          {project?.configured ?? health.workspace.configured ? (
            <Badge tone="ok">
              {project?.name ?? "Project"} · search {health.search_readiness}
            </Badge>
          ) : (
            <Badge tone="warn">initializing Project</Badge>
          )}
        </>
      )}
      <span className="ms-auto text-xs text-neutral-500">
        local-first · citations or abstention
      </span>
    </header>
  );
}

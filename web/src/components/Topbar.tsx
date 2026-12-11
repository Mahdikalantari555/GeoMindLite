import { useStore } from "../lib/store";
import { Badge } from "./ui";

export function Topbar() {
  const { state } = useStore();
  const health = state.health;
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
          {health.workspace.configured ? (
            <Badge tone="ok">
              workspace ready · search {health.search_readiness}
            </Badge>
          ) : (
            <Badge tone="warn">no workspace</Badge>
          )}
        </>
      )}
      <span className="ms-auto text-xs text-neutral-500">
        local-first · citations or abstention
      </span>
    </header>
  );
}

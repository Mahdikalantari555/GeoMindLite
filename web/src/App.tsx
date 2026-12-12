import { useEffect, useRef, useState } from "react";
import { MapCanvas, type MapHandle } from "./components/MapCanvas";
import { ChatRail } from "./components/ChatRail";
import { Topbar } from "./components/Topbar";
import { AcquireView } from "./views/AcquireView";
import { KnowledgeView } from "./views/KnowledgeView";
import { SettingsView } from "./views/SettingsView";
import { AnalysisView } from "./views/AnalysisView";
import { SkillsView } from "./views/SkillsView";
import { LayersView } from "./views/LayersView";
import { JobsView } from "./views/JobsView";
import { TeachView } from "./views/TeachView";
import { StoreProvider, useStore } from "./lib/store";
import { cx } from "./components/ui";

type Tab = "acquire" | "layers" | "knowledge" | "analysis" | "teach" | "skills" | "jobs" | "settings";
type WorkspaceLayout = {
  workspaceWidth: number;
  agentWidth: number;
  workspaceCollapsed: boolean;
  agentCollapsed: boolean;
};

const DEFAULT_LAYOUT: WorkspaceLayout = {
  workspaceWidth: 320,
  agentWidth: 384,
  workspaceCollapsed: false,
  agentCollapsed: false,
};

const LAYOUT_STORAGE_KEY = "geomindlite.workspace-layout.v1";

function readWorkspaceLayout(): WorkspaceLayout {
  if (typeof window === "undefined") return DEFAULT_LAYOUT;
  try {
    const raw = window.localStorage.getItem(LAYOUT_STORAGE_KEY);
    if (!raw) return DEFAULT_LAYOUT;
    const value = JSON.parse(raw) as Partial<WorkspaceLayout>;
    return {
      workspaceWidth: Math.max(248, Math.min(520, Number(value.workspaceWidth) || 320)),
      agentWidth: Math.max(300, Math.min(560, Number(value.agentWidth) || 384)),
      workspaceCollapsed: value.workspaceCollapsed === true,
      agentCollapsed: value.agentCollapsed === true,
    };
  } catch {
    return DEFAULT_LAYOUT;
  }
}

type Surface = "workspace" | "map" | "agent";
type DragState = { side: "workspace" | "agent"; startX: number; startWidth: number };

function Shell() {
  const [tab, setTab] = useState<Tab>("acquire");
  const [map, setMap] = useState<MapHandle | null>(null);
  const [mobileSurface, setMobileSurface] = useState<Surface>("map");
  const [initialLayout] = useState(readWorkspaceLayout);
  const [workspaceWidth, setWorkspaceWidth] = useState(initialLayout.workspaceWidth);
  const [agentWidth, setAgentWidth] = useState(initialLayout.agentWidth);
  const [workspaceCollapsed, setWorkspaceCollapsed] = useState(initialLayout.workspaceCollapsed);
  const [agentCollapsed, setAgentCollapsed] = useState(initialLayout.agentCollapsed);
  const drag = useRef<DragState | null>(null);

  useEffect(() => {
    try {
      window.localStorage.setItem(LAYOUT_STORAGE_KEY, JSON.stringify({
        workspaceWidth, agentWidth, workspaceCollapsed, agentCollapsed,
      }));
    } catch {
      // The workspace remains usable when browser storage is unavailable.
    }
  }, [workspaceWidth, agentWidth, workspaceCollapsed, agentCollapsed]);
  const { state, dispatch } = useStore();
  const drawStateRef = useRef(state.drawPoints);
  drawStateRef.current = state.drawPoints;

  const onMapClick = (lngLat: { lng: number; lat: number }) => {
    if (drawStateRef.current !== null) {
      dispatch({
        type: "draw-point",
        point: [Number(lngLat.lng.toFixed(5)), Number(lngLat.lat.toFixed(5))],
      });
    }
  };

  const beginResize = (side: DragState["side"], event: React.PointerEvent<HTMLDivElement>) => {
    if (window.matchMedia("(max-width: 767px)").matches) return;
    const width = side === "workspace" ? workspaceWidth : agentWidth;
    drag.current = { side, startX: event.clientX, startWidth: width };
    event.currentTarget.setPointerCapture(event.pointerId);
  };

  const resize = (event: React.PointerEvent<HTMLDivElement>) => {
    const active = drag.current;
    if (!active) return;
    const delta = event.clientX - active.startX;
    if (active.side === "workspace") {
      setWorkspaceWidth(Math.max(248, Math.min(520, active.startWidth + delta)));
    } else {
      setAgentWidth(Math.max(300, Math.min(560, active.startWidth - delta)));
    }
  };

  const endResize = () => {
    drag.current = null;
  };

  const workspace = (
    <section aria-label="Workspace" className="flex h-full min-h-0 flex-col overflow-hidden border-e border-neutral-800 bg-neutral-900/30">
      <nav aria-label="Workspace tools" className="flex shrink-0 flex-wrap items-center gap-1 border-b border-neutral-800 p-2">
        {(
          [
            ["acquire", "Data"],
            ["layers", "Layers"],
            ["knowledge", "Knowledge"],
            ["analysis", "Analysis"],
            ["teach", "Teach"],
            ["skills", "Skills"],
            ["jobs", "Jobs"],
            ["settings", "Settings"],
          ] as [Tab, string][]
        ).map(([key, label]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            aria-current={tab === key ? "page" : undefined}
            className={cx(
              "rounded-md px-2.5 py-1.5 text-xs",
              tab === key
                ? "bg-emerald-800/60 text-emerald-300"
                : "text-neutral-400 hover:bg-neutral-800",
            )}
          >
            {label}
          </button>
        ))}
      </nav>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {tab === "acquire" && <AcquireView map={map} />}
        {tab === "layers" && <LayersView map={map} />}
        {tab === "knowledge" && <KnowledgeView />}
        {tab === "analysis" && <AnalysisView />}
        {tab === "teach" && <TeachView />}
        {tab === "skills" && <SkillsView />}
        {tab === "jobs" && <JobsView />}
        {tab === "settings" && <SettingsView />}
      </div>
    </section>
  );

  const mapSurface = (
    <main aria-label="Map workspace" className="relative h-full min-w-0 flex-1">
      <MapCanvas onMapReady={setMap} onMapClick={onMapClick} />
    </main>
  );

  const agent = (
    <section aria-label="GeoAI Agent" className="h-full min-h-0 overflow-hidden">
      <ChatRail map={map} />
    </section>
  );

  return (
    <div className="flex h-full flex-col">
      <Topbar />

      <nav aria-label="Mobile workspace navigation" className="flex shrink-0 border-b border-neutral-800 bg-neutral-950 md:hidden">
        {([
          ["workspace", "Workspace"],
          ["map", "Map"],
          ["agent", "Agent"],
        ] as [Surface, string][]).map(([surface, label]) => (
          <button
            key={surface}
            onClick={() => setMobileSurface(surface)}
            aria-current={mobileSurface === surface ? "page" : undefined}
            className={cx(
              "flex-1 px-3 py-2.5 text-sm",
              mobileSurface === surface
                ? "border-b-2 border-emerald-500 text-emerald-300"
                : "text-neutral-400",
            )}
          >
            {label}
          </button>
        ))}
      </nav>

      <div className="hidden min-h-0 flex-1 flex-col md:flex">
        <nav aria-label="Panel controls" className="flex shrink-0 items-center justify-end gap-2 border-b border-neutral-800 bg-neutral-950 px-3 py-1.5">
          <button
            aria-expanded={!workspaceCollapsed}
            onClick={() => setWorkspaceCollapsed((value) => !value)}
            className="rounded px-2 py-1 text-[11px] text-neutral-400 hover:bg-neutral-800 hover:text-neutral-200"
          >
            {workspaceCollapsed ? "Show Workspace" : "Hide Workspace"}
          </button>
          <button
            aria-expanded={!agentCollapsed}
            onClick={() => setAgentCollapsed((value) => !value)}
            className="rounded px-2 py-1 text-[11px] text-neutral-400 hover:bg-neutral-800 hover:text-neutral-200"
          >
            {agentCollapsed ? "Show Agent" : "Hide Agent"}
          </button>
          <button
            onClick={() => {
              setWorkspaceWidth(320);
              setAgentWidth(384);
              setWorkspaceCollapsed(false);
              setAgentCollapsed(false);
            }}
            className="rounded px-2 py-1 text-[11px] text-neutral-400 hover:bg-neutral-800 hover:text-neutral-200"
          >
            Reset layout
          </button>
        </nav>
        <div className="flex min-h-0 flex-1">
          {workspaceCollapsed ? (
            <aside aria-label="Workspace collapsed" className="flex w-10 shrink-0 items-start justify-center border-e border-neutral-800 bg-neutral-900/40 pt-3">
              <button
                title="Expand Workspace"
                aria-label="Expand Workspace"
                onClick={() => setWorkspaceCollapsed(false)}
                className="rounded px-2 py-2 text-xs text-neutral-400 hover:bg-neutral-800"
                style={{ writingMode: "vertical-rl" }}
              >Workspace</button>
            </aside>
          ) : (
            <>
              <div style={{ width: workspaceWidth, flex: "0 0 auto" }}>{workspace}</div>
              <div
                role="separator"
                aria-label="Resize workspace panel"
                aria-orientation="vertical"
                aria-valuenow={workspaceWidth}
                aria-valuemin={248}
                aria-valuemax={520}
                tabIndex={0}
                onKeyDown={(event) => {
                  if (event.key === "ArrowRight") setWorkspaceWidth((value) => Math.min(520, value + 16));
                  if (event.key === "ArrowLeft") setWorkspaceWidth((value) => Math.max(248, value - 16));
                }}
                onPointerDown={(event) => beginResize("workspace", event)}
                onPointerMove={resize}
                onPointerUp={endResize}
                onPointerCancel={endResize}
                className="w-1 shrink-0 cursor-col-resize touch-none bg-neutral-800 hover:bg-emerald-600"
              />
            </>
          )}
          {mapSurface}
          {agentCollapsed ? (
            <aside aria-label="Agent collapsed" className="flex w-10 shrink-0 items-start justify-center border-s border-neutral-800 bg-neutral-900/40 pt-3">
              <button
                title="Expand Agent"
                aria-label="Expand Agent"
                onClick={() => setAgentCollapsed(false)}
                className="rounded px-2 py-2 text-xs text-neutral-400 hover:bg-neutral-800"
                style={{ writingMode: "vertical-rl" }}
              >Agent</button>
            </aside>
          ) : (
            <>
              <div
                role="separator"
                aria-label="Resize Agent panel"
                aria-orientation="vertical"
                aria-valuenow={agentWidth}
                aria-valuemin={300}
                aria-valuemax={560}
                tabIndex={0}
                onKeyDown={(event) => {
                  if (event.key === "ArrowRight") setAgentWidth((value) => Math.max(300, value - 16));
                  if (event.key === "ArrowLeft") setAgentWidth((value) => Math.min(560, value + 16));
                }}
                onPointerDown={(event) => beginResize("agent", event)}
                onPointerMove={resize}
                onPointerUp={endResize}
                onPointerCancel={endResize}
                className="w-1 shrink-0 cursor-col-resize touch-none bg-neutral-800 hover:bg-emerald-600"
              />
              <div style={{ width: agentWidth, flex: "0 0 auto" }}>{agent}</div>
            </>
          )}
        </div>
      </div>

      <div className="min-h-0 flex-1 md:hidden">
        {mobileSurface === "workspace" && workspace}
        {mobileSurface === "map" && mapSurface}
        {mobileSurface === "agent" && agent}
      </div>
    </div>
  );
}

export default function App() {
  return (
    <StoreProvider>
      <Shell />
    </StoreProvider>
  );
}

import { useRef, useState } from "react";
import { MapCanvas, type MapHandle } from "./components/MapCanvas";
import { ChatRail } from "./components/ChatRail";
import { Topbar } from "./components/Topbar";
import { AcquireView } from "./views/AcquireView";
import { KnowledgeView } from "./views/KnowledgeView";
import { SettingsView } from "./views/SettingsView";
import { AnalysisView } from "./views/AnalysisView";
import { SkillsView } from "./views/SkillsView";
import { StoreProvider, useStore } from "./lib/store";
import { cx } from "./components/ui";

type Tab = "acquire" | "knowledge" | "analysis" | "skills" | "settings";

function Shell() {
  const [tab, setTab] = useState<Tab>("acquire");
  const [map, setMap] = useState<MapHandle | null>(null);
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

  return (
    <div className="flex h-full flex-col">
      <Topbar />
      <div className="flex min-h-0 flex-1">
        <nav className="flex w-14 flex-col items-center gap-1 border-e border-neutral-800 bg-neutral-900/60 py-3">
          {(
            [
              ["acquire", "Acquire"],
              ["knowledge", "Knowledge"],
              ["analysis", "Analysis"],
              ["skills", "Skills"],
              ["settings", "Settings"],
            ] as [Tab, string][]
          ).map(([key, label]) => (
            <button
              key={key}
              onClick={() => setTab(key)}
              className={cx(
                "w-12 rounded-md py-1.5 text-[10px] leading-tight",
                tab === key
                  ? "bg-emerald-800/60 text-emerald-300"
                  : "text-neutral-400 hover:bg-neutral-800",
              )}
            >
              {label}
            </button>
          ))}
        </nav>

        <div className="w-80 shrink-0 overflow-y-auto border-e border-neutral-800 bg-neutral-900/30">
          {tab === "acquire" && <AcquireView map={map} />}
          {tab === "knowledge" && <KnowledgeView />}
          {tab === "analysis" && <AnalysisView />}
          {tab === "skills" && <SkillsView />}
          {tab === "settings" && <SettingsView />}
        </div>

        <main className="relative min-w-0 flex-1">
          <MapCanvas onMapReady={setMap} onMapClick={onMapClick} />
        </main>

        <ChatRail map={map} />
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

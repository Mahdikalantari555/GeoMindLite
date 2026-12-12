import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useReducer,
  type ReactNode,
} from "react";
import { api } from "./api";
import type { Health, Roi, SceneRecord } from "./types";

export interface LayerState {
  sceneRowId: string;
  label: string;
  bands: string;
}

interface State {
  health: Health | null;
  rois: Roi[];
  scenes: SceneRecord[];
  layers: LayerState[];
  visibleLayerIds: string[];
  layerRevision: number;
  drawPoints: [number, number][] | null; // drawing mode: collected lon/lat
  chatBusy: boolean;
  conversations: { id: string; title: string | null }[];
  activeConversationId: string | null;
}

type Action =
  | { type: "health"; health: Health }
  | { type: "rois"; rois: Roi[] }
  | { type: "scenes"; scenes: SceneRecord[] }
  | { type: "toggle-layer"; sceneRowId: string; label: string; bands: string }
  | { type: "set-layer-visible"; layerId: string; visible: boolean }
  | { type: "reorder-visible-layers"; ids: string[] }
  | { type: "remove-visible-layer"; layerId: string }
  | { type: "layer-style-updated" }
  | { type: "draw-start" }
  | { type: "draw-point"; point: [number, number] }
  | { type: "draw-cancel" }
  | { type: "chat-busy"; busy: boolean }
  | { type: "conversations"; conversations: { id: string; title: string | null }[] }
  | { type: "active-conversation"; id: string };

const initial: State = {
  health: null,
  rois: [],
  scenes: [],
  layers: [],
  visibleLayerIds: [],
  layerRevision: 0,
  drawPoints: null,
  chatBusy: false,
  conversations: [],
  activeConversationId: null,
};

function reducer(state: State, action: Action): State {
  switch (action.type) {
    case "health":
      return { ...state, health: action.health };
    case "rois":
      return { ...state, rois: action.rois };
    case "scenes":
      return { ...state, scenes: action.scenes };
    case "toggle-layer": {
      const exists = state.layers.some((l) => l.sceneRowId === action.sceneRowId);
      return {
        ...state,
        layers: exists
          ? state.layers.filter((l) => l.sceneRowId !== action.sceneRowId)
          : [...state.layers, { sceneRowId: action.sceneRowId, label: action.label, bands: action.bands }],
      };
    }
    case "set-layer-visible":
      return {
        ...state,
        visibleLayerIds: action.visible
          ? [...state.visibleLayerIds.filter((id) => id !== action.layerId), action.layerId]
          : state.visibleLayerIds.filter((id) => id !== action.layerId),
      };
    case "reorder-visible-layers":
      return { ...state, visibleLayerIds: action.ids };
    case "remove-visible-layer":
      return { ...state, visibleLayerIds: state.visibleLayerIds.filter((id) => id !== action.layerId) };
    case "layer-style-updated":
      return { ...state, layerRevision: state.layerRevision + 1 };
    case "draw-start":
      return { ...state, drawPoints: [] };
    case "draw-point":
      return {
        ...state,
        drawPoints: [...(state.drawPoints ?? []), action.point],
      };
    case "draw-cancel":
      return { ...state, drawPoints: null };
    case "chat-busy":
      return { ...state, chatBusy: action.busy };
    case "conversations":
      return { ...state, conversations: action.conversations };
    case "active-conversation":
      return { ...state, activeConversationId: action.id };
  }
}

interface StoreValue {
  state: State;
  dispatch: React.Dispatch<Action>;
  refresh: () => Promise<void>;
}

const StoreContext = createContext<StoreValue | null>(null);

export function StoreProvider({ children }: { children: ReactNode }) {
  const [state, dispatch] = useReducer(reducer, initial);

  const refresh = useMemo(
    () => async () => {
      try {
        const health = await api.health();
        dispatch({ type: "health", health });
        if (health.project?.configured ?? health.workspace.configured) {
          const [rois, scenes] = await Promise.all([api.listRois(), api.listScenes()]);
          dispatch({ type: "rois", rois });
          dispatch({ type: "scenes", scenes });
        }
      } catch {
        /* gateway offline — health stays null, topbar shows it */
      }
    },
    [],
  );

  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), 15000);
    return () => clearInterval(timer);
  }, [refresh]);

  const value = useMemo(() => ({ state, dispatch, refresh }), [state, refresh]);
  return <StoreContext.Provider value={value}>{children}</StoreContext.Provider>;
}

export function useStore(): StoreValue {
  const value = useContext(StoreContext);
  if (!value) throw new Error("useStore outside StoreProvider");
  return value;
}

import maplibregl from "maplibre-gl";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { mapRequest } from "../lib/runtime";
import { useStore } from "../lib/store";

export interface MapHandle {
  fitBounds: (bounds: [number, number, number, number]) => void;
  getMap: () => maplibregl.Map | null;
}

export function MapCanvas(props: {
  onMapReady?: (handle: MapHandle) => void;
  onMapClick?: (lngLat: { lng: number; lat: number }) => void;
}) {
  const { state, dispatch } = useStore();
  const [mapLoaded, setMapLoaded] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const handleRef = useRef<MapHandle>({
    fitBounds: (bounds) => {
      mapRef.current?.fitBounds(
        [
          [bounds[0], bounds[1]],
          [bounds[2], bounds[3]],
        ],
        { padding: 60, duration: 800 },
      );
    },
    getMap: () => mapRef.current,
  });
  const clickRef = useRef(props.onMapClick);
  clickRef.current = props.onMapClick;

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = new maplibregl.Map({
      container: containerRef.current,
      transformRequest: (url) => mapRequest(url),
      style: {
        version: 8,
        sources: {
          basemap: {
            type: "raster",
            tiles: [api.basemapTileUrl()],
            tileSize: 256,
            attribution: "OpenTopoMap (via gateway)",
          },
        },
        layers: [
          { id: "basemap", type: "raster", source: "basemap" },
        ],
      },
      center: [48.05, 30.2],
      zoom: 8,
    });
    mapRef.current = map;
    map.on("load", () => {
      map.addSource("rois", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "roi-fill",
        type: "fill",
        source: "rois",
        paint: { "fill-color": "#10b981", "fill-opacity": 0.15 },
      });
      map.addLayer({
        id: "roi-line",
        type: "line",
        source: "rois",
        paint: { "line-color": "#10b981", "line-width": 2 },
      });
      map.addSource("draw", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "draw-line",
        type: "line",
        source: "draw",
        paint: { "line-color": "#f59e0b", "line-width": 2, "line-dasharray": [2, 2] },
      });
      setMapLoaded(true);
      props.onMapReady?.(handleRef.current);
    });
    map.on("click", (event) => {
      clickRef.current?.({ lng: event.lngLat.lng, lat: event.lngLat.lat });
    });
    return () => {
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ROI polygons
  useEffect(() => {
    const map = mapRef.current;
    const source = map?.getSource("rois") as maplibregl.GeoJSONSource | undefined;
    if (!source) return;
    const features = state.rois.map((roi) => ({
      type: "Feature" as const,
      geometry: roi.geometry,
      properties: { name: roi.name },
    }));
    source.setData({ type: "FeatureCollection", features });
  }, [state.rois]);

  // draw-in-progress polygon
  useEffect(() => {
    const map = mapRef.current;
    const source = map?.getSource("draw") as maplibregl.GeoJSONSource | undefined;
    if (!source) return;
    const points = state.drawPoints ?? [];
    const features =
      points.length >= 1
        ? [
            {
              type: "Feature" as const,
              geometry: {
                type: "LineString" as const,
                coordinates:
                  points.length >= 3
                    ? [...points, points[0]]
                    : points,
              },
              properties: {},
            },
          ]
        : [];
    source.setData({ type: "FeatureCollection", features });
  }, [state.drawPoints]);

  // scene tile layers
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    const wanted = new Set(state.layers.map((l) => l.sceneRowId));
    for (const layer of state.layers) {
      const sourceId = `scene-${layer.sceneRowId}`;
      const layerId = `scene-layer-${layer.sceneRowId}`;
      if (!map.getSource(sourceId)) {
        map.addSource(sourceId, {
          type: "raster",
          tiles: [api.sceneTileUrl(layer.sceneRowId, layer.bands)],
          tileSize: 256,
        });
        map.addLayer({ id: layerId, type: "raster", source: sourceId, paint: { "raster-opacity": 0.85 } });
      }
    }
    for (const id of map.getStyle().layers?.map((l) => l.id) ?? []) {
      if (id.startsWith("scene-layer-")) {
        const rowId = id.replace("scene-layer-", "");
        if (!wanted.has(rowId)) {
          map.removeLayer(id);
          map.removeSource(`scene-${rowId}`);
        }
      }
    }
  }, [state.layers]);

  // Persistent registered raster layers managed by the Layer Manager.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapLoaded) return;
    for (const layer of map.getStyle().layers ?? []) {
      if (layer.id.startsWith("managed-layer-")) map.removeLayer(layer.id);
    }
    for (const sourceId of Object.keys(map.getStyle().sources)) {
      if (sourceId.startsWith("managed-layer-") && map.getSource(sourceId)) {
        map.removeSource(sourceId);
      }
    }
    for (const layerId of state.visibleLayerIds) {
      const sourceId = `managed-layer-${layerId}`;
      map.addSource(sourceId, {
        type: "raster",
        tiles: [api.layerTileUrl(layerId)],
        tileSize: 256,
      });
      map.addLayer({
        id: sourceId,
        type: "raster",
        source: sourceId,
        paint: { "raster-opacity": 1 },
      });
    }
  }, [state.visibleLayerIds, state.layerRevision, mapLoaded]);

  return (
    <div className="relative h-full w-full">
      <div ref={containerRef} className="h-full w-full" />
      {state.drawPoints !== null && (
        <div className="absolute bottom-4 left-1/2 -translate-x-1/2 rounded-md bg-neutral-900/90 px-3 py-2 text-xs text-amber-300">
          drawing: click vertices ({state.drawPoints.length}) ·
          <button
            className="ms-2 underline"
            onClick={() => dispatch({ type: "draw-cancel" })}
          >
            cancel
          </button>
        </div>
      )}
    </div>
  );
}

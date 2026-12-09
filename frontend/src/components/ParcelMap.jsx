import "maplibre-gl/dist/maplibre-gl.css";

import { Map as MapLibreMap, NavigationControl, ScaleControl } from "maplibre-gl";
import { useCallback, useEffect, useRef, useState } from "react";

import { imageryStyle, MAX_ZOOM } from "../basemap";
import { MAP_ATTRIBUTION } from "../report/text";

const STYLE = imageryStyle(MAP_ATTRIBUTION);

const RING_LAYERS = ["ring-fill", "ring-line"];
const AQUIFER_LAYERS = ["aquifer-fill", "aquifer-line"];
export const AQUIFER_COLOR = "#4fc3f7";

// [west, south, east, north] of a Polygon, a MultiPolygon, or a FeatureCollection of them.
function boundsOf(shape) {
  const rings =
    shape.type === "FeatureCollection"
      ? shape.features.flatMap((f) => polygonsOf(f.geometry).flat(1))
      : polygonsOf(shape).flat(1);
  const points = rings.flat(1);
  const lons = points.map((p) => p[0]);
  const lats = points.map((p) => p[1]);
  return [Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)];
}

function polygonsOf(geometry) {
  return geometry.type === "MultiPolygon" ? geometry.coordinates : [geometry.coordinates];
}

// Show or hide a pair of layers once they exist, and frame what is shown.
function useToggle(mapRef, layers, on, data, frame) {
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !data) return;
    const apply = () => {
      for (const id of layers) map.setLayoutProperty(id, "visibility", on ? "visible" : "none");
      frame(map, on);
    };
    if (map.getLayer(layers[0])) apply();
    else map.once("idle", apply);
  }, [mapRef, layers, on, data, frame]);
}

// Satellite basemap with the parcel outline and, inside the pilot area, the 50 m-2 km neighbor
// ring (FR-11); near the aquifers where ANA bans new wells, their outlines (FR-10). Both can be
// shown and hidden. Re-created for each parcel (the parent sets `key`). `mapRef`, if given,
// receives the map, so the PDF can take a picture of it (FR-19).
export default function ParcelMap({ geometry, bounds, ring, aquifers, mapRef: outside }) {
  const container = useRef(null);
  const mapRef = useRef(null);
  const [showRing, setShowRing] = useState(false);
  const [showAquifers, setShowAquifers] = useState(false);

  useEffect(() => {
    const map = new MapLibreMap({
      container: container.current,
      style: STYLE,
      bounds,
      fitBoundsOptions: { padding: 60, maxZoom: 17 },
      maxZoom: MAX_ZOOM,
      // Keep the last frame readable, for the PDF's picture of the map.
      canvasContextAttributes: { preserveDrawingBuffer: true },
    });
    map.addControl(new NavigationControl({ showCompass: false }), "top-right");
    map.addControl(new ScaleControl({ unit: "metric" }), "bottom-left");
    map.on("load", () => {
      map.addSource("parcel", { type: "geojson", data: { type: "Feature", properties: {}, geometry } });
      if (ring) {
        map.addSource("ring", { type: "geojson", data: { type: "Feature", properties: {}, geometry: ring } });
        map.addLayer({
          id: "ring-fill",
          type: "fill",
          source: "ring",
          layout: { visibility: "none" },
          paint: { "fill-color": "#ffffff", "fill-opacity": 0.1 },
        });
        map.addLayer({
          id: "ring-line",
          type: "line",
          source: "ring",
          layout: { visibility: "none" },
          paint: { "line-color": "#ffffff", "line-width": 1.5, "line-dasharray": [3, 2] },
        });
      }
      if (aquifers) {
        map.addSource("aquifers", { type: "geojson", data: aquifers });
        map.addLayer({
          id: "aquifer-fill",
          type: "fill",
          source: "aquifers",
          layout: { visibility: "none" },
          paint: { "fill-color": AQUIFER_COLOR, "fill-opacity": 0.16 },
        });
        map.addLayer({
          id: "aquifer-line",
          type: "line",
          source: "aquifers",
          layout: { visibility: "none" },
          paint: { "line-color": AQUIFER_COLOR, "line-width": 2, "line-dasharray": [4, 2] },
        });
      }
      map.addLayer({
        id: "parcel-fill",
        type: "fill",
        source: "parcel",
        paint: { "fill-color": "#ffffff", "fill-opacity": 0.12 },
      });
      map.addLayer({
        id: "parcel-line",
        type: "line",
        source: "parcel",
        paint: { "line-color": "#ffd23f", "line-width": 2.5 },
      });
    });
    mapRef.current = map;
    if (outside) outside.current = map;
    return () => {
      if (outside) outside.current = null;
      map.remove();
    };
  }, [geometry, bounds, ring, aquifers, outside]);

  // Frame the ring or the aquifers when they are shown, and the parcel again when hidden.
  const frameRing = useCallback(
    (map, on) =>
      map.fitBounds(on ? boundsOf(ring) : bounds, on ? { padding: 30 } : { padding: 60, maxZoom: 17 }),
    [ring, bounds],
  );
  const frameAquifers = useCallback(
    (map, on) =>
      map.fitBounds(on ? boundsOf(aquifers) : bounds, on ? { padding: 30 } : { padding: 60, maxZoom: 17 }),
    [aquifers, bounds],
  );
  useToggle(mapRef, RING_LAYERS, showRing, ring, frameRing);
  useToggle(mapRef, AQUIFER_LAYERS, showAquifers, aquifers, frameAquifers);

  return (
    <div className="map-wrap">
      <div ref={container} className="map" aria-label="Map of the parcel on satellite imagery" />
      {(ring || aquifers) && (
        <div className="map-toggles">
          {ring && (
            <label className="map-toggle">
              <input type="checkbox" checked={showRing} onChange={(e) => setShowRing(e.target.checked)} />
              Neighbor ring (50 m–2 km)
            </label>
          )}
          {aquifers && (
            <label className="map-toggle">
              <input
                type="checkbox"
                checked={showAquifers}
                onChange={(e) => setShowAquifers(e.target.checked)}
              />
              <span className="swatch-line" style={{ borderColor: AQUIFER_COLOR }} />
              Aquifers under the well ban
            </label>
          )}
        </div>
      )}
    </div>
  );
}

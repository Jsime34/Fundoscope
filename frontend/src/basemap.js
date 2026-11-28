import { setWorkerUrl } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";

// MapLibre 6 loads its worker from a separate file; Vite's dependency pre-bundling would
// lose it, so point MapLibre at the file explicitly (works in dev and in the build).
setWorkerUrl(workerUrl);

// Esri World Imagery, the basemap of the parcel map (FR-11) and the valley map (FR-15).
// Its deepest real imagery is zoom 17 over the Pampa de Majes, Ica, and La Libertad (checked
// on 2026-11-28; Piura has 18). Deeper tiles come back as grey "Map data not yet available"
// pictures, so the tiles stop at 17 and MapLibre enlarges them when the map zooms in further.
const IMAGERY_MAX_ZOOM = 17;

// How far the maps zoom in. A 256 px tile of zoom 17 is drawn at zoom 16; at 18 it is drawn
// four times larger, which is as far as it is still worth looking.
export const MAX_ZOOM = 18;

export function imageryStyle(attribution) {
  return {
    version: 8,
    sources: {
      imagery: {
        type: "raster",
        tiles: [
          "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        ],
        tileSize: 256,
        maxzoom: IMAGERY_MAX_ZOOM,
        attribution,
      },
    },
    layers: [{ id: "imagery", type: "raster", source: "imagery" }],
  };
}

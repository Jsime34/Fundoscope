"""Build `src/fundoscope/analysis/aquifers.geojson`, the aquifers under ANA's well ban (FR-10).

    uv run python scripts/build_aquifers.py path/to/Acuifero.shp

R.J. N° 330-2011-ANA (art. 2) bans new wells in three aquifers: the Ica valley, the Pampa de
Villacurí, and the Pampa de Lanchas ("Paracas and part of Humay, San Andrés, and Túpac Amaru,
on the left bank of the Pisco river"). It names districts, not coordinates. ANA's own map of
the ban (the AcuiferosVeda layer on geosnirh.ana.gob.pe) refuses connections from outside
Peru, so the outlines come from ANA's aquifer map instead (Acuifero.shp, ArcGIS 10.1, 2014;
the copy distributed by GEO GPS Perú):

- Ica and Villacurí: ANA's "Ica" and "Villacuri" polygons, unchanged.
- Lanchas: ANA's map has no Lanchas polygon; the Pampa de Lanchas lies inside its "Pisco"
  polygon. Lanchas is the part of "Pisco" on the left (south-east) bank of the Pisco river,
  as the resolution describes it. The river is OpenStreetMap's (fetched from Overpass).

ANA's aquifer outlines are coarse (some edges are straight study-area cuts, and Villacurí
overlaps both neighbors), so every outline is labeled approximate.
"""

import argparse
import json
from pathlib import Path

import geopandas as gpd
import requests
from shapely import set_precision
from shapely.geometry import LineString, Polygon, mapping
from shapely.ops import linemerge

OUT = Path(__file__).resolve().parents[1] / "src" / "fundoscope" / "analysis" / "aquifers.geojson"

OVERPASS = "https://overpass-api.de/api/interpreter"
# The Pisco river from the Andes foothills to the sea: three named ways and two unnamed ones
# between Humay and Independencia.
RIVER_WAYS = (222591510, 140248612, 140248629, 140248740, 140248704)

ANA_SOURCE = "ANA aquifer map (Acuifero.shp, 2014; copy distributed by GEO GPS Perú)"
LANCHAS_SOURCE = (
    "ANA aquifer map (Acuifero.shp, 2014): its 'Pisco' aquifer on the left bank of the Pisco "
    "river (R.J. N° 330-2011-ANA, art. 2c). River © OpenStreetMap contributors (ODbL)."
)
AQUIFERS = (
    ("Ica", "Acuífero del valle de Ica", "Ica"),
    ("Villacurí", "Acuífero de la pampa de Villacurí", "Villacuri"),
)
DECIMALS = 6  # about 0.1 m


def pisco_river() -> LineString:
    """The Pisco river, upstream end first, from OpenStreetMap."""
    ids = ",".join(str(way) for way in RIVER_WAYS)
    query = f"[out:json][timeout:60];way(id:{ids});out geom;"
    response = requests.post(
        OVERPASS, data={"data": query}, headers={"User-Agent": "fundoscope"}, timeout=120
    )
    response.raise_for_status()
    ways = response.json()["elements"]
    if len(ways) != len(RIVER_WAYS):
        raise RuntimeError(f"Expected {len(RIVER_WAYS)} river ways, got {len(ways)}.")
    lines = [LineString([(p["lon"], p["lat"]) for p in way["geometry"]]) for way in ways]
    river = linemerge(lines)
    if river.geom_type != "LineString":
        raise RuntimeError("The river ways don't join into one line.")
    # Upstream (north-east, in the Andes) first.
    start, end = river.coords[0], river.coords[-1]
    return river if start[0] > end[0] else LineString(river.coords[::-1])


def left_bank(river: LineString) -> Polygon:
    """Everything south-east of the river: its left bank, looking downstream (to the sea)."""
    *_, (mouth_x, mouth_y) = river.coords
    upstream_x, upstream_y = river.coords[0]
    return Polygon(
        [
            *river.coords,
            (mouth_x - 0.2, mouth_y),  # out to sea, so the cut crosses the coast
            (mouth_x - 0.2, -15.0),
            (upstream_x + 0.2, -15.0),
            (upstream_x + 0.2, upstream_y),
        ]
    )


def rounded(geometry):
    """The geometry with coordinates rounded to `DECIMALS`, still valid."""
    return set_precision(geometry, 10**-DECIMALS)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("shapefile", type=Path, help="ANA's Acuifero.shp")
    args = parser.parse_args()

    ana = gpd.read_file(args.shapefile).to_crs(4326).set_index("NOMBRE")
    features = []
    for name, full_name, ana_name in AQUIFERS:
        features.append((name, full_name, ana.geometry[ana_name], ANA_SOURCE))
    lanchas = ana.geometry["Pisco"].intersection(left_bank(pisco_river()))
    features.append(("Lanchas", "Acuífero de la pampa de Lanchas", lanchas, LANCHAS_SOURCE))

    collection = {
        "type": "FeatureCollection",
        "name": "aquifers under ANA's well ban (R.J. N° 330-2011-ANA)",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "name": name,
                    "full_name": full_name,
                    "approximate": True,
                    "source": source,
                },
                "geometry": mapping(rounded(geometry)),
            }
            for name, full_name, geometry, source in features
        ],
    }
    OUT.write_text(json.dumps(collection, ensure_ascii=False), encoding="utf-8")
    areas = gpd.GeoSeries([f[2] for f in features], crs=4326).to_crs(32718).area / 1e6
    for (name, *_), km2 in zip(features, areas, strict=True):
        print(f"{name}: {km2:,.1f} km²")
    print(f"Saved {OUT} ({OUT.stat().st_size / 1024:,.0f} KB).")


if __name__ == "__main__":
    main()

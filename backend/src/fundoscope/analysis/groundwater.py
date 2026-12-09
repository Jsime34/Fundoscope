"""Groundwater restrictions: is the parcel over an aquifer where ANA bans new wells (FR-10)?

R.J. N° 330-2011-ANA ratified the ban ("veda") in the Ica, Villacurí, and Lanchas aquifers:
no new wells, no works to extract more groundwater, and no new groundwater rights.
R.J. N° 0076-2025-ANA changed its rules for replacement wells. The outlines are in
`aquifers.geojson`, built by `scripts/build_aquifers.py` (which explains where they come
from); all of them are approximate.

The share of the parcel inside each aquifer is measured in the parcel's UTM zone, like its
area. Villacurí's outline overlaps both neighbors, so a parcel can be over two aquifers;
`in_ban_zone` is the share inside any of them.
"""

import json
from dataclasses import dataclass
from functools import cache, cached_property
from pathlib import Path

from pyproj import Transformer
from shapely import make_valid
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform, unary_union

AQUIFERS_FILE = Path(__file__).with_name("aquifers.geojson")
RESOLUTIONS = ("R.J. N° 330-2011-ANA", "R.J. N° 0076-2025-ANA")
MIN_SHARE = 0.001  # less than 0.1 % of the parcel is an edge effect of approximate outlines
NEARBY_M = 10_000.0  # outlines this close to the parcel are drawn on its map
DISPLAY_TOLERANCE_DEG = 0.0001  # about 11 m: outlines on the map are simplified this much


@dataclass(frozen=True)
class Aquifer:
    """One aquifer under the ban.

    Attributes:
        name: "Ica", "Villacurí", or "Lanchas".
        full_name: as ANA names it, e.g. "Acuífero del valle de Ica".
        approximate: the outline is not ANA's official map of the ban.
        source: where the outline comes from.
        geometry: the outline, WGS84 lon/lat.
    """

    name: str
    full_name: str
    approximate: bool
    source: str
    geometry: BaseGeometry

    @cached_property
    def outline(self) -> BaseGeometry:
        """The outline simplified for the map (about 11 m)."""
        return self.geometry.simplify(DISPLAY_TOLERANCE_DEG, preserve_topology=True)


@dataclass(frozen=True)
class AquiferShare:
    """How much of the parcel lies over one aquifer (0..1 of its area)."""

    aquifer: Aquifer
    share: float


@dataclass(frozen=True)
class GroundwaterCheck:
    """The groundwater check of one parcel.

    Attributes:
        shares: the aquifers the parcel is over, largest share first.
        in_ban_zone: the share of the parcel over any of them (0..1).
        nearby: the aquifers within `NEARBY_M` of the parcel, to draw on its map.
    """

    shares: list[AquiferShare]
    in_ban_zone: float
    nearby: list[Aquifer]

    @property
    def resolutions(self) -> tuple[str, ...]:
        """The resolutions that apply: none when the parcel is outside every aquifer."""
        return RESOLUTIONS if self.shares else ()


@cache
def load_aquifers(path: Path = AQUIFERS_FILE) -> tuple[Aquifer, ...]:
    """The aquifers under the ban, read once."""
    collection = json.loads(path.read_text(encoding="utf-8"))
    return tuple(
        Aquifer(
            name=feature["properties"]["name"],
            full_name=feature["properties"]["full_name"],
            approximate=bool(feature["properties"]["approximate"]),
            source=feature["properties"]["source"],
            geometry=make_valid(shape(feature["geometry"])),
        )
        for feature in collection["features"]
    )


def groundwater_check(
    parcel: BaseGeometry, utm_epsg: int, aquifers: tuple[Aquifer, ...] | None = None
) -> GroundwaterCheck:
    """Check a parcel (WGS84 lon/lat) against the aquifers under the ban.

    Areas are measured in `utm_epsg`, the parcel's UTM zone. `aquifers` defaults to the
    shipped outlines.
    """
    aquifers = load_aquifers() if aquifers is None else aquifers
    to_utm = Transformer.from_crs(4326, utm_epsg, always_xy=True).transform
    parcel_utm = transform(to_utm, parcel)
    area = parcel_utm.area
    search = parcel_utm.buffer(NEARBY_M)

    shares, nearby, inside = [], [], []
    for aquifer in aquifers:
        if not _maybe_near(parcel, aquifer.geometry):
            continue
        aquifer_utm = transform(to_utm, aquifer.geometry)
        if not aquifer_utm.intersects(search):
            continue
        nearby.append(aquifer)
        overlap = parcel_utm.intersection(aquifer_utm)
        share = overlap.area / area
        if share >= MIN_SHARE:
            shares.append(AquiferShare(aquifer, share))
            inside.append(overlap)

    shares.sort(key=lambda s: s.share, reverse=True)
    in_ban_zone = unary_union(inside).area / area if inside else 0.0
    return GroundwaterCheck(shares=shares, in_ban_zone=in_ban_zone, nearby=nearby)


def _maybe_near(parcel: BaseGeometry, aquifer: BaseGeometry) -> bool:
    """A cheap test in degrees before projecting: within about 0.2° (over 20 km)."""
    west, south, east, north = parcel.bounds
    a_west, a_south, a_east, a_north = aquifer.bounds
    margin = 0.2
    return not (
        east < a_west - margin
        or west > a_east + margin
        or north < a_south - margin
        or south > a_north + margin
    )

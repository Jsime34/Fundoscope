"""The groundwater check (FR-10): shares of synthetic parcels over synthetic aquifers."""

import pytest
from pyproj import Transformer
from shapely.geometry import box
from shapely.ops import transform

from fundoscope.analysis.groundwater import (
    MIN_SHARE,
    RESOLUTIONS,
    Aquifer,
    groundwater_check,
    load_aquifers,
)

EPSG = 32718  # UTM 18S, like Ica
ORIGIN = (400_000.0, 8_440_000.0)  # near Ica, in UTM 18S meters
_from_utm = Transformer.from_crs(EPSG, 4326, always_xy=True).transform


def utm_box(west: float, south: float, east: float, north: float):
    """A box given in meters from `ORIGIN`, returned in WGS84 lon/lat."""
    x, y = ORIGIN
    return transform(_from_utm, box(x + west, y + south, x + east, y + north))


def aquifer(name: str, outline) -> Aquifer:
    return Aquifer(name, f"Acuífero {name}", True, "test", outline)


# A 10 km square aquifer, and a second one overlapping its east half.
SQUARE = aquifer("Square", utm_box(0, 0, 10_000, 10_000))
EAST = aquifer("East", utm_box(5_000, 0, 15_000, 10_000))


def test_a_parcel_inside_is_wholly_in_the_aquifer():
    check = groundwater_check(utm_box(1_000, 1_000, 1_300, 1_300), EPSG, (SQUARE,))

    assert [s.aquifer.name for s in check.shares] == ["Square"]
    assert check.shares[0].share == pytest.approx(1.0)
    assert check.in_ban_zone == pytest.approx(1.0)
    assert check.resolutions == RESOLUTIONS


def test_a_parcel_across_the_edge_is_partly_in():
    # 300 m wide, 75 m of it inside the aquifer: a quarter.
    check = groundwater_check(utm_box(-225, 1_000, 75, 1_300), EPSG, (SQUARE,))

    assert check.shares[0].share == pytest.approx(0.25, abs=1e-6)
    assert check.in_ban_zone == pytest.approx(0.25, abs=1e-6)


def test_a_parcel_outside_but_near_has_no_share_and_the_outline_to_draw():
    check = groundwater_check(utm_box(-2_000, 1_000, -1_700, 1_300), EPSG, (SQUARE,))

    assert check.shares == [] and check.in_ban_zone == 0.0
    assert check.resolutions == ()
    assert [a.name for a in check.nearby] == ["Square"]


def test_a_parcel_far_away_has_nothing_to_draw():
    check = groundwater_check(utm_box(-30_000, 1_000, -29_700, 1_300), EPSG, (SQUARE,))

    assert check.shares == [] and check.nearby == []


def test_a_parcel_over_two_overlapping_aquifers_lists_both_and_counts_the_union_once():
    # From x = 4,000 to 6,000: all of it in Square's, half of it in East's.
    check = groundwater_check(utm_box(4_000, 1_000, 6_000, 1_300), EPSG, (SQUARE, EAST))

    assert [(s.aquifer.name, round(s.share, 6)) for s in check.shares] == [
        ("Square", 1.0),
        ("East", 0.5),
    ]
    assert check.in_ban_zone == pytest.approx(1.0)


def test_shares_are_largest_first():
    # From x = 9,000 to 11,000: half in Square's, all in East's.
    check = groundwater_check(utm_box(9_000, 1_000, 11_000, 1_300), EPSG, (SQUARE, EAST))

    assert [s.aquifer.name for s in check.shares] == ["East", "Square"]


def test_a_sliver_below_the_minimum_share_is_ignored():
    # 300 m wide, 0.15 m inside: 0.05 % of the parcel.
    check = groundwater_check(utm_box(-299.85, 1_000, 0.15, 1_300), EPSG, (SQUARE,))

    assert 0.15 / 300 < MIN_SHARE
    assert check.shares == [] and [a.name for a in check.nearby] == ["Square"]


def test_the_shipped_outlines_are_the_three_aquifers_all_approximate():
    aquifers = load_aquifers()

    assert [a.name for a in aquifers] == ["Ica", "Villacurí", "Lanchas"]
    assert all(a.approximate and a.geometry.is_valid for a in aquifers)
    assert all(a.outline.is_valid for a in aquifers)


def test_a_parcel_in_ica_is_over_the_ica_aquifer():
    # Farmland east of Ica city (public area).
    ica = box(-75.700, -14.080, -75.697, -14.077)

    check = groundwater_check(ica, EPSG)

    assert [s.aquifer.name for s in check.shares] == ["Ica"]
    assert check.shares[0].share == pytest.approx(1.0)


def test_a_parcel_in_majes_is_over_none():
    # The Pampa de Majes (Arequipa), 400 km from the aquifers under the ban.
    majes = box(-72.200, -16.350, -72.197, -16.347)

    check = groundwater_check(majes, 32719)

    assert check.shares == [] and check.nearby == [] and check.resolutions == ()

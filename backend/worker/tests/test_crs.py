"""The projected CRS (EPSG:6673) must give areas close to true (geodesic) areas.

This is the Kobe area-error test the coordinator asked to keep
(docs/WORKER_DESIGN_PROPOSAL.md, section 7.1).
"""

import pytest
import shapely
from pyproj import CRS, Geod
from shapely.geometry import box

from territory import Projector
from validation import KOBE_BOUNDS, KOBE_CRS

GEOD = Geod(ellps="WGS84")
MAX_RELATIVE_ERROR = 0.0005  # 0.05 %. UTM zone 53N is about 0.08 % here and fails.


def geodesic_area(geometry) -> float:
    return abs(GEOD.geometry_area_perimeter(geometry)[0])


def projected_area(geometry) -> float:
    return Projector(KOBE_CRS).to_metres(geometry).area


def square(lon: float, lat: float, side_deg: float):
    return box(lon, lat, lon + side_deg, lat + side_deg)


min_lon, min_lat, max_lon, max_lat = KOBE_BOUNDS
POINTS = [
    (min_lon, min_lat),
    (max_lon - 0.1, min_lat),
    (min_lon, max_lat - 0.1),
    (max_lon - 0.1, max_lat - 0.1),
    (135.19, 34.69),  # the centre used by the tests
]


@pytest.mark.parametrize("side_deg", [0.001, 0.01, 0.1])
@pytest.mark.parametrize(("lon", "lat"), POINTS)
def test_projected_area_matches_geodesic_area_in_the_supported_area(lon, lat, side_deg):
    shape = square(lon, lat, side_deg)
    error = abs(projected_area(shape) - geodesic_area(shape)) / geodesic_area(shape)
    assert error < MAX_RELATIVE_ERROR


def test_the_crs_is_the_documented_one():
    crs = CRS.from_user_input(KOBE_CRS)
    assert crs.to_epsg() == 6673
    assert "Japan Plane Rectangular CS V" in crs.name
    assert crs.axis_info[0].unit_name == "metre"
    assert crs.is_projected


def test_the_supported_area_lies_inside_the_area_of_use_of_the_crs():
    use = CRS.from_user_input(KOBE_CRS).area_of_use
    assert use is not None
    assert use.west <= min_lon and use.east >= max_lon
    assert use.south <= min_lat and use.north >= max_lat


def test_a_known_size_is_reproduced():
    # 0.001 degrees of latitude is about 111 m, and longitude shrinks with latitude.
    shape = square(135.19, 34.69, 0.001)
    assert shapely.is_valid(shape)
    assert projected_area(shape) == pytest.approx(geodesic_area(shape), rel=0.0005)

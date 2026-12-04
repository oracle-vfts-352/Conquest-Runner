"""Tests for the geometry core. They need no AWS and no network."""

import random

import pytest
import shapely
from shapely.geometry import MultiPolygon, Polygon, box

import territory
from territory import (
    GeometryConfig,
    GeometryError,
    Projector,
    apply_capture,
    clean_area,
    find_overlaps,
    merge_changes,
    route_to_polygon,
)

TOKYO_CRS = "EPSG:32654"  # UTM zone 54N, used only by these tests
CONFIG = GeometryConfig(crs=TOKYO_CRS)


@pytest.fixture(scope="module")
def projector() -> Projector:
    return Projector(TOKYO_CRS)


def lon_lat_square(
    projector: Projector, size_m: float, dx: float = 0.0, dy: float = 0.0
):
    """Corner points (lon, lat) of a size_m square near Tokyo, offset in metres."""
    cx, cy = projector.to_metres(shapely.Point(139.70, 35.68)).coords[0]
    corners = [(0, 0), (size_m, 0), (size_m, size_m), (0, size_m)]
    points = []
    for ox, oy in corners:
        lon, lat = projector.to_wgs84(shapely.Point(cx + dx + ox, cy + dy + oy)).coords[
            0
        ]
        points.append((lon, lat))
    return points


# --- projection and route -> polygon --------------------------------------------


def test_projection_round_trip_is_stable_on_the_grid(projector):
    original = box(1000, 2000, 1100, 2100)
    wgs = projector.to_wgs84(original)
    back = clean_area(projector.to_metres(wgs), CONFIG)
    assert back.symmetric_difference(original).area == pytest.approx(0, abs=1e-6)


def test_route_square_has_expected_area(projector):
    polygon = route_to_polygon(lon_lat_square(projector, 100), projector, CONFIG)
    assert polygon.area == pytest.approx(10_000, rel=1e-3)
    assert polygon.is_valid


def test_route_that_repeats_first_point_at_end_is_accepted(projector):
    points = lon_lat_square(projector, 100)
    polygon = route_to_polygon([*points, points[0]], projector, CONFIG)
    assert polygon.area == pytest.approx(10_000, rel=1e-3)


def test_route_with_consecutive_duplicates_is_accepted(projector):
    points = lon_lat_square(projector, 100)
    doubled = [p for point in points for p in (point, point)]
    assert route_to_polygon(doubled, projector, CONFIG).is_valid


def test_route_crossing_itself_is_rejected_not_repaired(projector):
    a, b, c, d = lon_lat_square(projector, 100)
    with pytest.raises(GeometryError) as caught:
        route_to_polygon([a, c, b, d], projector, CONFIG)  # bow tie
    assert caught.value.code == territory.POLYGON_INVALID


def test_route_with_too_few_distinct_points_is_rejected(projector):
    a, b, _, _ = lon_lat_square(projector, 100)
    with pytest.raises(GeometryError) as caught:
        route_to_polygon([a, b, b, a], projector, CONFIG)
    assert caught.value.code == territory.POLYGON_TOO_FEW_POINTS


def test_route_in_a_straight_line_has_no_area(projector):
    a, b, _, _ = lon_lat_square(projector, 100)
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    with pytest.raises(GeometryError) as caught:
        route_to_polygon([a, mid, b], projector, CONFIG)
    assert caught.value.code in {territory.POLYGON_NO_AREA, territory.POLYGON_INVALID}


# --- applying a capture ---------------------------------------------------------


def test_capture_on_empty_world_gives_all_area_to_captor():
    outcome = apply_capture(box(0, 0, 100, 100), "a", {}, CONFIG)
    assert outcome.status == "SUCCEEDED"
    assert outcome.gained_area_m2 == pytest.approx(10_000)
    assert [c.owner_id for c in outcome.changes] == ["a"]
    assert outcome.changes[0].area_m2 == pytest.approx(10_000)


def test_overlap_transfers_land_from_victim_to_captor():
    world = {"b": box(0, 0, 100, 100)}
    outcome = apply_capture(box(50, 0, 150, 100), "a", world, CONFIG)
    by_owner = {c.owner_id: c for c in outcome.changes}
    assert by_owner["a"].area_m2 == pytest.approx(10_000)
    assert by_owner["b"].area_m2 == pytest.approx(5_000)
    assert by_owner["b"].area_change_m2 == pytest.approx(-5_000)
    assert outcome.gained_area_m2 == pytest.approx(10_000)
    assert find_overlaps(merge_changes(world, outcome.changes)) == []


def test_captor_overlapping_own_land_is_not_counted_twice():
    world = {"a": box(0, 0, 100, 100)}
    outcome = apply_capture(box(50, 0, 150, 100), "a", world, CONFIG)
    assert outcome.gained_area_m2 == pytest.approx(5_000)
    assert outcome.changes[0].area_m2 == pytest.approx(15_000)


def test_capture_inside_own_land_is_no_change():
    world = {"a": box(0, 0, 100, 100)}
    outcome = apply_capture(box(10, 10, 60, 60), "a", world, CONFIG)
    assert outcome.status == "NO_CHANGE"
    assert outcome.gained_area_m2 == 0
    assert outcome.changes == []


def test_same_capture_applied_twice_changes_nothing_the_second_time():
    capture = box(50, 0, 150, 100)
    world = {"b": box(0, 0, 100, 100)}
    first = apply_capture(capture, "a", world, CONFIG)
    after_first = merge_changes(world, first.changes)
    second = apply_capture(capture, "a", after_first, CONFIG)
    assert second.status == "NO_CHANGE"
    assert second.changes == []


def test_victim_fully_inside_capture_loses_everything():
    world = {"b": box(20, 20, 40, 40)}
    outcome = apply_capture(box(0, 0, 100, 100), "a", world, CONFIG)
    by_owner = {c.owner_id: c for c in outcome.changes}
    assert by_owner["b"].geometry.is_empty
    assert by_owner["b"].area_m2 == 0
    assert "b" not in merge_changes(world, outcome.changes)


def test_capture_inside_victim_leaves_a_hole():
    world = {"b": box(0, 0, 100, 100)}
    outcome = apply_capture(box(40, 40, 60, 60), "a", world, CONFIG)
    b = {c.owner_id: c for c in outcome.changes}["b"]
    assert b.area_m2 == pytest.approx(10_000 - 400)
    assert len(b.geometry.interiors) == 1
    assert b.geometry.is_valid


def test_capture_can_split_a_victim_into_two_pieces():
    world = {"b": box(0, 0, 100, 20)}
    outcome = apply_capture(box(40, -10, 60, 30), "a", world, CONFIG)
    b = {c.owner_id: c for c in outcome.changes}["b"]
    assert isinstance(b.geometry, MultiPolygon)
    assert len(b.geometry.geoms) == 2
    assert b.area_m2 == pytest.approx(2_000 - 400)


def test_capture_affecting_several_victims():
    world = {
        "b": box(0, 0, 50, 100),
        "c": box(50, 0, 100, 100),
        "d": box(500, 500, 600, 600),
    }
    outcome = apply_capture(box(25, 0, 75, 100), "a", world, CONFIG)
    owners = {c.owner_id for c in outcome.changes}
    assert owners == {"a", "b", "c"}  # d is untouched


def test_touching_edge_only_does_not_affect_neighbour():
    world = {"b": box(0, 0, 100, 100)}
    outcome = apply_capture(box(100, 0, 200, 100), "a", world, CONFIG)
    assert {c.owner_id for c in outcome.changes} == {"a"}


def test_too_many_victims_rejects_the_whole_capture():
    config = GeometryConfig(crs=TOKYO_CRS, max_victims=3)
    world = {f"v{i}": box(i * 10, 0, i * 10 + 10, 10) for i in range(4)}
    with pytest.raises(GeometryError) as caught:
        apply_capture(box(0, 0, 100, 10), "a", world, config)
    assert caught.value.code == territory.TOO_MANY_AFFECTED_TERRITORIES
    # the input is untouched
    assert set(world) == {"v0", "v1", "v2", "v3"}


def test_exactly_the_victim_cap_is_allowed():
    config = GeometryConfig(crs=TOKYO_CRS, max_victims=3)
    world = {f"v{i}": box(i * 10, 0, i * 10 + 10, 10) for i in range(3)}
    outcome = apply_capture(box(0, 0, 100, 10), "a", world, config)
    assert outcome.status == "SUCCEEDED"


def test_inputs_are_not_modified():
    world = {"b": box(0, 0, 100, 100)}
    before = world["b"].wkt
    apply_capture(box(50, 0, 150, 100), "a", world, CONFIG)
    assert world["b"].wkt == before


def test_result_is_deterministic():
    world = {"b": box(0, 0, 50, 100), "c": box(50, 0, 100, 100)}
    first = apply_capture(box(25, 0, 75, 100), "a", world, CONFIG)
    second = apply_capture(box(25, 0, 75, 100), "a", world, CONFIG)
    assert [(c.owner_id, c.geometry.wkt) for c in first.changes] == [
        (c.owner_id, c.geometry.wkt) for c in second.changes
    ]


# --- slivers and invalid output ---------------------------------------------------


def test_strip_below_minimum_area_is_removed_but_larger_strip_is_kept():
    config = GeometryConfig(crs=TOKYO_CRS, min_piece_area_m2=5.0)
    narrow = clean_area(box(0, 0, 100, 0.04).union(box(0, 10, 10, 20)), config)
    # 100 x 0.04 = 4 m2 strip (snapped to the 0.1 m grid) is dropped; the 100 m2 box stays
    assert narrow.area == pytest.approx(100)
    wide = clean_area(box(0, 0, 100, 0.2), config)  # 20 m2 stays
    assert wide.area == pytest.approx(20)


def test_clean_area_of_nothing_is_empty():
    assert clean_area(Polygon(), CONFIG).is_empty


def test_clean_area_drops_lines_and_points():
    geometry = shapely.GeometryCollection(
        [shapely.LineString([(0, 0), (10, 0)]), box(0, 5, 10, 15)]
    )
    assert clean_area(geometry, CONFIG).area == pytest.approx(100)


def test_clean_area_repairs_bow_tie_and_keeps_result_valid():
    bow = Polygon([(0, 0), (100, 100), (100, 0), (0, 100)])
    result = clean_area(bow, CONFIG)
    assert result.is_valid
    assert result.area == pytest.approx(5_000)


# --- repeated operations (stress) ---------------------------------------------------


def random_polygon(rng: random.Random) -> Polygon:
    x, y = rng.uniform(0, 300), rng.uniform(0, 300)
    w, h = rng.uniform(15, 120), rng.uniform(15, 120)
    shape = box(x, y, x + w, y + h)
    if rng.random() < 0.5:
        shape = shapely.affinity.rotate(shape, rng.uniform(0, 90))
    return shape


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_many_random_captures_keep_ownership_consistent(seed):
    rng = random.Random(seed)
    owners = ["a", "b", "c", "d"]
    world: dict[str, shapely.geometry.base.BaseGeometry] = {}
    all_captures: list[Polygon] = []
    for _ in range(150):
        capture = random_polygon(rng)
        owner = rng.choice(owners)
        outcome = apply_capture(capture, owner, world, CONFIG)
        world = merge_changes(world, outcome.changes)
        all_captures.append(capture)

        assert find_overlaps(world) == []
        for geometry in world.values():
            assert geometry.is_valid
            assert not geometry.is_empty

    total = sum(geometry.area for geometry in world.values())
    union_of_captures = shapely.union_all([clean_area(c, CONFIG) for c in all_captures])
    # Land is only ever created inside captures; allow a small loss from slivers.
    assert total == pytest.approx(union_of_captures.area, abs=60)
    assert total <= union_of_captures.area + 1e-3


def test_repeated_union_and_difference_of_same_shapes_is_stable():
    world: dict[str, shapely.geometry.base.BaseGeometry] = {}
    a_shape, b_shape = box(0, 0, 100, 100), box(50, 50, 150, 150)
    for _ in range(40):
        world = merge_changes(world, apply_capture(a_shape, "a", world, CONFIG).changes)
        world = merge_changes(world, apply_capture(b_shape, "b", world, CONFIG).changes)
    assert find_overlaps(world) == []
    assert world["a"].area == pytest.approx(10_000 - 2_500, abs=1)
    assert world["b"].area == pytest.approx(10_000, abs=1)


def test_wgs84_storage_round_trip_does_not_drift(projector):
    world = {"b": box(0, 0, 100, 100)}
    world_m = {}
    # store as WGS84 and reload 20 times, as the worker does between captures
    base = projector.to_metres(shapely.Point(139.70, 35.68)).coords[0]
    geometry = shapely.affinity.translate(world["b"], base[0], base[1])
    area_before = clean_area(geometry, CONFIG).area
    for _ in range(20):
        stored = projector.to_wgs84(clean_area(geometry, CONFIG))
        geometry = projector.to_metres(stored)
        world_m["b"] = clean_area(geometry, CONFIG)
    assert world_m["b"].area == pytest.approx(area_before, abs=1e-6)


@pytest.mark.parametrize("seed", range(1, 9))
def test_no_snapping_gives_no_overlap_between_owners(seed):
    rng = random.Random(seed)
    world: dict[str, shapely.geometry.base.BaseGeometry] = {}
    for _ in range(150):
        outcome = apply_capture(random_polygon(rng), rng.choice("abcd"), world, CONFIG)
        world = merge_changes(world, outcome.changes)
        assert find_overlaps(world, tolerance_m2=1e-6) == []


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_storing_in_wgs84_between_captures_keeps_ownership_consistent(seed, projector):
    """The worker reloads territory from WGS84 storage for every capture."""
    rng = random.Random(seed)
    stored: dict[str, shapely.geometry.base.BaseGeometry] = {}  # WGS84, as in DynamoDB
    base_x, base_y = projector.to_metres(shapely.Point(139.70, 35.68)).coords[0]
    for _ in range(100):
        capture = shapely.affinity.translate(random_polygon(rng), base_x, base_y)
        loaded = {
            owner: projector.to_metres(geometry) for owner, geometry in stored.items()
        }
        outcome = apply_capture(capture, rng.choice("abcd"), loaded, CONFIG)
        merged = merge_changes(loaded, outcome.changes)
        stored = {
            owner: projector.to_wgs84(geometry) for owner, geometry in merged.items()
        }
        reloaded = {
            owner: projector.to_metres(geometry) for owner, geometry in stored.items()
        }
        assert find_overlaps(reloaded, tolerance_m2=1e-3) == []
        assert all(geometry.is_valid for geometry in reloaded.values())


def test_a_grid_can_still_be_configured():
    config = GeometryConfig(crs=TOKYO_CRS, grid_size_m=0.1)
    outcome = apply_capture(box(0.03, 0.03, 100.04, 100.04), "a", {}, config)
    assert outcome.changes[0].area_m2 == pytest.approx(10_000, rel=1e-3)

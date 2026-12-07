"""Geometry core for capture processing: no AWS, no I/O.

All boolean operations and area calculations run in a projected coordinate
system measured in metres. Geometry is converted back to WGS84 (longitude,
latitude) only for storage. This module follows docs/WORKER_DESIGN_PROPOSAL.md
and the coordinator's decisions of 2026-12-02. Values marked PROVISIONAL are
not final.

The projected coordinate system (CRS) is a required argument. It must be one
fixed CRS for all territories, because every capture is combined with territory
stored earlier. The MVP area has not been decided yet, so there is no default.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
import shapely
from pyproj import Transformer
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry

WGS84 = "EPSG:4326"

# Decision 4 asked to start testing with a 0.1 m precision grid. The tests showed
# that snapping results to ANY grid creates overlap slivers between owners along
# slanted edges (worst case in 8 random runs of 150 captures: 12.6 m2 at 0.1 m,
# 1.1 m2 at 0.01 m, 0.09 m2 at 0.001 m, and exactly 0 without snapping).
# So the default is 0 = no snapping. A grid can still be set to measure again.
DEFAULT_GRID_SIZE_M = 0.0

# Decision 2: the initial conservative cap on affected (victim) territories.
# One transaction also needs the captor item and the capture item.
DEFAULT_MAX_VICTIMS = 90

# PROVISIONAL: pieces smaller than this are treated as slivers and dropped.
# Decision 4 asks for a recommendation based on test results; see the tests.
DEFAULT_MIN_PIECE_AREA_M2 = 0.5

# Area changes smaller than this are treated as "no change" (rounding noise).
AREA_EPSILON_M2 = 1e-6


class GeometryError(Exception):
    """A capture cannot be turned into valid territory. Carries a stable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


# Error codes (stable strings, intended for the capture `error.code` field).
POLYGON_INVALID = "POLYGON_INVALID"
POLYGON_TOO_FEW_POINTS = "POLYGON_TOO_FEW_POINTS"
POLYGON_NO_AREA = "POLYGON_NO_AREA"
RESULT_INVALID = "RESULT_GEOMETRY_INVALID"
TOO_MANY_AFFECTED_TERRITORIES = "TOO_MANY_AFFECTED_TERRITORIES"


@dataclass(frozen=True)
class GeometryConfig:
    """Settings for geometry processing."""

    crs: str
    grid_size_m: float = DEFAULT_GRID_SIZE_M
    min_piece_area_m2: float = DEFAULT_MIN_PIECE_AREA_M2
    max_victims: int = DEFAULT_MAX_VICTIMS


class Projector:
    """Converts geometry between WGS84 (lon, lat) and a metre-based CRS."""

    def __init__(self, crs: str) -> None:
        self._to_metres = Transformer.from_crs(WGS84, crs, always_xy=True)
        self._to_wgs84 = Transformer.from_crs(crs, WGS84, always_xy=True)

    @staticmethod
    def _apply(transformer: Transformer, geometry: BaseGeometry) -> BaseGeometry:
        def convert(coords: np.ndarray) -> np.ndarray:
            x, y = transformer.transform(coords[:, 0], coords[:, 1])
            return np.column_stack((x, y))

        return shapely.transform(geometry, convert)

    def to_metres(self, geometry: BaseGeometry) -> BaseGeometry:
        return self._apply(self._to_metres, geometry)

    def to_wgs84(self, geometry: BaseGeometry) -> BaseGeometry:
        return self._apply(self._to_wgs84, geometry)


def _snap(geometry: BaseGeometry, grid_size_m: float) -> BaseGeometry:
    if grid_size_m <= 0:
        return geometry
    return shapely.set_precision(geometry, grid_size_m)


def _polygons_only(geometry: BaseGeometry) -> list[Polygon]:
    """Keep only polygon parts of a geometry (lines and points are dropped)."""
    if geometry.is_empty:
        return []
    if isinstance(geometry, Polygon):
        return [geometry]
    if hasattr(geometry, "geoms"):
        parts: list[Polygon] = []
        for part in geometry.geoms:
            parts.extend(_polygons_only(part))
        return parts
    return []


def clean_area(geometry: BaseGeometry, config: GeometryConfig) -> BaseGeometry:
    """Snap to the grid, drop slivers, and make sure the result is valid.

    Returns an empty polygon when nothing is left. A result that is still
    invalid after one repair attempt raises GeometryError(RESULT_INVALID),
    so the capture fails instead of storing bad geometry.
    """
    snapped = _snap(geometry, config.grid_size_m)
    if not snapped.is_valid:
        snapped = shapely.make_valid(snapped)
    pieces = [
        polygon
        for polygon in _polygons_only(snapped)
        if polygon.area >= config.min_piece_area_m2
    ]
    if not pieces:
        return Polygon()
    result: BaseGeometry = pieces[0] if len(pieces) == 1 else MultiPolygon(pieces)
    if not result.is_valid:
        raise GeometryError(RESULT_INVALID, "The resulting geometry is not valid.")
    return result


def route_to_polygon(
    route_lon_lat: Sequence[tuple[float, float]],
    projector: Projector,
    config: GeometryConfig,
) -> Polygon:
    """Build the capture polygon (in metres) from a route of (lon, lat) points.

    The polygon is closed between the last and the first point. A route that
    crosses itself, or has no area, is rejected, never repaired.
    """
    points: list[tuple[float, float]] = []
    for lon, lat in route_lon_lat:
        x, y = projector.to_metres(shapely.Point(lon, lat)).coords[0]
        if config.grid_size_m > 0:
            x = round(x / config.grid_size_m) * config.grid_size_m
            y = round(y / config.grid_size_m) * config.grid_size_m
        if not points or points[-1] != (x, y):
            points.append((x, y))
    if len(points) > 1 and points[0] == points[-1]:
        points.pop()
    if len(points) < 3:
        raise GeometryError(
            POLYGON_TOO_FEW_POINTS, "The route needs at least three distinct points."
        )
    polygon = Polygon(points)
    if not polygon.is_valid:
        raise GeometryError(POLYGON_INVALID, "The route polygon is not valid.")
    if polygon.area < max(config.min_piece_area_m2, AREA_EPSILON_M2):
        raise GeometryError(POLYGON_NO_AREA, "The route polygon has no usable area.")
    return polygon


@dataclass(frozen=True)
class OwnerChange:
    """The new state of one owner's territory after a capture."""

    owner_id: str
    geometry: BaseGeometry  # metres; empty polygon means the owner has no land left
    area_m2: float
    area_change_m2: float


@dataclass(frozen=True)
class CaptureOutcome:
    """Result of applying one capture to the current territories."""

    status: str  # "SUCCEEDED" or "NO_CHANGE"
    gained_area_m2: float
    changes: list[OwnerChange] = field(default_factory=list)  # only owners that changed


def apply_capture(
    capture: Polygon,
    captor_id: str,
    territories: Mapping[str, BaseGeometry],
    config: GeometryConfig,
) -> CaptureOutcome:
    """Apply a capture polygon (metres) and return the ownership changes.

    `territories` maps owner id to that owner's current geometry in metres.
    Rule: the capture takes all land inside it. Land the captor already owns is
    not counted twice. Other owners lose the part inside the capture.
    Nothing is modified in place and nothing is partially applied: any error
    raises before a result is returned.
    """
    capture = clean_area(capture, config)
    if capture.is_empty:
        raise GeometryError(POLYGON_NO_AREA, "The capture polygon has no usable area.")

    victims = sorted(
        owner_id
        for owner_id, geometry in territories.items()
        if owner_id != captor_id
        and not geometry.is_empty
        and geometry.intersection(capture).area >= AREA_EPSILON_M2
    )
    if len(victims) > config.max_victims:
        raise GeometryError(
            TOO_MANY_AFFECTED_TERRITORIES,
            f"The capture affects {len(victims)} territories; the limit is "
            f"{config.max_victims}.",
        )

    changes: list[OwnerChange] = []

    old_captor = territories.get(captor_id, Polygon())
    new_captor = clean_area(
        shapely.union(old_captor, capture, grid_size=config.grid_size_m), config
    )
    captor_gain = new_captor.area - old_captor.area
    if captor_gain > AREA_EPSILON_M2:
        changes.append(OwnerChange(captor_id, new_captor, new_captor.area, captor_gain))

    for owner_id in victims:
        old = territories[owner_id]
        new = clean_area(
            shapely.difference(old, capture, grid_size=config.grid_size_m), config
        )
        changes.append(OwnerChange(owner_id, new, new.area, new.area - old.area))

    if captor_gain <= AREA_EPSILON_M2:
        # The captor gained nothing. Victims cannot exist in that case, because
        # land taken from a victim would be new land for the captor.
        return CaptureOutcome("NO_CHANGE", 0.0, [])
    return CaptureOutcome("SUCCEEDED", captor_gain, changes)


def find_overlaps(
    territories: Mapping[str, BaseGeometry], tolerance_m2: float = 1e-3
) -> list[tuple[str, str, float]]:
    """Return pairs of owners whose territories overlap (used by tests and checks)."""
    items: list[tuple[str, BaseGeometry]] = [
        (owner_id, geometry) for owner_id, geometry in sorted(territories.items())
    ]
    found: list[tuple[str, str, float]] = []
    for index, (owner_a, geometry_a) in enumerate(items):
        for owner_b, geometry_b in items[index + 1 :]:
            overlap = geometry_a.intersection(geometry_b).area
            if overlap > tolerance_m2:
                found.append((owner_a, owner_b, overlap))
    return found


def merge_changes(
    territories: Mapping[str, BaseGeometry], changes: Iterable[OwnerChange]
) -> dict[str, BaseGeometry]:
    """Return a new territory map with the changes applied (empty owners removed)."""
    merged = dict(territories)
    for change in changes:
        if change.geometry.is_empty:
            merged.pop(change.owner_id, None)
        else:
            merged[change.owner_id] = change.geometry
    return merged

"""Stored form of a territory: compact GeoJSON, gzip-compressed.

The API Lambda has no geometry library. It can still read this form with the
standard library only (gunzip, then JSON), so the territories endpoint can pass
the geometry on without Shapely.
"""

from __future__ import annotations

import gzip
import json

import shapely
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

# A DynamoDB item is limited to 400 KB. Keep room for the other attributes.
MAX_GEOMETRY_BYTES = 300_000


def encode_geometry(geometry: BaseGeometry) -> bytes:
    text = shapely.to_geojson(geometry)
    return gzip.compress(text.encode("utf-8"), compresslevel=9, mtime=0)


def decode_geometry(data: bytes) -> BaseGeometry:
    document = json.loads(gzip.decompress(bytes(data)).decode("utf-8"))
    return shapely.from_geojson(json.dumps(document))


def empty_geometry() -> BaseGeometry:
    return Polygon()


def bounds_of(geometry: BaseGeometry) -> tuple[float, float, float, float]:
    """(min_lon, min_lat, max_lon, max_lat) of a geometry."""
    min_x, min_y, max_x, max_y = geometry.bounds
    return min_x, min_y, max_x, max_y

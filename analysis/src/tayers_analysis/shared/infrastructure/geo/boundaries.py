"""İl ve ilçe sınırının shapely uygulaması (``Boundary`` portu).

Arama payı metre cinsinden verilir ve sınırın enlemine göre dereceye çevrilir. Sınırlar kaynak
tablosundan okunur (``sources.infrastructure.postgres_sources``, D-080).
"""

from __future__ import annotations

import math
from typing import Final

from shapely import prepared
from shapely.geometry import MultiPolygon, Point, Polygon
from shapely.geometry.base import BaseGeometry

from tayers_analysis.shared.application.errors import InputDataError
from tayers_analysis.shared.domain.geo import BoundingBox, Coordinate

_METERS_PER_DEGREE: Final = 111_320.0


class ShapelyBoundary:
    """``Boundary`` portunun shapely uygulaması."""

    def __init__(self, geometry: BaseGeometry, search_buffer_m: float) -> None:
        if not isinstance(geometry, Polygon | MultiPolygon):
            raise InputDataError(f"Sınır poligon değil: {geometry.geom_type}")
        self._geometry = (
            geometry if isinstance(geometry, MultiPolygon) else MultiPolygon([geometry])
        )
        self._inside = prepared.prep(self._geometry)
        self._near = prepared.prep(self._geometry.buffer(_degrees(search_buffer_m, geometry)))

    def contains(self, point: Coordinate) -> bool:
        """Nokta sınırın içinde (ya da üstünde) mi?"""
        return bool(self._inside.covers(Point(point.lon, point.lat)))

    def is_near(self, point: Coordinate) -> bool:
        """Nokta arama payı içinde mi?"""
        return bool(self._near.covers(Point(point.lon, point.lat)))

    @property
    def bounds(self) -> BoundingBox:
        """Çevreleyen dikdörtgen."""
        return BoundingBox(*self._geometry.bounds)

    @property
    def wkt(self) -> str:
        """MULTIPOLYGON WKT."""
        return str(self._geometry.wkt)

    @property
    def center(self) -> Coordinate:
        """Poligonun içinde kalan temsil noktası."""
        point = self._geometry.representative_point()
        return Coordinate(point.x, point.y)


def _degrees(meters: float, geometry: BaseGeometry) -> float:
    """Metreyi, geometrinin en yüksek enlemindeki boylam derecesine çevirir (pay daralmaz)."""
    widest = max(abs(geometry.bounds[1]), abs(geometry.bounds[3]))
    return meters / (_METERS_PER_DEGREE * max(math.cos(math.radians(widest)), 0.01))

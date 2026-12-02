"""Yerleşim alanı: noktanın çevresindeki bina kümesinin dış sınırı (Şartname Bölüm 7.1).

* Her bina, yarıçap (500 m) içindeki **en yakın** yerleşime verilir; iç içe geçen yarıçaplarda
  bir bina iki köyde birden sayılmaz.
* En az ``min_buildings`` binası olan yerleşimin alanı, bina ağırlık merkezlerinin dışbükey
  zarfıdır; zarf, bina gövdelerini de içine alsın diye ``hull_margin_m`` kadar genişletilir ve
  noktanın çevresindeki ``core_buffer_m`` yarıçaplı çekirdek daireyle birleştirilir (D-068: OSM'de
  binası seyrek köyde birkaç binanın zarfı köyü temsil etmez ve içine yol düğümü düşmez).
* Daha az binası olanın alanı noktanın çevresindeki ``fallback_buffer_m`` (300 m) dairesidir.

Mesafeler, verinin ortalama enleminde metreye çevrilmiş eşdikdörtgen izdüşümde ölçülür. Bir il
genişliğinde (~2° enlem) ölçek hatası %2'nin altındadır; 500 m'de 10 m'den az (DECISIONS D-036).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Final

import numpy as np
from shapely import STRtree
from shapely import points as to_points
from shapely.affinity import scale
from shapely.geometry import MultiPoint, MultiPolygon, Point, Polygon
from shapely.geometry.base import BaseGeometry

from tayers_analysis.settlements.application.ports import Footprint, FootprintRules
from tayers_analysis.shared.domain.geo import Coordinate

_METERS_PER_DEGREE: Final = 111_320.0


_CIRCLE_SEGMENTS: Final = 16


class _LocalProjection:
    """Derece ↔ metre (ortalama enlemde eşdikdörtgen)."""

    def __init__(self, latitudes: Sequence[float]) -> None:
        mean_latitude = sum(latitudes) / len(latitudes)
        self._x_scale = _METERS_PER_DEGREE * math.cos(math.radians(mean_latitude))

    def to_meters(self, coordinates: Sequence[Coordinate]) -> np.ndarray:
        return np.array(
            [(c.lon * self._x_scale, c.lat * _METERS_PER_DEGREE) for c in coordinates],
            dtype=float,
        ).reshape(-1, 2)

    def to_degrees(self, geometry: BaseGeometry) -> BaseGeometry:
        return scale(geometry, xfact=1 / self._x_scale, yfact=1 / _METERS_PER_DEGREE, origin=(0, 0))


class ShapelyFootprintBuilder:
    """``FootprintBuilder`` portunun shapely uygulaması."""

    def build(
        self, points: Sequence[Coordinate], buildings: Sequence[Coordinate], rules: FootprintRules
    ) -> list[Footprint]:
        """Her yerleşim noktası için (aynı sırayla) alan ve bina sayısı."""
        if not points:
            return []
        projection = _LocalProjection([p.lat for p in points])
        centers = projection.to_meters(points)
        assigned = _assign(centers, projection.to_meters(buildings), rules.building_radius_m)
        footprints = []
        for index, center in enumerate(centers):
            members = assigned[index]
            hull = _hull(members, rules.min_buildings)
            area: BaseGeometry
            if hull is None:
                area = Point(center).buffer(rules.fallback_buffer_m, quad_segs=_CIRCLE_SEGMENTS)
            else:
                area = hull.buffer(rules.hull_margin_m, quad_segs=_CIRCLE_SEGMENTS)
                if rules.core_buffer_m > 0:
                    core = Point(center).buffer(rules.core_buffer_m, quad_segs=_CIRCLE_SEGMENTS)
                    area = area.union(core)
            footprints.append(
                Footprint(
                    wkt=_multipolygon_wkt(projection.to_degrees(area)), buildings_count=len(members)
                )
            )
        return footprints


def _assign(centers: np.ndarray, buildings: np.ndarray, radius_m: float) -> list[np.ndarray]:
    """Her merkez için, yarıçap içinde ona en yakın olan binaların koordinatları."""
    empty = np.empty((0, 2))
    if len(buildings) == 0:
        return [empty for _ in centers]
    tree = STRtree([Point(x, y) for x, y in centers.tolist()])
    building_index, center_index = tree.query_nearest(
        to_points(buildings), max_distance=radius_m, all_matches=False
    )
    groups: list[list[int]] = [[] for _ in centers]
    for building, center in zip(building_index.tolist(), center_index.tolist(), strict=True):
        groups[center].append(building)
    return [buildings[group] if group else empty for group in groups]


def _hull(members: np.ndarray, min_buildings: int) -> Polygon | None:
    """Binaların dışbükey zarfı; bina azsa ya da hepsi aynı doğrudaysa ``None``."""
    if len(members) < min_buildings:
        return None
    hull = MultiPoint(members.tolist()).convex_hull
    return hull if isinstance(hull, Polygon) and hull.area > 0 else None


def _multipolygon_wkt(geometry: BaseGeometry) -> str:
    if isinstance(geometry, Polygon):
        geometry = MultiPolygon([geometry])
    return str(geometry.wkt)

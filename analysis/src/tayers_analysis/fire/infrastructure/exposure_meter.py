"""``ExposureMeter`` portu: yerleşim alanı ve çıkış yolları üzerinde orman ölçümleri (shapely).

Uzunluk ve tamponlar, ölçülen geometrinin enleminde metreye çevrilmiş eşdikdörtgen izdüşümde
hesaplanır (5 km'lik koridor ve 5 km'lik tampon için hata %1'in altındadır; D-036 ile aynı yöntem).
Orman oranları ~100 m'lik ızgara hücrelerinden okunur: oran = kesişen hücrelerin, alana düşen
paylarıyla ağırlıklı ortalaması. 100 m'lik koridor hücreden incedir; "merkezi içinde" sayımı
koridorun hücre sırasına denk gelişine göre hiç hücre bulamayabilirdi (D-049).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Final

import shapely
from shapely import wkt
from shapely.geometry import LineString
from shapely.geometry.base import BaseGeometry
from shapely.ops import substring

from tayers_analysis.fire.application.ports import ExposureMeter
from tayers_analysis.shared.application.ports import ForestGrid
from tayers_analysis.shared.domain.geo import Coordinate

_METERS_PER_DEGREE: Final = 111_320.0


_SQUARE_METERS_PER_KM2: Final = 1_000_000.0


# Sınıra yakın orman: hücrenin en az yarısı 200 m'lik şeritte olmalı; şeride yalnızca köşesi
# değen hücre "yakın" sayılmaz (D-049).
_EDGE_CELL_MIN_SHARE: Final = 0.5


class ShapelyExposureMeter:
    """Orman ızgarası üzerinde ölçümler."""

    def __init__(self, grid: ForestGrid) -> None:
        self._grid = grid

    def surrounding_forest_ratio(self, footprint_wkt: str, radius_m: float) -> float | None:
        """Alan hariç, ``radius_m`` genişliğindeki halkanın orman oranı."""
        footprint = wkt.loads(footprint_wkt)
        projection = _Projection.at(footprint)
        metric = projection.to_metric(footprint)
        return _mean(self._values(projection, metric.buffer(radius_m).difference(metric)))

    def forest_near_edge(
        self, footprint_wkt: str, distance_m: float, cell_min_ratio: float
    ) -> bool | None:
        """Sınıra ``distance_m``'den yakın, oranı ``cell_min_ratio``'yu aşan hücre var mı."""
        footprint = wkt.loads(footprint_wkt)
        projection = _Projection.at(footprint)
        metric = projection.to_metric(footprint)
        values = self._values(projection, metric.buffer(distance_m).difference(metric))
        if not values:
            return None
        return any(
            ratio >= cell_min_ratio and share >= _EDGE_CELL_MIN_SHARE for ratio, share in values
        )

    def corridor_forest_ratio(
        self, path: Sequence[Coordinate], length_m: float, width_m: float
    ) -> float | None:
        """İlk ``length_m`` metrenin ``width_m`` genişliğindeki koridoru (uçlar düz kesilir)."""
        if len(path) < 2:  # noqa: PLR2004 - çizgi en az iki noktadır
            return None
        line = LineString([(c.lon, c.lat) for c in path])
        projection = _Projection.at(line)
        metric = LineString(projection.to_metric(line).coords)
        if metric.length == 0:
            return None
        head = substring(metric, 0, min(length_m, metric.length))
        return _mean(self._values(projection, head.buffer(width_m / 2, cap_style="flat")))

    def buffer_area_km2(self, footprint_wkt: str, radius_m: float) -> float:
        """Alanın ``radius_m`` tamponunun yüzölçümü (km²)."""
        footprint = wkt.loads(footprint_wkt)
        metric = _Projection.at(footprint).to_metric(footprint)
        return float(metric.buffer(radius_m).area) / _SQUARE_METERS_PER_KM2

    def _values(
        self, projection: _Projection, metric_area: BaseGeometry
    ) -> Sequence[tuple[float, float]]:
        if metric_area.is_empty:
            return []
        return self._grid.cells_within(projection.to_degrees(metric_area).wkt)


class ShapelyExposureMeterFactory:
    """``ExposureMeterFactory`` portu."""

    def build(self, grid: ForestGrid) -> ExposureMeter:
        """Ölçüm aracı."""
        return ShapelyExposureMeter(grid)


class _Projection:
    """Geometrinin enleminde eşdikdörtgen izdüşüm (derece ↔ metre)."""

    def __init__(self, latitude: float) -> None:
        self._x = _METERS_PER_DEGREE * max(math.cos(math.radians(latitude)), 0.01)

    @classmethod
    def at(cls, geometry: BaseGeometry) -> _Projection:
        return cls(geometry.centroid.y if not geometry.is_empty else 0.0)

    def to_metric(self, geometry: BaseGeometry) -> BaseGeometry:
        x, y = self._x, _METERS_PER_DEGREE
        return shapely.transform(geometry, lambda c: c * (x, y))

    def to_degrees(self, geometry: BaseGeometry) -> BaseGeometry:
        x, y = self._x, _METERS_PER_DEGREE
        return shapely.transform(geometry, lambda c: c / (x, y))


def _mean(cells: Sequence[tuple[float, float]]) -> float | None:
    """Paylarla ağırlıklı ortalama."""
    total = sum(share for _, share in cells)
    return sum(ratio * share for ratio, share in cells) / total if total > 0 else None

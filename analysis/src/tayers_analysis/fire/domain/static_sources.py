"""Sabit ısı kaynakları maskesi (D-083).

FIRMS hızlı (NRT) ürünlerinde bir tespitin orman yangını mı yoksa gaz bacası, fabrika gibi sabit bir
kaynak mı olduğunu söyleyen sütun yoktur. Standart (SP) arşiv bu ayrımı yapar (``type`` ≠ 0). Sabit
kaynaklar yerinden oynamadığı için SP'nin geçmiş yıllarda bitki örtüsü dışı sınıfladığı noktalar
maskeye alınır; NRT tespiti bunlardan birine ``radius_m``'den yakınsa sayılmaz.

Yalnızca **kalıcı** kaynaklar maskelenir: ``radius_m`` içinde en az ``min_detections`` bitki örtüsü
dışı tespit (kendisi dahil) bulunan noktalar. Tek seferlik "sabit" sınıflaması etrafındaki gerçek
yangınları silmesin diye.

Arama ızgarayla yapılır (hücre kenarı ``radius_m`` kadar); aday hücrelerdeki noktalara gerçek
büyük daire uzaklığı ölçülür. Milyonlarca tespitte bile bellek ve süre küçüktür.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterator
from typing import Final

from tayers_analysis.shared.domain.geo import Coordinate

_METERS_PER_DEGREE: Final = 111_320.0


_MIN_COS: Final = 0.01


class _PointIndex:
    """Izgaralı nokta dizini."""

    def __init__(self, radius_m: float) -> None:
        self._radius_m = radius_m
        self._cell_deg = radius_m / _METERS_PER_DEGREE
        self.cells: dict[tuple[int, int], list[Coordinate]] = defaultdict(list)

    def add(self, point: Coordinate) -> None:
        self.cells[self._cell(point)].append(point)

    def near(self, point: Coordinate) -> Iterator[Coordinate]:
        """``radius_m`` ya da daha yakın noktalar."""
        row, column = self._cell(point)
        # Boylam derecesi enlemle kısalır: aynı metre için daha çok hücreye bakılır.
        reach = math.ceil(1 / max(math.cos(math.radians(point.lat)), _MIN_COS))
        for r in range(row - 1, row + 2):
            for c in range(column - reach, column + reach + 1):
                for other in self.cells.get((r, c), ()):
                    if point.distance_m(other) <= self._radius_m:
                        yield other

    def _cell(self, point: Coordinate) -> tuple[int, int]:
        return math.floor(point.lat / self._cell_deg), math.floor(point.lon / self._cell_deg)


class StaticSourceMask:
    """Sabit kaynak noktaları ve "kalıcı bir kaynağa yakın mı" sorusu."""

    def __init__(self, radius_m: float, min_detections: int = 1) -> None:
        if radius_m <= 0 or min_detections < 1:
            raise ValueError("radius_m pozitif, min_detections en az 1 olmalı.")
        self._radius_m = radius_m
        self._min = min_detections
        self._candidates = _PointIndex(radius_m)
        self._persistent: _PointIndex | None = None
        self._size = 0

    def add(self, point: Coordinate) -> None:
        """SP'nin bitki örtüsü dışı sınıfladığı bir tespit."""
        self._candidates.add(point)
        self._persistent = None

    def __len__(self) -> int:
        """Kalıcı kaynak sayılan nokta sayısı."""
        self._freeze()
        return self._size

    def covers(self, point: Coordinate) -> bool:
        """Nokta kalıcı bir sabit kaynağa ``radius_m`` ya da daha yakın mı."""
        persistent = self._freeze()
        return next(persistent.near(point), None) is not None

    def _freeze(self) -> _PointIndex:
        if self._persistent is None:
            persistent = _PointIndex(self._radius_m)
            size = 0
            for points in self._candidates.cells.values():
                for point in points:
                    if _at_least(self._candidates.near(point), self._min):
                        persistent.add(point)
                        size += 1
            self._persistent, self._size = persistent, size
        return self._persistent


def _at_least(points: Iterator[Coordinate], count: int) -> bool:
    return sum(1 for _ in zip(range(count), points, strict=False)) >= count

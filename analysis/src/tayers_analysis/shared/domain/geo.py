"""Coğrafi değer nesneleri: nokta, dikdörtgen ve alan sözleşmesi (tüm özellikler ortak)."""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

_MAX_LONGITUDE = 180.0


_MAX_LATITUDE = 90.0


_KM_PER_DEGREE_LAT = 111.32


_MIN_COS = 0.01


_EARTH_RADIUS_M = 6_371_008.8


@dataclass(frozen=True, slots=True)
class BoundingBox:
    """Coğrafi dikdörtgen (WGS84 derece): batı, güney, doğu, kuzey."""

    min_lon: float
    min_lat: float
    max_lon: float
    max_lat: float

    def __post_init__(self) -> None:
        if not (-_MAX_LONGITUDE <= self.min_lon < self.max_lon <= _MAX_LONGITUDE):
            raise ValueError("Boylam aralığı geçersiz: -180 <= min_lon < max_lon <= 180 olmalı.")
        if not (-_MAX_LATITUDE <= self.min_lat < self.max_lat <= _MAX_LATITUDE):
            raise ValueError("Enlem aralığı geçersiz: -90 <= min_lat < max_lat <= 90 olmalı.")

    def grid_cells(self, step_degrees: int) -> Iterator[tuple[int, int]]:
        """Dikdörtgenle kesişen ızgara hücrelerinin güneybatı köşeleri (enlem, boylam).

        Raster karoları (DEM 1°, WorldCover 3°) bu köşelerle adlandırılır. Sınırda biten
        dikdörtgen bir sonraki hücreyi kapsamaz: max 30.0 ise 30 ile başlayan hücre alınmaz.
        """
        if step_degrees <= 0:
            raise ValueError("Izgara adımı pozitif olmalı.")
        lat_start = _floor_to(self.min_lat, step_degrees)
        lon_start = _floor_to(self.min_lon, step_degrees)
        lat_end = _ceil_to(self.max_lat, step_degrees)
        lon_end = _ceil_to(self.max_lon, step_degrees)
        for lat in range(lat_start, lat_end, step_degrees):
            for lon in range(lon_start, lon_end, step_degrees):
                yield lat, lon

    def as_csv(self) -> str:
        """FIRMS API biçimi: ``batı,güney,doğu,kuzey``."""
        return f"{self.min_lon},{self.min_lat},{self.max_lon},{self.max_lat}"

    def expanded_by_km(self, km: float) -> BoundingBox:
        """Her yöne yaklaşık ``km`` genişletilmiş dikdörtgen (geçerli aralığa kırpılır).

        Boylam payı, dikdörtgenin ekvatora en yakın değil en uzak enleminde hesaplanır; böylece
        pay hiçbir yerde istenenden dar olmaz.
        """
        if km < 0:
            raise ValueError("Genişletme negatif olamaz.")
        lat_margin = km / _KM_PER_DEGREE_LAT
        widest = max(abs(self.min_lat), abs(self.max_lat))
        lon_margin = km / (_KM_PER_DEGREE_LAT * max(math.cos(math.radians(widest)), _MIN_COS))
        return BoundingBox(
            max(self.min_lon - lon_margin, -_MAX_LONGITUDE),
            max(self.min_lat - lat_margin, -_MAX_LATITUDE),
            min(self.max_lon + lon_margin, _MAX_LONGITUDE),
            min(self.max_lat + lat_margin, _MAX_LATITUDE),
        )


def _floor_to(value: float, step: int) -> int:
    return math.floor(value / step) * step


def _ceil_to(value: float, step: int) -> int:
    return math.ceil(value / step) * step


@dataclass(frozen=True, slots=True)
class Coordinate:
    """WGS84 nokta (derece)."""

    lon: float
    lat: float

    def __post_init__(self) -> None:
        if not (-_MAX_LONGITUDE <= self.lon <= _MAX_LONGITUDE):
            raise ValueError(f"Geçersiz boylam: {self.lon}")
        if not (-_MAX_LATITUDE <= self.lat <= _MAX_LATITUDE):
            raise ValueError(f"Geçersiz enlem: {self.lat}")

    def distance_m(self, other: Coordinate) -> float:
        """Büyük daire uzaklığı (haversine, metre)."""
        lat1, lat2 = math.radians(self.lat), math.radians(other.lat)
        dlat = lat2 - lat1
        dlon = math.radians(other.lon - self.lon)
        h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
        return 2 * _EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


class Area(Protocol):
    """Bir ilçe alanı. Geometri hesabı dış katmandadır; domain yalnızca soruyu sorar."""

    def contains(self, point: Coordinate) -> bool:
        """Nokta sınırın içinde mi?"""
        ...

    def is_near(self, point: Coordinate) -> bool:
        """Nokta sınırın içinde ya da arama payı kadar yakınında mı?"""
        ...

"""Web Mercator karo ağı (EPSG:3857, 256 pikselli karolar; harita kütüphanesinin ağı).

Saf hesap: karo numarası ↔ metre ve derece sınırları. Haritanın resim karoları (D-104) bu ağda
üretilir; böylece tarayıcı karoları yeniden örneklemeden doğrudan serer.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Final

EARTH_RADIUS_M: Final = 6_378_137.0
HALF_WORLD_M: Final = math.pi * EARTH_RADIUS_M
TILE_PIXELS: Final = 256


@dataclass(frozen=True, slots=True)
class Tile:
    """Bir karo: yakınlık ``z``, sütun ``x`` (batıdan), satır ``y`` (kuzeyden)."""

    z: int
    x: int
    y: int

    def bounds_m(self) -> tuple[float, float, float, float]:
        """Karonun metre sınırları: batı, güney, doğu, kuzey."""
        size = 2 * HALF_WORLD_M / 2**self.z
        west = -HALF_WORLD_M + self.x * size
        north = HALF_WORLD_M - self.y * size
        return west, north - size, west + size, north

    def bounds_deg(self) -> tuple[float, float, float, float]:
        """Karonun derece sınırları: batı, güney, doğu, kuzey."""
        west, south, east, north = self.bounds_m()
        return _lon(west), _lat(south), _lon(east), _lat(north)

    def parent(self) -> Tile:
        """Bir üst yakınlıktaki karo."""
        return Tile(self.z - 1, self.x // 2, self.y // 2)

    def children(self, depth: int) -> list[Tile]:
        """``depth`` yakınlık aşağıdaki karolar, satır satır (kuzeybatıdan)."""
        side = 2**depth
        return [
            Tile(self.z + depth, self.x * side + col, self.y * side + row)
            for row in range(side)
            for col in range(side)
        ]


def tiles_covering(west: float, south: float, east: float, north: float, z: int) -> list[Tile]:
    """Derece kutusuyla kesişen ``z`` karoları."""
    x0, x1 = _column(west, z), _column(east, z)
    y0, y1 = _row(north, z), _row(south, z)
    return [Tile(z, x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]


def _column(lon: float, z: int) -> int:
    count = 1 << z
    return min(count - 1, max(0, math.floor((lon + 180) / 360 * count)))


def _row(lat: float, z: int) -> int:
    count = 1 << z
    lat = max(min(lat, 85.0511), -85.0511)
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2
    return min(count - 1, max(0, math.floor(y * count)))


def _lon(x_m: float) -> float:
    return math.degrees(x_m / EARTH_RADIUS_M)


def _lat(y_m: float) -> float:
    return math.degrees(2 * math.atan(math.exp(y_m / EARTH_RADIUS_M)) - math.pi / 2)

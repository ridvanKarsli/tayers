"""``RoadCrossingCounter`` portunun pyosmium uygulaması (D-075, D-077).

İl kesiti (``osmium extract``) okunur; her ``highway`` yolu için yerleşim alanlarının sınırını
kaç kez kestiği ve merkez noktasının yakınından geçip geçmediği sayılır. Merkezin yakınındaki
yerleşik alan izleri de (bina ve ``landuse=residential`` kapalı yolları) sayılır. Motorun grafı
kullanılmaz: yol sınıfı süzgeci dışında ortak kod yoktur.

Merkez yakınlığı yerel eşdikdörtgen izdüşümde ölçülür (noktanın enleminde metreye çevrilir);
300 m'lik yarıçapta hata metrenin altındadır.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import osmium
from shapely import STRtree, wkt
from shapely.affinity import scale, translate
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.base import BaseGeometry

from tayers_analysis.access.application.ports import AuditArea
from tayers_analysis.access.domain.audit import RoadCrossings
from tayers_analysis.shared.application.errors import InputDataError
from tayers_analysis.shared.domain.geo import Coordinate

_MINOR_CLASSES: Final = frozenset({"track", "service"})


_MIN_LINE_POINTS: Final = 2


_MIN_RING_POINTS: Final = 4  # Kapalı halka: en az üç köşe + başa dönüş.


_METERS_PER_DEGREE: Final = 111_320.0


class _Counter(osmium.SimpleHandler):
    def __init__(
        self, areas: Sequence[AuditArea], excluded: frozenset[str], center_radius_m: float
    ) -> None:
        super().__init__()
        footprints: list[BaseGeometry] = [wkt.loads(a.footprint_wkt) for a in areas]
        self._boundaries = [fp.boundary for fp in footprints]
        self._tree = STRtree(footprints)
        self._centers = [a.center for a in areas]
        self._discs = [_disc(a, center_radius_m) for a in areas]
        self._disc_tree = STRtree(self._discs)
        self._radius_m = center_radius_m
        self._excluded = excluded
        self.crossings = [0] * len(areas)
        self.major: list[set[int]] = [set() for _ in areas]
        self.minor: list[set[int]] = [set() for _ in areas]
        self.near: list[set[int]] = [set() for _ in areas]
        self.built: list[set[int]] = [set() for _ in areas]

    def way(self, w: osmium.osm.Way) -> None:
        if _is_built_up(w):
            self._built_up(w)
            return
        highway = w.tags.get("highway")
        if not highway or highway in self._excluded:
            return
        try:
            coordinates = [(n.lon, n.lat) for n in w.nodes if n.location.valid()]
        except osmium.InvalidLocationError:
            return
        if len(coordinates) < _MIN_LINE_POINTS:
            return
        line = LineString(coordinates)
        minor = highway in _MINOR_CLASSES
        for index in self._tree.query(line, predicate="intersects").tolist():
            cut = line.intersection(self._boundaries[index])
            if cut.is_empty:
                continue  # Tamamen alanın içinde.
            self.crossings[index] += len(cut.geoms) if hasattr(cut, "geoms") else 1
            (self.minor if minor else self.major)[index].add(w.id)
        self._mark_near(line, w.id, self.near)

    def _built_up(self, w: osmium.osm.Way) -> None:
        try:
            ring = [(n.lon, n.lat) for n in w.nodes if n.location.valid()]
        except osmium.InvalidLocationError:
            return
        if len(ring) < _MIN_RING_POINTS or ring[0] != ring[-1]:
            return
        self._mark_near(Polygon(ring), w.id, self.built)

    def _mark_near(self, geometry: BaseGeometry, way_id: int, bucket: list[set[int]]) -> None:
        for index in self._disc_tree.query(geometry, predicate="intersects").tolist():
            if _distance_m(geometry, self._centers[index]) <= self._radius_m:
                bucket[index].add(way_id)


def _is_built_up(w: osmium.osm.Way) -> bool:
    """Bina ya da konut alanı (yerleşimin varlığına kanıt)."""
    building = w.tags.get("building")
    return (building is not None and building != "no") or w.tags.get("landuse") == "residential"


def _disc(area: AuditArea, radius_m: float) -> BaseGeometry:
    """Merkezin çevresinde, derece cinsinden kaba arama kutusu (kesin ölçüm ayrıca yapılır)."""
    lat_deg = radius_m / _METERS_PER_DEGREE
    lon_deg = lat_deg / max(math.cos(math.radians(area.center.lat)), 0.01)
    return Point(area.center.lon, area.center.lat).buffer(max(lat_deg, lon_deg))


def _distance_m(geometry: BaseGeometry, center: Coordinate) -> float:
    """Merkeze uzaklık (metre); alan merkezi içeriyorsa 0."""
    x_scale = _METERS_PER_DEGREE * math.cos(math.radians(center.lat))
    local = scale(
        translate(geometry, -center.lon, -center.lat),
        xfact=x_scale,
        yfact=_METERS_PER_DEGREE,
        origin=(0.0, 0.0),
    )
    return float(local.distance(Point(0.0, 0.0)))


class PyosmiumRoadCrossingCounter:
    """Ham OSM kesitinden sınır kesişimlerini ve merkez yakınındaki yolları sayar."""

    def count(
        self,
        osm_extract: Path,
        areas: Sequence[AuditArea],
        excluded_classes: frozenset[str],
        center_radius_m: float,
    ) -> list[RoadCrossings]:
        """Her alan için (aynı sırayla) kesişim, yol ve yerleşik alan sayıları."""
        if not areas:
            return []
        handler = _Counter(areas, excluded_classes, center_radius_m)
        try:
            handler.apply_file(str(osm_extract), locations=True)
        except RuntimeError as error:
            raise InputDataError(f"OSM kesiti okunamadı ({osm_extract.name}): {error}") from error
        return [
            RoadCrossings(
                handler.crossings[i],
                len(handler.major[i]),
                len(handler.minor[i]),
                len(handler.near[i]),
                len(handler.built[i]),
            )
            for i in range(len(areas))
        ]

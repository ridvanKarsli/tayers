"""Yol ağı üzerinde mekânsal sorgular (``NetworkGeometry`` portu, shapely STRtree).

Mesafeler, ağın ortalama enleminde metreye çevrilmiş eşdikdörtgen izdüşümde ölçülür; 30 km'lik
alt graf ve 2 km'lik güvenli bölge mesafesi için hata %2'nin altındadır (D-036 ile aynı yöntem).
"""

from __future__ import annotations

import math
from typing import Final

import numpy as np
import shapely
from shapely import STRtree, wkt
from shapely.geometry import LineString, Point
from shapely.geometry.base import BaseGeometry

from tayers_analysis.access.application.ports import NetworkGeometry, RoadData, SourceNodes
from tayers_analysis.shared.application.errors import InputDataError
from tayers_analysis.shared.domain.geo import Coordinate

_METERS_PER_DEGREE: Final = 111_320.0


class ShapelyNetworkGeometry:
    """Düğüm ve kenar dizinleri."""

    def __init__(self, roads: RoadData) -> None:
        if not roads.coordinates:
            raise InputDataError("Yol ağı boş: kesitte grafa giren yol yok.")
        mean_latitude = sum(c.lat for c in roads.coordinates) / len(roads.coordinates)
        self._scale = np.array(
            [_METERS_PER_DEGREE * math.cos(math.radians(mean_latitude)), _METERS_PER_DEGREE]
        )
        self._xy = np.array([(c.lon, c.lat) for c in roads.coordinates]) * self._scale
        self._nodes = STRtree(shapely.points(self._xy))
        self._roads = roads
        self._edge_tree: STRtree | None = None

    def source_nodes(self, footprint_wkt: str, max_distance_m: float) -> SourceNodes:
        """Kaynak düğümler: alan içindekiler, yoksa alandan geçen kenarların uçları, yoksa en yakın.

        Üçüncü kademe ``max_distance_m`` içindeki en yakın düğüm(ler)dir. İkinci kademe D-069:
        köyün içinden düğümsüz uzun bir yol geçiyorsa (OSM'de kavşak yok) çıkışlar o yolun iki
        yönünden sayılır; 1 km ötedeki rastgele bir kavşaktan değil.
        """
        area = self._metric(wkt.loads(footprint_wkt))
        inside = self._nodes.query(area, predicate="intersects")
        if len(inside):
            return SourceNodes(frozenset(int(i) for i in inside), inside=True)
        crossing = self._edges().query(area, predicate="intersects")
        if len(crossing):
            edges = self._roads.network.edges
            ends = frozenset(node for i in crossing.tolist() for node in (edges[i].u, edges[i].v))
            return SourceNodes(ends, inside=False)
        nearest = self._nodes.query_nearest(area, max_distance=max_distance_m)
        return SourceNodes(frozenset(int(i) for i in nearest), inside=False)

    def nearest_node(
        self, footprint_wkt: str, max_distance_m: float, excluded: frozenset[int]
    ) -> int | None:
        """Alana ``max_distance_m`` içindeki, ``excluded`` dışında kalan en yakın düğüm."""
        area = self._metric(wkt.loads(footprint_wkt))
        candidates = [
            int(i)
            for i in self._nodes.query(area, predicate="dwithin", distance=max_distance_m)
            if int(i) not in excluded
        ]
        if not candidates:
            return None
        distances = shapely.distance(area, shapely.points(self._xy[candidates]))
        return candidates[int(np.argmin(distances))]

    def nodes_within(self, point: Coordinate, radius_m: float) -> dict[int, float]:
        """Yarıçap içindeki düğümler ve metre cinsinden uzaklıkları."""
        center = np.array([point.lon, point.lat]) * self._scale
        indices = self._nodes.query(Point(center), predicate="dwithin", distance=radius_m)
        distances = np.hypot(*(self._xy[indices] - center).T)
        return dict(zip(indices.tolist(), distances.tolist(), strict=True))

    def crossing_roads(self, footprint_wkt: str, buffer_m: float, excluded: frozenset[str]) -> int:
        """Alanın tamponunun sınırını kesen, dışlanmayan sınıflardaki yol kenarı sayısı."""
        ring = self._metric(wkt.loads(footprint_wkt)).buffer(buffer_m).boundary
        hits = self._edges().query(ring, predicate="intersects")
        edges = self._roads.network.edges
        return sum(1 for i in hits.tolist() if edges[i].road_class not in excluded)

    def _edges(self) -> STRtree:
        if self._edge_tree is None:
            lines = [
                LineString([(c.lon * self._scale[0], c.lat * self._scale[1]) for c in line])
                for line in self._roads.geometries
            ]
            self._edge_tree = STRtree(lines)
        return self._edge_tree

    def _metric(self, geometry: BaseGeometry) -> BaseGeometry:
        scale = self._scale
        return shapely.transform(geometry, lambda coordinates: coordinates * scale)


class ShapelyNetworkGeometryFactory:
    """``NetworkGeometryFactory`` portu."""

    def build(self, roads: RoadData) -> NetworkGeometry:
        """Dizinleri kurar."""
        return ShapelyNetworkGeometry(roads)

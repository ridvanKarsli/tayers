"""Kesilmiş OSM dosyasından yol grafı (``RoadNetworkSource`` portu, pyosmium).

* Grafa yalnızca kapasite tablosundaki sınıflar (ve onlara eşlenen ``*_link`` vb.) girer.
* Düğümler kavşaklardır: iki yolun paylaştığı ya da bir yolun ucu olan OSM düğümleri. Aradaki
  şekil noktaları kenarın geometrisinde kalır; graf böylece birkaç kat küçülür.
* Kesitin dışında kalan (konumu olmayan) noktalarda yol bölünür.
* Şerit: ``lanes`` etiketi varsa kullanılır (çift yönlü yolda yarısı bir yöne sayılır); yoksa
  sınıftan varsayılır. Kapasite = sınıfın şerit başına kapasitesi × yöndeki şerit sayısı.
* Kasaba ve şehir noktaları (``place=town|city``) ilçe merkezi adayı olarak okunur.
"""

from __future__ import annotations

import math
import re
from array import array
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import numpy as np
import osmium

from tayers_analysis.access.application.ports import RoadData
from tayers_analysis.access.domain.road_network import RoadEdge, RoadNetwork
from tayers_analysis.shared.application.config import RoadGraph
from tayers_analysis.shared.application.errors import InputDataError
from tayers_analysis.shared.domain.geo import Coordinate
from tayers_analysis.shared.domain.naming import normalize_settlement_name

_EARTH_RADIUS_M: Final = 6_371_008.8


_TOWN_TYPES: Final = frozenset({"town", "city"})


_FIRST_INTEGER: Final = re.compile(r"\d+")


_ONEWAY_VALUES: Final = frozenset({"yes", "1", "true", "-1"})


@dataclass(slots=True)
class _Way:
    osm_id: int
    road_class: str
    lanes_tag: int | None
    oneway: bool
    is_track: bool
    refs: array[int] = field(default_factory=lambda: array("q"))
    lons: array[float] = field(default_factory=lambda: array("d"))
    lats: array[float] = field(default_factory=lambda: array("d"))


class PyosmiumRoadReader:
    """Yol grafını kurar."""

    def read(self, path: Path, rules: RoadGraph) -> RoadData:
        """Graf, kenar geometrileri ve ilçe merkezi adayları."""
        ways, towns, ignored = _read_ways(path, rules)
        junctions = _junctions(ways)
        builder = _GraphBuilder(rules)
        for way in ways:
            builder.add(way, junctions)
        return RoadData(
            network=RoadNetwork(builder.osm_node_ids, builder.edges),
            coordinates=builder.coordinates,
            geometries=builder.geometries,
            towns=towns,
            ignored_ways=ignored,
        )


def _read_ways(path: Path, rules: RoadGraph) -> tuple[list[_Way], dict[str, Coordinate], int]:
    ways: list[_Way] = []
    towns: dict[str, Coordinate] = {}
    ignored = 0
    processor = (
        osmium.FileProcessor(str(path), osmium.osm.NODE | osmium.osm.WAY)
        .with_locations()
        .with_filter(osmium.filter.KeyFilter("highway", "place"))
    )
    unpaved = frozenset(rules.unpaved_surfaces)
    try:
        for element in processor:
            if isinstance(element, osmium.osm.Node):
                _add_town(element, towns)
                continue
            if not isinstance(element, osmium.osm.Way) or "highway" not in element.tags:
                continue
            road_class = rules.road_class(element.tags.get("highway") or "")
            if road_class is None:
                ignored += 1
                continue
            way = _Way(
                osm_id=element.id,
                road_class=road_class,
                lanes_tag=_lanes(element.tags.get("lanes")),
                oneway=(element.tags.get("oneway") or "") in _ONEWAY_VALUES,
                is_track=road_class == "track" or element.tags.get("surface") in unpaved,
            )
            for ref in element.nodes:
                location = ref.location
                way.refs.append(ref.ref)
                way.lons.append(location.lon if location.valid() else math.nan)
                way.lats.append(location.lat if location.valid() else math.nan)
            ways.append(way)
    except RuntimeError as error:
        raise InputDataError(f"OSM kesiti okunamadı ({path.name}): {error}") from error
    return ways, towns, ignored


def _add_town(node: osmium.osm.Node, towns: dict[str, Coordinate]) -> None:
    name = node.tags.get("name")
    if node.tags.get("place") in _TOWN_TYPES and name and node.location.valid():
        towns.setdefault(
            normalize_settlement_name(name), Coordinate(node.location.lon, node.location.lat)
        )


def _lanes(value: str | None) -> int | None:
    match = _FIRST_INTEGER.search(value or "")
    lanes = int(match.group()) if match else 0
    return lanes if lanes > 0 else None


def _junctions(ways: list[_Way]) -> frozenset[int]:
    """Birden çok kez geçen düğümler ve yol uçları."""
    if not ways:
        return frozenset()
    refs = np.concatenate([np.frombuffer(w.refs, dtype=np.int64) for w in ways])
    values, counts = np.unique(refs, return_counts=True)
    shared = set(values[counts > 1].tolist())
    for way in ways:
        shared.add(way.refs[0])
        shared.add(way.refs[-1])
    return frozenset(shared)


class _GraphBuilder:
    def __init__(self, rules: RoadGraph) -> None:
        self._rules = rules
        self._index: dict[int, int] = {}
        self.osm_node_ids: list[int] = []
        self.coordinates: list[Coordinate] = []
        self.edges: list[RoadEdge] = []
        self.geometries: list[tuple[Coordinate, ...]] = []

    def add(self, way: _Way, junctions: frozenset[int]) -> None:
        lanes, assumed, capacity = self._capacity(way)
        for segment in _segments(way, junctions):
            (first_ref, *_), (last_ref, *_) = segment[0], segment[-1]
            if first_ref == last_ref:
                continue  # Tek kavşaklı halka: bağlantıya katkısı yok.
            points = tuple(Coordinate(lon, lat) for _, lon, lat in segment)
            length = _length_m(points)
            if length <= 0:
                continue
            self.edges.append(
                RoadEdge(
                    index=len(self.edges),
                    osm_way_id=way.osm_id,
                    u=self._node(first_ref, points[0]),
                    v=self._node(last_ref, points[-1]),
                    road_class=way.road_class,
                    length_m=length,
                    lanes=lanes,
                    lanes_assumed=assumed,
                    capacity_vph=capacity,
                    is_track=way.is_track,
                )
            )
            self.geometries.append(points)

    def _capacity(self, way: _Way) -> tuple[int, bool, int]:
        default = self._rules.capacity_by_class[way.road_class]
        per_lane = default.capacity_vph / default.lanes
        if way.lanes_tag is None:
            return default.lanes, True, default.capacity_vph
        lanes = way.lanes_tag if way.oneway else max(1, way.lanes_tag // 2)
        return lanes, False, max(1, round(per_lane * lanes))

    def _node(self, ref: int, point: Coordinate) -> int:
        if ref not in self._index:
            self._index[ref] = len(self.osm_node_ids)
            self.osm_node_ids.append(ref)
            self.coordinates.append(point)
        return self._index[ref]


def _segments(way: _Way, junctions: frozenset[int]) -> Iterator[list[tuple[int, float, float]]]:
    """Yolu kavşaklarda ve konumu olmayan noktalarda parçalara böler."""
    current: list[tuple[int, float, float]] = []
    for ref, lon, lat in zip(way.refs, way.lons, way.lats, strict=True):
        if math.isnan(lon):
            current = []  # Kesit dışı: bu noktada yol kopar.
            continue
        current.append((ref, lon, lat))
        if ref in junctions and len(current) > 1:
            if current[0][0] in junctions:
                yield current
            current = [(ref, lon, lat)]
        elif ref in junctions:
            current = [(ref, lon, lat)]


def _length_m(points: tuple[Coordinate, ...]) -> float:
    total = 0.0
    for a, b in zip(points, points[1:], strict=False):
        lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
        dlat, dlon = lat2 - lat1, math.radians(b.lon - a.lon)
        h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
        total += 2 * _EARTH_RADIUS_M * math.asin(math.sqrt(h))
    return total

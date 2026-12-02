"""Yol ağı grafı (Şartname Bölüm 7.2/1): yönsüz, kavşaklar düğüm, yol parçaları kenardır.

Düğümler yoğun tamsayı indeksleriyle (0..n-1) tutulur; OSM düğüm kimliği ayrıca saklanır. Bu,
akış hesaplarında sözlük yerine liste kullanmayı sağlar ve grafı G/Ç'den bağımsız tutar.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RoadEdge:
    """İki kavşak arasındaki yol parçası."""

    index: int
    osm_way_id: int
    u: int
    v: int
    road_class: str
    length_m: float
    lanes: int
    lanes_assumed: bool
    capacity_vph: int
    is_track: bool

    def __post_init__(self) -> None:
        if self.u == self.v:
            raise ValueError(f"Kenar kendine dönemez: {self.index}")
        if self.length_m <= 0 or self.lanes <= 0 or self.capacity_vph <= 0:
            raise ValueError(f"Kenarın uzunluğu, şeridi ve kapasitesi pozitif olmalı: {self.index}")

    def other(self, node: int) -> int:
        """Kenarın ``node`` dışındaki ucu."""
        if node == self.u:
            return self.v
        if node == self.v:
            return self.u
        raise ValueError(f"{node} düğümü {self.index} kenarının ucu değil.")


class RoadNetwork:
    """Değişmez yol grafı ve komşuluk listesi."""

    def __init__(self, osm_node_ids: Sequence[int], edges: Sequence[RoadEdge]) -> None:
        count = len(osm_node_ids)
        for position, edge in enumerate(edges):
            if edge.index != position:
                raise ValueError("Kenar indeksleri 0'dan başlayıp sırayla artmalı.")
            if not (0 <= edge.u < count and 0 <= edge.v < count):
                raise ValueError(f"Kenar {edge.index} olmayan bir düğüme bağlı.")
        self._osm_node_ids = tuple(osm_node_ids)
        self._edges = tuple(edges)
        adjacency: list[list[int]] = [[] for _ in range(count)]
        for edge in self._edges:
            adjacency[edge.u].append(edge.index)
            adjacency[edge.v].append(edge.index)
        self._adjacency = tuple(tuple(items) for items in adjacency)

    @property
    def node_count(self) -> int:
        """Düğüm sayısı."""
        return len(self._osm_node_ids)

    @property
    def edges(self) -> tuple[RoadEdge, ...]:
        """Tüm kenarlar (indeks sırasıyla)."""
        return self._edges

    def edge(self, index: int) -> RoadEdge:
        """İndeksteki kenar."""
        return self._edges[index]

    def incident(self, node: int) -> tuple[int, ...]:
        """Düğüme bağlı kenarların indeksleri."""
        return self._adjacency[node]

    def osm_node_id(self, node: int) -> int:
        """Düğümün OSM kimliği."""
        return self._osm_node_ids[node]

    def component(self, starts: Iterable[int]) -> frozenset[int]:
        """``starts`` düğümlerinden yol boyunca varılabilen bütün düğümler (bağlı bileşen)."""
        seen = set(starts)
        stack = list(seen)
        while stack:
            node = stack.pop()
            for index in self._adjacency[node]:
                other = self._edges[index].other(node)
                if other not in seen:
                    seen.add(other)
                    stack.append(other)
        return frozenset(seen)

    def nodes_on(self, road_classes: Iterable[str]) -> frozenset[int]:
        """Verilen sınıflardan en az bir yola bağlı düğümler."""
        wanted = frozenset(road_classes)
        return frozenset(node for e in self._edges if e.road_class in wanted for node in (e.u, e.v))

"""``NetworkSolver`` portunun scipy uygulaması (C ile yazılmış Dinic ve BFS).

Saf Python başvuru çözücüsüyle aynı modeli kurar: her düğüm iç/dış olarak bölünür, yönsüz her
kenar iki yaydır, süper kaynak ve süper hedef eklenir. Ağ, bir problemin alt grafı (``allowed``)
için bir kez hazırlanır; aynı yerleşimin akışları ve bağlantı denetimleri yalnızca kapasite
dizisini değiştirerek yeniden kurulur. ``limit`` için süper kaynağın önüne kapasitesi ``limit``
olan bir yay konur: akış o değere ulaşınca arama kendiliğinden biter.

Paralel kenarların (aynı iki kavşağı bağlayan iki yol) yayları seyrek matriste toplanır; akış
kenarlara geri dağıtılırken her kenara en fazla kendi kapasitesi kadar verilir.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
from scipy.sparse import coo_array, csr_array
from scipy.sparse.csgraph import breadth_first_order, maximum_flow

from tayers_analysis.access.domain.flow import INFINITE, Capacity, Flow, FlowSpec
from tayers_analysis.access.domain.road_network import RoadNetwork

_INT: Final = np.int32


class ScipyNetworkSolver:
    """Yol ağı için hızlı akış ve bağlantı çözücüsü."""

    def __init__(self, network: RoadNetwork) -> None:
        self._net = network
        edges = network.edges
        self._u = np.fromiter((e.u for e in edges), dtype=np.int64, count=len(edges))
        self._v = np.fromiter((e.v for e in edges), dtype=np.int64, count=len(edges))
        self._capacity = np.fromiter(
            (e.capacity_vph for e in edges), dtype=np.int64, count=len(edges)
        )
        self._prepared: _Prepared | None = None

    def max_flow(self, spec: FlowSpec, limit: int = INFINITE) -> Flow:
        """En büyük akış (``limit`` ile kesilir)."""
        prepared = self._prepare(spec)
        graph = prepared.graph(spec, self._capacity, min(limit, INFINITE))
        result = maximum_flow(graph, prepared.super_source, prepared.sink, method="dinic")
        return prepared.flow(int(result.flow_value), result.flow, spec, self._net)

    def connected(self, spec: FlowSpec) -> bool:
        """Kaynaklardan bir hedefe ulaşılabilir mi?"""
        prepared = self._prepare(spec)
        graph = prepared.graph(spec, self._capacity, INFINITE)
        reached = breadth_first_order(
            graph, prepared.super_source, directed=True, return_predecessors=False
        )
        return bool(np.any(reached == prepared.sink))

    def _prepare(self, spec: FlowSpec) -> _Prepared:
        key = (spec.sources, spec.targets, spec.allowed)
        if self._prepared is None or self._prepared.key != key:
            self._prepared = _Prepared.build(key, self._u, self._v, self._net.node_count)
        return self._prepared


@dataclass(frozen=True, slots=True)
class _Prepared:
    """Bir alt graf için yayların yapısı (kapasiteler hariç)."""

    key: tuple[frozenset[int], frozenset[int], frozenset[int]]
    nodes: np.ndarray  # Yerel indeks → küresel düğüm.
    local: np.ndarray  # Küresel düğüm → yerel indeks (-1: alt grafta değil).
    edges: np.ndarray  # Alt graftaki kenarların küresel indeksleri.
    rows: np.ndarray
    cols: np.ndarray
    terminal: np.ndarray  # Yerel düğüm kaynak ya da hedef mi?
    sources: np.ndarray  # Yerel indeksler.
    targets: np.ndarray
    pair_keys: np.ndarray  # Sıralı (küçük uç × n + büyük uç) anahtarları.
    pair_order: np.ndarray  # pair_keys sırasındaki kenarların ``edges`` içindeki konumu.

    @property
    def size(self) -> int:
        return 2 * len(self.nodes) + 3

    @property
    def super_source(self) -> int:
        return 2 * len(self.nodes)  # Önünde "limit" yayı olan kaynak.

    @property
    def source(self) -> int:
        return 2 * len(self.nodes) + 1

    @property
    def sink(self) -> int:
        return 2 * len(self.nodes) + 2

    @classmethod
    def build(
        cls,
        key: tuple[frozenset[int], frozenset[int], frozenset[int]],
        u: np.ndarray,
        v: np.ndarray,
        node_count: int,
    ) -> _Prepared:
        sources, targets, allowed = key
        nodes = np.array(sorted(allowed | sources | targets), dtype=np.int64)
        local = np.full(node_count, -1, dtype=np.int64)
        local[nodes] = np.arange(len(nodes))
        inside = (local[u] >= 0) & (local[v] >= 0)
        edges = np.nonzero(inside)[0]
        lu, lv = local[u[edges]], local[v[edges]]
        n = len(nodes)
        src = local[np.fromiter(sources, dtype=np.int64, count=len(sources))]
        tgt = local[np.fromiter(targets, dtype=np.int64, count=len(targets))]
        rows = np.concatenate(
            [
                2 * np.arange(n),
                2 * lu + 1,
                2 * lv + 1,
                np.full(len(src), 2 * n + 1),
                2 * tgt,
                [2 * n],
            ]
        )
        cols = np.concatenate(
            [
                2 * np.arange(n) + 1,
                2 * lv,
                2 * lu,
                2 * src,
                np.full(len(tgt), 2 * n + 2),
                [2 * n + 1],
            ]
        )
        terminal = np.zeros(n, dtype=bool)
        terminal[src] = True
        terminal[tgt] = True
        pair_keys = np.minimum(lu, lv) * n + np.maximum(lu, lv)
        order = np.argsort(pair_keys, kind="stable")
        return cls(
            key, nodes, local, edges, rows, cols, terminal, src, tgt, pair_keys[order], order
        )

    def graph(self, spec: FlowSpec, road_capacity: np.ndarray, limit: int) -> csr_array:
        """Kapasitelerle seyrek matris (engellenen kenar/düğümün kapasitesi 0)."""
        vertex = np.full(len(self.nodes), INFINITE, dtype=np.int64)
        if spec.unit_vertices:
            vertex[~self.terminal] = 1
            vertex[self._local_of(spec.capped_sources)] = 1
        blocked_nodes = self._local_of(spec.blocked_nodes)
        vertex[blocked_nodes] = 0
        if spec.capacity is Capacity.ROAD:
            edge = road_capacity[self.edges].copy()
        else:
            edge = np.ones(len(self.edges), dtype=np.int64)
        if spec.blocked_edges:
            blocked = np.isin(self.edges, np.fromiter(spec.blocked_edges, dtype=np.int64))
            edge[blocked] = 0
        data = np.concatenate(
            [
                vertex,
                edge,
                edge,
                np.full(len(self.sources), INFINITE),
                np.full(len(self.targets), INFINITE),
                [limit],
            ]
        ).astype(_INT)
        matrix = coo_array((data, (self.rows, self.cols)), shape=(self.size, self.size)).tocsr()
        matrix.eliminate_zeros()
        return matrix

    def flow(self, value: int, flows: csr_array, spec: FlowSpec, network: RoadNetwork) -> Flow:
        """Matristeki akışı kenarlara, kaynaklara ve hedeflere geri çevirir."""
        coo = flows.tocoo()
        positive = coo.data > 0
        rows, cols, amounts = coo.row[positive], coo.col[positive], coo.data[positive]
        result = Flow(value)
        for row, col, amount in zip(rows.tolist(), cols.tolist(), amounts.tolist(), strict=True):
            if row == self.source:
                result.source_flow[int(self.nodes[col // 2])] = amount
            elif col == self.sink:
                result.target_flow[int(self.nodes[row // 2])] = amount
            elif row % 2 == 1 and col % 2 == 0 and row // 2 != col // 2 and row < self.super_source:
                self._spread(
                    (row // 2, col // 2), amount, spec=spec, network=network, result=result
                )
        return result

    def _edges_between(self, a: int, b: int) -> list[int]:
        """İki yerel düğümü bağlayan kenarların küresel indeksleri (paralel olanlar dahil)."""
        key = min(a, b) * len(self.nodes) + max(a, b)
        left = int(np.searchsorted(self.pair_keys, key, side="left"))
        right = int(np.searchsorted(self.pair_keys, key, side="right"))
        return [int(i) for i in self.edges[self.pair_order[left:right]]]

    def _spread(
        self,
        pair: tuple[int, int],
        amount: int,
        *,
        spec: FlowSpec,
        network: RoadNetwork,
        result: Flow,
    ) -> None:
        """Yayın akışını paralel kenarlara, her birine en fazla kendi kapasitesi kadar dağıtır."""
        tail_node = int(self.nodes[pair[0]])
        for index in self._edges_between(*pair):
            if amount <= 0:
                return
            if index in spec.blocked_edges:
                continue
            edge = network.edge(index)
            share = min(amount, edge.capacity_vph if spec.capacity is Capacity.ROAD else 1)
            amount -= share
            signed = share if edge.u == tail_node else -share
            result.edge_flow[index] = result.edge_flow.get(index, 0) + signed

    def _local_of(self, nodes: frozenset[int]) -> np.ndarray:
        if not nodes:
            return np.empty(0, dtype=np.int64)
        local = self.local[np.fromiter(nodes, dtype=np.int64, count=len(nodes))]
        return local[local >= 0]

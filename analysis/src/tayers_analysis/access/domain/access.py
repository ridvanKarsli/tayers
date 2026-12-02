"""Çekirdek motor: bir yerleşimin güvenli bölgeye bağımsız çıkışları (Şartname Bölüm 7.2).

Afetten bağımsızdır; yalnızca yol grafını, kaynak düğümlerini (yerleşim) ve hedef düğümlerini
(güvenli bölge) bilir. Akış ve bağlantı soruları ``NetworkSolver`` portuyla sorulur.

* **Kenar-ayrık / düğüm-ayrık çıkış sayısı**: birim kapasiteli en büyük akış. Sınıflama düğüm-ayrık
  sayıyla yapılır; tek bir kavşak kapanınca ondan geçen bütün yollar birlikte kapanır.
* **Kritik kesit**: tek çıkış varsa, kapanınca bağlantıyı tümüyle koparan kenarlar (köprü) ve
  kavşaklar (eklem noktası).
* **Tek yol kapatma**: her çıkış yolunun ilk kenarı tek tek kapatılır, en kötü sonuç saklanır.
* **Darboğaz**: kenar kapasitesi araç/saat olan en büyük akış.
* **En iyi yol**: güvenli bölgeye en kısa yol.
* **Çıkış yolunun rotası** (D-071): akış ayrıştırmasının bulduğu k. yol en kısa yol değildir
  (100 km'yi aşabilir); gösterilen ve ölçülen rota, o çıkışın ilk kenarından sonra güvenli
  bölgeye **en kısa** devamdır. Sayı akıştan, rota en kısa yoldan gelir; rotalar birleşebilir.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass, replace

from tayers_analysis.access.domain.flow import Capacity, Flow, FlowSpec, NetworkSolver
from tayers_analysis.access.domain.road_network import RoadNetwork


@dataclass(frozen=True, slots=True)
class ExitPath:
    """Bir bağımsız çıkış yolu: kenarlar, geçilen düğümler ve yerleşimden çıkan ilk kenar."""

    edges: tuple[int, ...]
    nodes: tuple[int, ...]
    first_edge: int


@dataclass(frozen=True, slots=True)
class AccessResult:
    """Bir yerleşimin erişim ölçütleri (kenar ve düğüm indeksleriyle)."""

    edge_disjoint_exits: int
    node_disjoint_exits: int
    exits: tuple[ExitPath, ...]
    critical_edges: tuple[int, ...]
    critical_nodes: tuple[int, ...]
    worst_single_closure_exits: int
    bottleneck_capacity_vph: int
    best_path: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class AccessProblem:
    """Kaynaklar (yerleşim düğümleri), hedefler (güvenli bölge) ve aranacak alan."""

    sources: frozenset[int]
    targets: frozenset[int]
    allowed: frozenset[int]
    sources_outside: bool = False  # Kaynaklar yerleşim alanının dışında (D-069): birim kapasite.

    def __post_init__(self) -> None:
        if not self.sources:
            raise ValueError("En az bir kaynak düğümü gerekir.")

    def spec(self, **changes: object) -> FlowSpec:
        """Bu problemin akış tanımı (hedefler kaynaklardan arındırılır)."""
        base = FlowSpec(
            self.sources,
            self.targets - self.sources,
            self.allowed,
            capped_sources=self.sources if self.sources_outside else frozenset(),
        )
        return replace(base, **changes)  # type: ignore[arg-type]


class AccessAnalyzer:
    """Yol grafı üzerinde erişim ölçütlerini hesaplar (G/Ç yapmaz).

    ``max_counted_exits``: Çıkış sayıları bu değerde kesilir ("en az bu kadar"). Sınıflama 1-4
    çıkışla ilgilenir; kent merkezlerinde onlarca çıkışı kanıtlamak hesabı çok uzatır.
    """

    def __init__(self, network: RoadNetwork, solver: NetworkSolver, max_counted_exits: int) -> None:
        if max_counted_exits < 1:
            raise ValueError("max_counted_exits en az 1 olmalı.")
        self._net = network
        self._solver = solver
        self._limit = max_counted_exits

    def analyse(self, problem: AccessProblem) -> AccessResult:
        """Tüm ölçütler. Hedef yoksa ya da ulaşılamıyorsa çıkış sayıları 0'dır."""
        edge_disjoint = self._solver.max_flow(problem.spec(), self._limit).value
        node_flow = self._solver.max_flow(problem.spec(unit_vertices=True), self._limit)
        if node_flow.value == 0:
            return AccessResult(edge_disjoint, 0, (), (), (), 0, 0, ())
        exits = tuple(self.direction_route(problem, p) for p in self._decompose(node_flow, problem))
        first = exits[0]
        return AccessResult(
            edge_disjoint_exits=edge_disjoint,
            node_disjoint_exits=node_flow.value,
            exits=exits,
            critical_edges=self._critical_edges(problem, first) if edge_disjoint == 1 else (),
            critical_nodes=self._critical_nodes(problem, first) if node_flow.value == 1 else (),
            worst_single_closure_exits=min(
                self._solver.max_flow(
                    problem.spec(unit_vertices=True, blocked_edges=frozenset({path.first_edge})),
                    self._limit,
                ).value
                for path in exits
            ),
            bottleneck_capacity_vph=self._solver.max_flow(
                problem.spec(capacity=Capacity.ROAD)
            ).value,
            best_path=self._shortest_path(problem),
        )

    # -- yollar --------------------------------------------------------------------------

    def _decompose(self, flow: Flow, problem: AccessProblem) -> tuple[ExitPath, ...]:
        """Birim akışı kaynaktan hedefe giden ayrı yollara böler."""
        remaining = dict(flow.edge_flow)
        targets_left = dict(flow.target_flow)
        paths = []
        for source in sorted(flow.source_flow):
            for _ in range(flow.source_flow[source]):
                steps = self._walk(source, remaining, targets_left)
                if steps:
                    paths.append(_exit_path(steps, problem.sources))
        return tuple(paths)

    def _walk(
        self, start: int, remaining: dict[int, int], targets_left: dict[int, int]
    ) -> list[tuple[int, int]]:
        """Akışı izleyerek ``(kenar, varılan düğüm)`` listesi; hedefte biter."""
        current = start
        steps: list[tuple[int, int]] = []
        for _ in range(self._net.node_count + 1):
            if targets_left.get(current, 0) > 0:
                targets_left[current] -= 1
                return steps
            step = self._next_step(current, remaining)
            if step is None:
                return []  # pragma: no cover - korunumlu akışta oluşmaz.
            steps.append(step)
            current = step[1]
        return []  # pragma: no cover

    def _next_step(self, node: int, remaining: dict[int, int]) -> tuple[int, int] | None:
        for index in self._net.incident(node):
            amount = remaining.get(index, 0)
            edge = self._net.edge(index)
            if (amount > 0 and edge.u == node) or (amount < 0 and edge.v == node):
                remaining[index] = amount - 1 if amount > 0 else amount + 1
                return index, edge.other(node)
        return None

    # -- kritik kesit ve en kısa yol -----------------------------------------------------

    def _critical_nodes(self, problem: AccessProblem, path: ExitPath) -> tuple[int, ...]:
        terminals = problem.sources | problem.targets
        return tuple(
            node
            for node in path.nodes
            if node not in terminals
            and not self._solver.connected(problem.spec(blocked_nodes=frozenset({node})))
        )

    def _critical_edges(self, problem: AccessProblem, path: ExitPath) -> tuple[int, ...]:
        return tuple(
            edge
            for edge in path.edges
            if not self._solver.connected(problem.spec(blocked_edges=frozenset({edge})))
        )

    def _shortest_path(self, problem: AccessProblem) -> tuple[int, ...]:
        """Kaynaklardan en yakın hedefe en kısa yolun kenarları (Dijkstra)."""
        return self._dijkstra(problem.spec(), sorted(problem.sources))

    def direction_route(self, problem: AccessProblem, path: ExitPath) -> ExitPath:
        """Çıkışın ilk kenarına kadar akış yolu, sonrası o yönden hedefe en kısa yol (D-071).

        Yerleşim düğümleri kapalıdır: rota köyün içinden geçip başka bir çıkışa dönmez. En kısa
        devam bulunamazsa (kuramsal) akış yolu olduğu gibi kalır.
        """
        if path.first_edge not in path.edges:
            return path  # pragma: no cover - ilk kenar her zaman yolun üzerindedir.
        cut = path.edges.index(path.first_edge)
        prefix_edges, prefix_nodes = path.edges[: cut + 1], path.nodes[: cut + 1]
        start = prefix_nodes[-1]
        if start in problem.targets:
            return ExitPath(prefix_edges, prefix_nodes, path.first_edge)
        spec = problem.spec(blocked_nodes=frozenset(problem.sources))
        tail = self._dijkstra(spec, [start])
        if not tail:
            return path
        nodes = list(prefix_nodes)
        for edge in tail:
            nodes.append(self._net.edge(edge).other(nodes[-1]))
        return ExitPath(prefix_edges + tail, tuple(nodes), path.first_edge)

    def _dijkstra(self, spec: FlowSpec, starts: list[int]) -> tuple[int, ...]:
        """``starts``tan ``spec.targets``e en kısa yolun kenarları; yol yoksa boş."""
        distance = dict.fromkeys(starts, 0.0)
        via: dict[int, tuple[int, int]] = {}
        heap = [(0.0, node) for node in starts]
        while heap:
            length, node = heapq.heappop(heap)
            if length > distance[node]:
                continue
            if node in spec.targets:
                return _edges_back(via, node)
            for index in self._net.incident(node):
                edge = self._net.edge(index)
                other = edge.other(node)
                candidate = length + edge.length_m
                if spec.permits(other) and candidate < distance.get(other, float("inf")):
                    distance[other] = candidate
                    via[other] = (node, index)
                    heapq.heappush(heap, (candidate, other))
        return ()


def _exit_path(steps: list[tuple[int, int]], sources: frozenset[int]) -> ExitPath:
    edges = tuple(edge for edge, _ in steps)
    nodes = tuple(node for _, node in steps)
    first = next((edge for edge, node in steps if node not in sources), edges[0])
    return ExitPath(edges=edges, nodes=nodes, first_edge=first)


def _edges_back(via: dict[int, tuple[int, int]], node: int) -> tuple[int, ...]:
    edges = []
    while node in via:
        node, edge = via[node]
        edges.append(edge)
    return tuple(reversed(edges))

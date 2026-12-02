"""Çekirdek motor domain'i: akış, çıkış sayıları, kritik kesit, güvenli bölge, Cova.

Her erişim testi iki çözücüyle de çalışır (saf Python başvurusu ve scipy); ikisi aynı sonucu
vermek zorundadır. Şartname kabul ölçütü: "kenar-ayrık 2, düğüm-ayrık 1" durumu dahil.
"""

from collections.abc import Callable

import pytest

from tayers_analysis.access.domain.access import AccessAnalyzer, AccessProblem, ExitPath
from tayers_analysis.access.domain.audit import (
    AuditFlag,
    RoadCrossings,
    audit_exits,
    is_inconsistent,
    roads_unmapped,
)
from tayers_analysis.access.domain.cova import CovaRule, assess
from tayers_analysis.access.domain.flow import (
    Capacity,
    FlowSpec,
    NetworkSolver,
    PythonNetworkSolver,
)
from tayers_analysis.access.domain.road_network import RoadEdge, RoadNetwork
from tayers_analysis.access.domain.safe_zone import (
    SafeZoneCandidate,
    SafeZoneRules,
    SafeZoneTier,
    select_safe_zone,
)
from tayers_analysis.access.infrastructure.scipy_solver import ScipyNetworkSolver

SolverFactory = Callable[[RoadNetwork], NetworkSolver]
SOLVERS = pytest.mark.parametrize(
    "solver", [PythonNetworkSolver, ScipyNetworkSolver], ids=["python", "scipy"]
)


def network(*pairs: tuple[int, int] | tuple[int, int, int]) -> RoadNetwork:
    """``(u, v)`` ya da ``(u, v, kapasite)`` çiftlerinden ağ; düğüm kimliği = indeks + 1000."""
    edges = [
        RoadEdge(
            index=i,
            osm_way_id=100 + i,
            u=pair[0],
            v=pair[1],
            road_class="primary",
            length_m=100.0 * (i + 1),
            lanes=1,
            lanes_assumed=True,
            capacity_vph=pair[2] if len(pair) == 3 else 1000,
            is_track=False,
        )
        for i, pair in enumerate(pairs)
    ]
    count = max(max(p[0], p[1]) for p in pairs) + 1
    return RoadNetwork([1000 + n for n in range(count)], edges)


def analyse(  # noqa: PLR0913 - test yardımcısı
    solver: SolverFactory,
    net: RoadNetwork,
    sources: set[int],
    targets: set[int],
    *,
    limit: int = 10,
    allowed: set[int] | None = None,
):  # noqa: ANN201
    problem = AccessProblem(
        frozenset(sources),
        frozenset(targets),
        frozenset(range(net.node_count) if allowed is None else allowed),
    )
    return AccessAnalyzer(net, solver(net), limit).analyse(problem)


# Köy 0. İki yol (0-1, 0-2) 3 numaralı kavşakta birleşir, sonra iki yolla hedefe (6) gider.
BOW_TIE = ((0, 1), (0, 2), (1, 3), (2, 3), (3, 4), (3, 5), (4, 6), (5, 6))


@SOLVERS
def test_two_edge_disjoint_but_one_node_disjoint_exit(solver: SolverFactory) -> None:
    result = analyse(solver, network(*BOW_TIE), {0}, {6})

    assert (result.edge_disjoint_exits, result.node_disjoint_exits) == (2, 1)
    assert result.critical_nodes == (3,)  # Tek kavşak kapanınca köy kopar.
    assert result.critical_edges == ()  # Ama tek bir yol parçası koparmaz.
    assert result.worst_single_closure_exits == 1  # İlk kenar kapanınca diğer yol kalır.
    assert result.bottleneck_capacity_vph == 2000


@SOLVERS
def test_single_road_marks_every_bridge_and_cut_vertex(solver: SolverFactory) -> None:
    result = analyse(solver, network((0, 1), (1, 2), (2, 3)), {0}, {3})

    assert (result.edge_disjoint_exits, result.node_disjoint_exits) == (1, 1)
    assert result.critical_edges == (0, 1, 2)
    assert result.critical_nodes == (1, 2)
    assert result.worst_single_closure_exits == 0
    assert result.best_path == (0, 1, 2)
    (path,) = result.exits
    assert path.first_edge == 0


@SOLVERS
def test_two_independent_roads(solver: SolverFactory) -> None:
    result = analyse(solver, network((0, 1), (1, 3), (0, 2), (2, 3)), {0}, {3})

    assert (result.edge_disjoint_exits, result.node_disjoint_exits) == (2, 2)
    assert result.critical_edges == result.critical_nodes == ()
    assert result.worst_single_closure_exits == 1
    assert result.best_path == (0, 1)  # 100 + 200 m < 300 + 400 m


@SOLVERS
def test_parallel_roads_between_the_same_junctions(solver: SolverFactory) -> None:
    # İki paralel yol aynı kavşaktan (1) geçer: yol parçası kapanması koparmaz, kavşak koparır.
    result = analyse(solver, network((0, 1), (0, 1), (1, 2), (1, 2)), {0}, {2})

    assert (result.edge_disjoint_exits, result.node_disjoint_exits) == (2, 1)
    assert result.critical_edges == ()
    assert result.critical_nodes == (1,)


@SOLVERS
def test_unreachable_safe_zone_gives_zero_exits(solver: SolverFactory) -> None:
    result = analyse(solver, network((0, 1), (2, 3)), {0}, {3})

    assert (result.edge_disjoint_exits, result.node_disjoint_exits) == (0, 0)
    assert result.exits == result.best_path == ()
    assert result.bottleneck_capacity_vph == 0


@SOLVERS
def test_search_stays_inside_the_allowed_subgraph(solver: SolverFactory) -> None:
    net = network((0, 1), (1, 3), (0, 2), (2, 3))

    result = analyse(solver, net, {0}, {3}, allowed={0, 1, 3})  # 2 alt grafın dışında.

    assert result.node_disjoint_exits == 1


@SOLVERS
def test_paths_inside_the_village_do_not_count_as_separate_exits(solver: SolverFactory) -> None:
    # Köyün iki düğümü (0, 1) aynı yola (1-2) çıkıyor: tek çıkış.
    result = analyse(solver, network((0, 1), (1, 2), (2, 3)), {0, 1}, {3})

    assert result.node_disjoint_exits == 1
    assert result.exits[0].first_edge == 1  # Yerleşimden çıkan ilk kenar.


@SOLVERS
def test_bottleneck_is_the_smallest_cut(solver: SolverFactory) -> None:
    net = network((0, 1, 3000), (1, 2, 600), (1, 2, 400), (2, 3, 3000))

    assert analyse(solver, net, {0}, {3}).bottleneck_capacity_vph == 1000


@SOLVERS
def test_exit_counts_are_capped(solver: SolverFactory) -> None:
    spokes = [pair for leg in range(1, 6) for pair in ((0, leg), (leg, 6))]

    result = analyse(solver, network(*spokes), {0}, {6}, limit=3)

    assert (result.edge_disjoint_exits, result.node_disjoint_exits) == (3, 3)


@SOLVERS
def test_solver_connectivity_honours_blocked_nodes_and_edges(solver: SolverFactory) -> None:
    net = network(*BOW_TIE)
    every = frozenset(range(net.node_count))
    spec = FlowSpec(frozenset({0}), frozenset({6}), every)
    engine = solver(net)

    assert engine.connected(spec)
    assert not engine.connected(
        FlowSpec(frozenset({0}), frozenset({6}), every, blocked_nodes=frozenset({3}))
    )
    assert engine.connected(
        FlowSpec(frozenset({0}), frozenset({6}), every, blocked_edges=frozenset({0}))
    )
    assert engine.max_flow(spec, limit=1).value == 1
    assert (
        engine.max_flow(FlowSpec(frozenset({0}), frozenset({6}), every, Capacity.ROAD)).value
        == 2000
    )


def test_problem_and_spec_validation() -> None:
    with pytest.raises(ValueError, match="kaynak"):
        AccessProblem(frozenset(), frozenset({1}), frozenset())
    with pytest.raises(ValueError, match="ortak"):
        FlowSpec(frozenset({1}), frozenset({1}), frozenset())
    net = network((0, 1))
    with pytest.raises(ValueError, match="en az 1"):
        AccessAnalyzer(net, PythonNetworkSolver(net), 0)
    # Kaynak aynı zamanda hedefse hedeflerden çıkarılır: çıkış yok.
    problem = AccessProblem(frozenset({0}), frozenset({0}), frozenset({0, 1}))
    assert (
        AccessAnalyzer(net, PythonNetworkSolver(net), 5).analyse(problem).node_disjoint_exits == 0
    )


def test_road_network_validation_and_queries() -> None:
    net = network((0, 1), (1, 2))

    assert net.incident(1) == (0, 1)
    assert net.edge(0).other(0) == 1
    assert net.osm_node_id(2) == 1002
    assert net.nodes_on(["primary"]) == {0, 1, 2}
    assert net.nodes_on(["track"]) == frozenset()
    with pytest.raises(ValueError, match="ucu değil"):
        net.edge(0).other(2)
    with pytest.raises(ValueError, match="kendine"):
        RoadEdge(0, 1, 3, 3, "primary", 1.0, 1, True, 1, False)
    with pytest.raises(ValueError, match="pozitif"):
        RoadEdge(0, 1, 0, 1, "primary", 0.0, 1, True, 1, False)
    edge = RoadEdge(1, 1, 0, 1, "primary", 1.0, 1, True, 1, False)
    with pytest.raises(ValueError, match="sırayla"):
        RoadNetwork([1, 2], [edge])
    with pytest.raises(ValueError, match="olmayan"):
        RoadNetwork([1], [RoadEdge(0, 1, 0, 1, "primary", 1.0, 1, True, 1, False)])


# -- güvenli bölge ----------------------------------------------------------------------------

RULES = SafeZoneRules(min_distance_m=2000, max_forest_ratio=0.10, relaxed_max_forest_ratio=0.20)


def candidate(  # noqa: PLR0913
    node: int,
    *,
    distance: float = 3000,
    forest: float | None = 0.05,
    connecting: bool = True,
    fallback: bool = False,
    center: bool = False,
) -> SafeZoneCandidate:
    return SafeZoneCandidate(node, distance, forest, connecting, fallback, center)


def test_strict_tier_keeps_relaxed_nodes_as_targets_too() -> None:
    # D-073: sıkı düğüm varsa kademe "strict"tir ama ≤ %20 ormanlı düğümler de hedeftir.
    zone = select_safe_zone(
        [candidate(1), candidate(2, forest=0.15), candidate(3, distance=500)], RULES
    )

    assert (zone.tier, zone.nodes) == (SafeZoneTier.STRICT, {1, 2})


def test_relaxed_tier_raises_the_forest_threshold() -> None:
    zone = select_safe_zone([candidate(1, forest=0.15), candidate(2, forest=0.5)], RULES)

    assert (zone.tier, zone.nodes) == (SafeZoneTier.RELAXED, {1})


def test_district_tier_accepts_main_roads_near_the_district_center() -> None:
    zone = select_safe_zone(
        [
            candidate(1, forest=0.9),
            candidate(2, forest=None, connecting=False, fallback=True, center=True),
            candidate(3, forest=None, connecting=False, fallback=True, center=False),
        ],
        RULES,
    )

    assert (zone.tier, zone.nodes) == (SafeZoneTier.DISTRICT, {2})


def test_no_safe_zone_and_unknown_forest_data() -> None:
    zone = select_safe_zone([candidate(1, forest=None), candidate(2, connecting=False)], RULES)

    assert (zone.tier, zone.nodes) == (SafeZoneTier.NONE, frozenset())
    with pytest.raises(ValueError, match="Gevşetilmiş"):
        SafeZoneRules(2000, 0.2, 0.1)


# -- Cova ---------------------------------------------------------------------------------------

COVA = [
    CovaRule(1, 50, 1, 50),
    CovaRule(51, 300, 2, 150),
    CovaRule(301, 600, 3, 200),
    CovaRule(601, None, 4, None),
]


@pytest.mark.parametrize(
    ("households", "exits", "required", "deficit"),
    [
        (40, 1, 1, False),
        (120, 1, 2, True),
        (120, 2, 2, False),
        (310, 2, 3, True),
        (600, 3, 3, False),
        (900, 4, 4, False),
        (900, 3, 4, True),
        (40, 0, 1, True),
    ],
)
def test_cova_table(households: int, exits: int, required: int, deficit: bool) -> None:
    assessment = assess(households, exits, COVA)

    assert assessment is not None
    assert (assessment.required_exits, assessment.deficit) == (required, deficit)


def test_cova_household_limit_per_exit() -> None:
    # 290 hane, 2 çıkış: asgari karşılanır ama çıkış başına 145 ≤ 150.
    assert assess(290, 2, COVA) == assess(290, 2, COVA)
    over = assess(300, 2, [CovaRule(1, None, 2, 100)])
    assert over is not None
    assert over.deficit  # 150 hane/çıkış > 100
    assert assess(0, 1, COVA) is None


@SOLVERS
def test_sources_outside_the_settlement_keep_unit_capacity(solver: SolverFactory) -> None:
    # Köy, düğümsüz 0-1 yolunun ortasında (D-069). 1 bir kavşak: 1-2, 1-3 ve 1-4 hedefe gider;
    # 0'dan da 0-5 hedefe gider. Gerçek çıkış 2'dir (0 yönü ve 1 yönü), 1'in üç kolu değil.
    net = network((0, 1), (1, 2), (1, 3), (1, 4), (0, 5), (2, 6), (3, 6), (4, 6), (5, 6))
    every = frozenset(range(net.node_count))
    outside = AccessProblem(frozenset({0, 1}), frozenset({6}), every, sources_outside=True)
    inside = AccessProblem(frozenset({0, 1}), frozenset({6}), every)
    engine = AccessAnalyzer(net, solver(net), 10)

    assert engine.analyse(outside).node_disjoint_exits == 2
    assert engine.analyse(inside).node_disjoint_exits == 4  # Alan içi kaynaklar sınırsızdır.
    with pytest.raises(ValueError, match="alt kümesi"):
        FlowSpec(frozenset({0}), frozenset({6}), every, capped_sources=frozenset({1}))


@SOLVERS
def test_exit_route_is_the_shortest_continuation_in_that_direction(solver: SolverFactory) -> None:
    # Köy 0, hedef 5. 1'den hedefe kısa (1-5) ve uzun (1-3-5) yol var; akış uzun olanı seçmiş olsun.
    net = network((0, 1), (1, 5), (1, 3), (3, 5), (0, 2), (2, 5))
    every = frozenset(range(net.node_count))
    problem = AccessProblem(frozenset({0}), frozenset({5}), every)
    engine = AccessAnalyzer(net, solver(net), 10)
    detour = ExitPath(edges=(0, 2, 3), nodes=(1, 3, 5), first_edge=0)

    route = engine.direction_route(problem, detour)

    assert route.edges == (0, 1)  # 0-1, sonra 1-5
    assert route.nodes == (1, 5)
    assert route.first_edge == 0
    # analyse() de aynı kuralı uygular: her çıkışın rotası kendi yönünde en kısadır.
    result = engine.analyse(problem)
    assert {path.edges for path in result.exits} == {(0, 1), (4, 5)}


# -- bağımsız denetim ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("exits", "crossings", "expected"),
    [
        (None, RoadCrossings(0, 0, 0, 1, 0), ()),
        (2, RoadCrossings(2, 1, 0, 1, 3), ()),
        (3, RoadCrossings(2, 1, 0, 1, 3), (AuditFlag.EXITS_EXCEED_CROSSINGS,)),
        (1, RoadCrossings(6, 3, 0, 2, 3), (AuditFlag.FEW_EXITS_MANY_ROADS,)),
        (
            2,
            RoadCrossings(1, 0, 1, 1, 0),
            (
                AuditFlag.EXITS_EXCEED_CROSSINGS,
                AuditFlag.MANY_EXITS_FEW_ROADS,
                AuditFlag.ONLY_MINOR_ROADS,
            ),
        ),
        (2, RoadCrossings(2, 0, 1, 1, 0), (AuditFlag.ONLY_MINOR_ROADS,)),
        # Alanı yol kesmiyor: tek çıkış en yakın düğümden, çelişki değil (D-108); iki çelişki.
        (1, RoadCrossings(0, 0, 0, 0, 0), (AuditFlag.NO_OSM_ROAD, AuditFlag.LOCATION_DOUBT)),
        (1, RoadCrossings(0, 0, 0, 0, 2), (AuditFlag.NO_OSM_ROAD,)),
        (
            2,
            RoadCrossings(0, 0, 0, 1, 2),
            (
                AuditFlag.EXITS_EXCEED_CROSSINGS,
                AuditFlag.MANY_EXITS_FEW_ROADS,
                AuditFlag.ONLY_MINOR_ROADS,
                AuditFlag.NO_OSM_ROAD,
            ),
        ),
        # Konum denetimi (D-078): merkezde ne yol ne yapı varsa, çıkış sayısından bağımsız ve
        # değerlendirilmeyen yerleşimde de bayrak; yalnız toprak yol ya da yalnız yapı yeter.
        (1, RoadCrossings(2, 1, 1, 0, 0), (AuditFlag.LOCATION_DOUBT,)),
        (None, RoadCrossings(1, 0, 1, 0, 0), (AuditFlag.LOCATION_DOUBT,)),
        (1, RoadCrossings(2, 0, 2, 3, 0), ()),
        (None, RoadCrossings(0, 0, 0, 0, 2), ()),
    ],
)
def test_audit_flags(
    exits: int | None, crossings: RoadCrossings, expected: tuple[AuditFlag, ...]
) -> None:
    flags = audit_exits(exits, crossings)

    assert flags == expected
    assert is_inconsistent(flags) == (AuditFlag.EXITS_EXCEED_CROSSINGS in expected)


def test_roads_unmapped_only_for_evaluated_settlements_without_location_doubt() -> None:
    assert roads_unmapped(1, (AuditFlag.NO_OSM_ROAD,))
    assert not roads_unmapped(None, (AuditFlag.NO_OSM_ROAD,))
    assert not roads_unmapped(1, (AuditFlag.NO_OSM_ROAD, AuditFlag.LOCATION_DOUBT))
    assert not roads_unmapped(1, ())

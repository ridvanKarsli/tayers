"""Erişim sonuçları deposu: GERÇEK V1 şemasıyla (PostGIS)."""

from collections.abc import Mapping

import psycopg
import pytest

from tayers_analysis.access.application.ports import (
    AccessRecord,
    AccessResults,
    ExitPathRecord,
    RoadData,
)
from tayers_analysis.access.domain.road_network import RoadEdge, RoadNetwork
from tayers_analysis.access.domain.safe_zone import SafeZoneTier
from tayers_analysis.access.infrastructure.access_store import (
    PostgresAccessStore,
    edge_id_offset,
)
from tayers_analysis.settlements.application.ports import Footprint, SettlementRecord
from tayers_analysis.settlements.domain.settlement import MatchStatus, SettlementKind
from tayers_analysis.settlements.infrastructure.settlement_store import PostgresSettlementStore
from tayers_analysis.shared.application.errors import InputDataError, PublishHeldError
from tayers_analysis.shared.domain.geo import Coordinate
from tests.integration.conftest import TEST_DSN
from tests.integration.test_settlement_store import BOUNDARIES, SMALL

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(TEST_DSN is None, reason="TAYERS_TEST_DB_DSN tanımlı değil"),
]

POINTS = [Coordinate(28.1, 37.1), Coordinate(28.2, 37.1), Coordinate(28.3, 37.1)]
ROADS = RoadData(
    RoadNetwork(
        [501, 502, 503],
        [
            RoadEdge(0, 9001, 0, 1, "primary", 900.0, 1, True, 1500, False),
            RoadEdge(1, 9002, 1, 2, "track", 800.0, 1, True, 200, True),
        ],
    ),
    POINTS,
    [(POINTS[0], POINTS[1]), (POINTS[1], Coordinate(28.25, 37.12), POINTS[2])],
    {},
    0,
)


def _seed(dsn: str) -> list[int]:
    record = SettlementRecord(
        "Akçaalan",
        "Bodrum",
        "1",
        SettlementKind.NEIGHBOURHOOD,
        10,
        MatchStatus.EXACT,
        True,
        Coordinate(28.15, 37.15),
        Footprint(SMALL, 3),
        270,
        100,
    )
    PostgresSettlementStore(dsn).replace_province(BOUNDARIES, [record])
    return [site.settlement_id for site in PostgresAccessStore(dsn).settlements("Muğla")]


def _results(settlement_id: int, version: str = "v1") -> AccessResults:
    record = AccessRecord(
        settlement_id,
        SafeZoneTier.STRICT,
        2,
        1,
        3,
        0,
        (2,),
        (502,),
        (1, 2),
        200,
        100.0,
        270.0,
        2,
        True,
        (ExitPathRecord((1, 2), 1700.0, 0.25),),
        location_doubt=True,
        roads_unmapped=True,
    )
    return AccessResults("Muğla", ROADS, {2: SafeZoneTier.STRICT}, [record], version, "c1")


def test_reads_settlements_of_the_province(schema_dsn: str) -> None:
    (settlement_id,) = _seed(schema_dsn)

    (site,) = PostgresAccessStore(schema_dsn).settlements("Muğla")

    assert (site.settlement_id, site.name, site.district) == (settlement_id, "Akçaalan", "Bodrum")
    assert site.point == Coordinate(28.15, 37.15)
    assert site.footprint_wkt.startswith("MULTIPOLYGON")
    assert (site.population, site.households, site.is_rural) == (270, 100, True)
    assert PostgresAccessStore(schema_dsn).settlements("Aydın") == []


def test_writes_network_and_results_and_replaces_them_on_rerun(schema_dsn: str) -> None:
    (settlement_id,) = _seed(schema_dsn)
    store = PostgresAccessStore(schema_dsn)
    store.replace_results(_results(settlement_id, "v1"))

    written = store.replace_results(_results(settlement_id, "v2"))

    assert written == 1
    with psycopg.connect(schema_dsn) as connection:
        nodes = connection.execute(
            "SELECT id, is_safe_zone, safe_zone_tier FROM road_nodes ORDER BY id"
        ).fetchall()
        edges = connection.execute(
            "SELECT id, osm_id, from_node, to_node, is_track, ST_NPoints(geom) FROM road_edges "
            "ORDER BY id"
        ).fetchall()
        access = connection.execute(
            "SELECT data_version, safe_zone_status, edge_disjoint_exits, node_disjoint_exits, "
            "critical_edge_ids, critical_node_ids, best_path_ids, cova_deficit, location_doubt, "
            "roads_unmapped "
            "FROM settlement_access"
        ).fetchall()
        paths = connection.execute(
            "SELECT data_version, exit_no, edge_ids, length_m, track_ratio "
            "FROM settlement_exit_paths"
        ).fetchall()
    # Kenar kimlikleri il kaydırmasıyla yazılır (D-074): il_id * 2^32 + yerel kimlik.
    (province_id,) = _province_id(schema_dsn)
    base = edge_id_offset(province_id)
    assert nodes == [(501, False, None), (502, False, None), (503, True, "strict")]
    assert edges == [(base + 1, 9001, 501, 502, False, 2), (base + 2, 9002, 502, 503, True, 3)]
    assert access == [
        ("v2", "strict", 2, 1, [base + 2], [502], [base + 1, base + 2], True, True, True)
    ]
    assert paths == [
        ("v2", 1, [base + 1, base + 2], 1700.0, 0.25)
    ]  # Eski sürümün yolları erişim satırıyla silindi.


def _province_id(dsn: str) -> tuple[int]:
    with psycopg.connect(dsn) as connection:
        row = connection.execute(
            "SELECT id FROM admin_areas WHERE level = 'province' AND name = 'Muğla'"
        ).fetchone()
    assert row is not None
    return (int(row[0]),)


def test_another_province_keeps_the_first_ones_network(schema_dsn: str) -> None:
    (settlement_id,) = _seed(schema_dsn)
    store = PostgresAccessStore(schema_dsn)
    store.replace_results(_results(settlement_id))
    with psycopg.connect(schema_dsn) as connection:
        connection.execute(
            "INSERT INTO admin_areas (level, name, parent_id, geom) VALUES ('province', 'Aydın', "
            "NULL, ST_Multi(ST_GeomFromText(%s, 4326)))",
            ("POLYGON((27 37.5,28.5 37.5,28.5 38.5,27 38.5,27 37.5))",),
        )
        connection.commit()
    aydin = AccessResults("Aydın", ROADS, {}, [], "v1", "c1")

    store.replace_results(aydin)

    with psycopg.connect(schema_dsn) as connection:
        per_province = connection.execute(
            "SELECT p.name, count(*) FROM road_edges e JOIN admin_areas p ON p.id = e.province_id "
            "GROUP BY p.name ORDER BY p.name"
        ).fetchall()
        access = connection.execute("SELECT count(*) FROM settlement_access").fetchone()
    assert per_province == [("Aydın", 2), ("Muğla", 2)]
    assert access == (1,)  # Muğla'nın sonuçları durur.


def test_unknown_province_is_rejected(schema_dsn: str) -> None:
    _seed(schema_dsn)
    with pytest.raises(InputDataError, match="İl sınırları"):
        PostgresAccessStore(schema_dsn).replace_results(
            AccessResults("Yok", ROADS, {}, [], "v1", "c1")
        )


def test_rematching_keeps_identity_and_results_but_drops_vanished_settlements(
    schema_dsn: str,
) -> None:
    (settlement_id,) = _seed(schema_dsn)
    access = PostgresAccessStore(schema_dsn)
    access.replace_results(_results(settlement_id))
    store = PostgresSettlementStore(schema_dsn)
    same = _record("Akçaalan", "1", 10)
    moved = _record("Akçaalan (yeni ad)", "1", 11)  # aynı TÜİK kimliği, OSM yeri değişti
    hamlet = _record("Mezra", None, 12)

    store.replace_province(BOUNDARIES, [same, hamlet], "e1")
    store.replace_province(BOUNDARIES, [moved, hamlet], "e2")

    sites = {site.name: site.settlement_id for site in access.settlements("Muğla")}
    assert sites["Akçaalan (yeni ad)"] == settlement_id  # sayfa adresi değişmez
    with psycopg.connect(schema_dsn) as connection:
        assert connection.execute("SELECT count(*) FROM settlement_access").fetchone() == (1,)
    assert store.version("Muğla") == "e2"
    assert store.count("Muğla") == 2
    assert access.state("Muğla").match_version == "e2"
    assert access.state("Muğla").without_result == 1  # mezranın sonucu henüz yok

    store.replace_province(BOUNDARIES, [hamlet], "e3")  # köy artık yok

    with psycopg.connect(schema_dsn) as connection:
        assert connection.execute("SELECT count(*) FROM settlement_access").fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM settlement_exit_paths").fetchone() == (0,)
    assert [site.name for site in access.settlements("Muğla")] == ["Mezra"]


def test_osm_ids_can_swap_between_settlements(schema_dsn: str) -> None:
    store = PostgresSettlementStore(schema_dsn)
    store.replace_province(BOUNDARIES, [_record("A", "1", 10), _record("B", "2", 11)])

    store.replace_province(BOUNDARIES, [_record("A", "1", 11), _record("B", "2", 10)])

    with psycopg.connect(schema_dsn) as connection:
        rows = connection.execute("SELECT name, osm_id FROM settlements ORDER BY name").fetchall()
    assert rows == [("A", 11), ("B", 10)]


def test_review_failure_keeps_the_published_access_results(schema_dsn: str) -> None:
    (settlement_id,) = _seed(schema_dsn)
    access = PostgresAccessStore(schema_dsn)
    access.replace_results(_results(settlement_id))
    seen: list[tuple[dict[int, int | None], dict[int, int | None]]] = []

    def review(previous: Mapping[int, int | None], current: Mapping[int, int | None]) -> None:
        seen.append((dict(previous), dict(current)))
        raise PublishHeldError(["çok değişti"])

    with pytest.raises(PublishHeldError):
        access.replace_results(_results(settlement_id, "v2"), review)

    assert seen == [({settlement_id: 1}, {settlement_id: 1})]
    assert access.state("Muğla").versions == frozenset({("v1", "c1")})


def _record(name: str, code: str | None, osm_id: int) -> SettlementRecord:
    return SettlementRecord(
        name,
        "Bodrum",
        code,
        SettlementKind.NEIGHBOURHOOD if code else None,
        osm_id,
        MatchStatus.EXACT if code else MatchStatus.UNMATCHED,
        True,
        Coordinate(28.15, 37.15),
        Footprint(SMALL, 3),
        270 if code else None,
        100 if code else None,
    )

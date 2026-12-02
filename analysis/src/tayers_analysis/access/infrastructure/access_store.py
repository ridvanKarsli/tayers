"""``AccessStore`` portunun PostgreSQL/PostGIS uygulaması.

Yol ağı tabloları (``road_nodes``, ``road_edges``) il bazlıdır (D-074): her il kendi ağını
``province_id`` ile tutar, kenar kimliği ``il_id * 2^32 + yerel kimlik``tir; yerel kimlik
(``edge_record_id``) uygulama katmanında üretilir, il kaydırması yalnızca burada eklenir.
Sonuçlardaki kenar kimlikleri (``critical_edge_ids``, ``best_path_ids``, çıkış yolları) bu ağa
işaret eder. Bu yüzden ilin ağı yenilenirken ilin tüm erişim sonuçları da aynı işlemde silinir;
yarım kalan çalıştırma eski tutarlı durumu bozmaz (D-043). Çıkış yolları erişim satırına
bağlıdır ve onunla birlikte silinir (``ON DELETE CASCADE``). Büyük tablolar ``COPY`` ile yazılır.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Final

from tayers_analysis.access.application.ports import (
    AccessRecord,
    AccessResults,
    AccessState,
    ExitReview,
    RoadData,
    SettlementSite,
    edge_record_id,
)
from tayers_analysis.shared.application.errors import InputDataError
from tayers_analysis.shared.domain.geo import Coordinate
from tayers_analysis.shared.infrastructure.persistence.connection import transaction

_SETTLEMENTS_SQL: Final = """
    SELECT s.id, s.name, d.name, ST_X(s.point), ST_Y(s.point), ST_AsText(s.footprint),
           s.pop_registered, s.households_est, s.is_rural
      FROM settlements s
      JOIN admin_areas p ON p.id = s.province_id AND p.level = 'province'
      JOIN admin_areas d ON d.id = s.district_id
     WHERE p.name = %s
     ORDER BY s.id
"""


_INSERT_ACCESS_SQL: Final = """
    INSERT INTO settlement_access (
        settlement_id, data_version, config_version, safe_zone_status,
        edge_disjoint_exits, node_disjoint_exits, ucsb_style_exits,
        worst_single_closure_exits, critical_edge_ids, critical_node_ids, best_path_ids,
        bottleneck_capacity_vph, households_per_exit, pop_per_lane,
        cova_required_exits, cova_deficit, location_doubt, roads_unmapped, computed_at
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
"""


_PROVINCE_ID_SQL: Final = "SELECT id FROM admin_areas WHERE level = 'province' AND name = %s"


_PREVIOUS_EXITS_SQL: Final = """
    SELECT DISTINCT ON (a.settlement_id) a.settlement_id, a.node_disjoint_exits
      FROM settlement_access a
      JOIN settlements s ON s.id = a.settlement_id
     WHERE s.province_id = %s
     ORDER BY a.settlement_id, a.computed_at DESC
"""


_STATE_SQL: Final = """
    WITH ids AS (
        SELECT s.id FROM settlements s
          JOIN admin_areas p ON p.id = s.province_id AND p.level = 'province'
         WHERE p.name = %(province)s
    ), latest AS (
        SELECT DISTINCT ON (a.settlement_id) a.settlement_id, a.data_version, a.config_version
          FROM settlement_access a JOIN ids ON ids.id = a.settlement_id
         ORDER BY a.settlement_id, a.computed_at DESC
    )
    SELECT 'v', data_version, config_version, NULL::bigint FROM latest
     GROUP BY data_version, config_version
    UNION ALL
    SELECT 'missing', NULL, NULL, count(*)
      FROM ids LEFT JOIN latest ON latest.settlement_id = ids.id
     WHERE latest.settlement_id IS NULL
    UNION ALL
    SELECT 'match', version, NULL, NULL FROM province_results
     WHERE stage = 'settlements' AND province = %(province)s
"""

_EDGE_ID_SPAN: Final = 1 << 32


def edge_id_offset(province_id: int) -> int:
    """İlin kenar kimliği kaydırması (D-074)."""
    return province_id * _EDGE_ID_SPAN


class PostgresAccessStore:
    """Yerleşimleri okur, yol ağını ve erişim sonuçlarını yazar."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def settlements(self, province: str) -> list[SettlementSite]:
        """İlin yerleşimleri."""
        with transaction(self._dsn, "Yerleşimler okunamadı") as connection:
            rows = connection.execute(_SETTLEMENTS_SQL, (province,)).fetchall()
        return [
            SettlementSite(
                settlement_id=int(row[0]),
                name=str(row[1]),
                district=str(row[2]),
                point=Coordinate(float(row[3]), float(row[4])),
                footprint_wkt=str(row[5]),
                population=row[6],
                households=row[7],
                is_rural=bool(row[8]),
            )
            for row in rows
        ]

    def state(self, province: str) -> AccessState:
        """İlin kayıtlı sonuçlarının sürümleri ve eşleştirme sürümü."""
        with transaction(self._dsn, "Sonuç sürümleri okunamadı") as connection:
            rows = connection.execute(_STATE_SQL, {"province": province}).fetchall()
        return AccessState(
            versions=frozenset((str(r[1]), str(r[2])) for r in rows if r[0] == "v"),
            without_result=sum(int(r[3]) for r in rows if r[0] == "missing"),
            match_version=next((str(r[1]) for r in rows if r[0] == "match"), None),
        )

    def replace_results(self, results: AccessResults, review: ExitReview | None = None) -> int:
        """Ağı ve sonuçları tek işlemde yeniler; ``review`` hata verirse hiçbir şey değişmez."""
        with transaction(self._dsn, "Erişim sonuçları kaydedilemedi") as connection:
            found = connection.execute(_PROVINCE_ID_SQL, (results.province,)).fetchone()
            if found is None:
                raise InputDataError(f"İl sınırları yüklenmemiş: {results.province}")
            province_id = int(found[0])
            offset = edge_id_offset(province_id)
            if review is not None:
                previous = {
                    int(settlement): exits
                    for settlement, exits in connection.execute(
                        _PREVIOUS_EXITS_SQL, (province_id,)
                    ).fetchall()
                }
                review(previous, {r.settlement_id: r.node_disjoint_exits for r in results.records})
            # İlin kenar kimlikleri değişeceği için ilin ağa bağlı tüm sonuçları geçersizdir.
            connection.execute(
                "DELETE FROM settlement_access WHERE settlement_id IN "
                "(SELECT id FROM settlements WHERE province_id = %s)",
                (province_id,),
            )
            connection.execute("DELETE FROM road_edges WHERE province_id = %s", (province_id,))
            connection.execute("DELETE FROM road_nodes WHERE province_id = %s", (province_id,))
            with connection.cursor() as cursor:
                with cursor.copy(
                    "COPY road_nodes (province_id, id, geom, is_safe_zone, safe_zone_tier) "
                    "FROM STDIN"
                ) as copy:
                    for row in _node_rows(results):
                        copy.write_row((province_id, *row))
                with cursor.copy(
                    "COPY road_edges (province_id, id, osm_id, from_node, to_node, road_class, "
                    "length_m, lanes, lanes_assumed, capacity_vph, is_track, geom) FROM STDIN"
                ) as copy:
                    for edge, row in zip(
                        results.roads.network.edges, _edge_rows(results.roads), strict=True
                    ):
                        copy.write_row((province_id, offset + edge_record_id(edge.index), *row[1:]))
                cursor.executemany(
                    _INSERT_ACCESS_SQL,
                    [_access_row(r, results, offset) for r in results.records],
                )
                with cursor.copy(
                    "COPY settlement_exit_paths (settlement_id, data_version, config_version, "
                    "exit_no, edge_ids, length_m, track_ratio) FROM STDIN"
                ) as copy:
                    for row in _exit_path_rows(results, offset):
                        copy.write_row(row)
        return len(results.records)


def _node_rows(results: AccessResults) -> Iterable[tuple[object, ...]]:
    network = results.roads.network
    for node, point in enumerate(results.roads.coordinates):
        tier = results.safe_tiers.get(node)
        yield (
            network.osm_node_id(node),
            f"SRID=4326;POINT({point.lon} {point.lat})",
            tier is not None,
            tier.value if tier is not None else None,
        )


def _edge_rows(roads: RoadData) -> Iterable[tuple[object, ...]]:
    network = roads.network
    for edge, line in zip(network.edges, roads.geometries, strict=True):
        yield (
            edge_record_id(edge.index),
            edge.osm_way_id,
            network.osm_node_id(edge.u),
            network.osm_node_id(edge.v),
            edge.road_class,
            edge.length_m,
            edge.lanes,
            edge.lanes_assumed,
            edge.capacity_vph,
            edge.is_track,
            _linestring(line),
        )


def _exit_path_rows(results: AccessResults, offset: int) -> Iterable[tuple[object, ...]]:
    for record in results.records:
        for number, path in enumerate(record.exit_paths, start=1):
            yield (
                record.settlement_id,
                results.data_version,
                results.config_version,
                number,
                [offset + e for e in path.edge_ids],
                path.length_m,
                path.track_ratio,
            )


def _linestring(points: Sequence[Coordinate]) -> str:
    return "SRID=4326;LINESTRING(" + ",".join(f"{p.lon} {p.lat}" for p in points) + ")"


def _access_row(record: AccessRecord, results: AccessResults, offset: int) -> tuple[object, ...]:
    return (
        record.settlement_id,
        results.data_version,
        results.config_version,
        record.safe_zone_status.value,
        record.edge_disjoint_exits,
        record.node_disjoint_exits,
        record.ucsb_style_exits,
        record.worst_single_closure_exits,
        [offset + e for e in record.critical_edge_ids],
        list(record.critical_node_ids),
        [offset + e for e in record.best_path_ids],
        record.bottleneck_capacity_vph,
        record.households_per_exit,
        record.pop_per_lane,
        record.cova_required_exits,
        record.cova_deficit,
        record.location_doubt,
        record.roads_unmapped,
    )

"""``FireStore`` portunun PostgreSQL/PostGIS uygulaması.

Okuma: yerleşimler, en son çekirdek motor sonucu ve çıkış yollarının yalnızca ilk kısmı (koridor
uzunluğunu aşan kenarlar veritabanında elenir). Kenar çizgileri yerleşimden dışarı doğru uç uca
eklenir; kenarın kayıtlı yönü yolun yönüyle aynı olmak zorunda değildir.

Yazma: bir ilin ölçümleri silinip yeniden yazılır ve aynı işlemde bütün illerin puanları
yenilenir (D-043 ile aynı anlam: yarım kalan çalıştırma eski tutarlı durumu bozmaz). İşlem bir
danışma kilidiyle (advisory lock) sıraya girer; eşzamanlı iki il birbirinin satırlarını görerek
sıralanır.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from typing import Final

from psycopg.types.json import Jsonb
from shapely import wkt

from tayers_analysis.fire.application.ports import (
    ExposureBatch,
    ExposureRecord,
    FireSite,
    FireState,
    RescoreResult,
    Review,
    Scorer,
)
from tayers_analysis.fire.domain.risk import RiskInputs
from tayers_analysis.shared.domain.geo import Coordinate
from tayers_analysis.shared.infrastructure.persistence.connection import transaction

_SITES_SQL: Final = """
    SELECT DISTINCT ON (s.id)
           s.id, s.name, d.name, ST_X(s.point), ST_Y(s.point), ST_AsText(s.footprint),
           s.pop_registered, a.node_disjoint_exits, a.bottleneck_capacity_vph, a.data_version
      FROM settlements s
      JOIN admin_areas p ON p.id = s.province_id AND p.level = 'province'
      JOIN admin_areas d ON d.id = s.district_id
      JOIN settlement_access a ON a.settlement_id = s.id
     WHERE p.name = %s
     ORDER BY s.id, a.computed_at DESC
"""


_PATHS_SQL: Final = """
    WITH latest AS (
        SELECT DISTINCT ON (settlement_id) settlement_id, data_version, config_version
          FROM settlement_access
         WHERE settlement_id = ANY(%(ids)s)
         ORDER BY settlement_id, computed_at DESC
    ), steps AS (
        SELECT p.settlement_id, p.exit_no, u.ord, e.geom,
               sum(e.length_m) OVER (
                   PARTITION BY p.settlement_id, p.exit_no ORDER BY u.ord
               ) - e.length_m AS before_m
          FROM latest l
          JOIN settlement_exit_paths p USING (settlement_id, data_version, config_version)
          CROSS JOIN LATERAL unnest(p.edge_ids) WITH ORDINALITY AS u(edge_id, ord)
          JOIN road_edges e ON e.id = u.edge_id
    )
    SELECT settlement_id, exit_no, ST_AsText(geom)
      FROM steps
     WHERE before_m < %(length)s
     ORDER BY settlement_id, exit_no, ord
"""


_INSERT_SQL: Final = """
    INSERT INTO fire_exposure (
        settlement_id, data_version, config_version, forest_ratio_1km, forest_contact,
        forest_near_edge, exit_forest_ratio, forest_exits, non_forest_exits, pop_per_capacity,
        fires_10y_count, fires_10y_density, burned_ha_10y, exit_forest_ratios, history_cutoff,
        computed_at
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
"""


_RISK_INPUTS_SQL: Final = """
    SELECT DISTINCT ON (f.settlement_id)
           f.settlement_id, f.forest_exits + f.non_forest_exits, f.exit_forest_ratio,
           a.cova_deficit, f.forest_ratio_1km, f.fires_10y_count
      FROM fire_exposure f
      JOIN LATERAL (
          SELECT cova_deficit
            FROM settlement_access
           WHERE settlement_id = f.settlement_id
           ORDER BY computed_at DESC
           LIMIT 1
      ) a ON TRUE
     WHERE f.config_version = %s AND f.forest_contact AND f.non_forest_exits IS NOT NULL
     ORDER BY f.settlement_id, f.computed_at DESC
"""


_PROVINCES_SQL: Final = """
    SELECT DISTINCT p.name
      FROM settlement_access a
      JOIN settlements s ON s.id = a.settlement_id
      JOIN admin_areas p ON p.id = s.province_id AND p.level = 'province'
     ORDER BY p.name
"""


_STATE_SQL: Final = """
    WITH ids AS (
        SELECT s.id
          FROM settlements s
          JOIN admin_areas p ON p.id = s.province_id AND p.level = 'province'
         WHERE p.name = %s
    ), access AS (
        SELECT DISTINCT ON (a.settlement_id) a.settlement_id, a.data_version
          FROM settlement_access a JOIN ids ON ids.id = a.settlement_id
         ORDER BY a.settlement_id, a.computed_at DESC
    ), fire AS (
        SELECT DISTINCT ON (f.settlement_id)
               f.settlement_id, f.data_version, f.config_version, f.history_cutoff
          FROM fire_exposure f JOIN ids ON ids.id = f.settlement_id
         ORDER BY f.settlement_id, f.computed_at DESC
    )
    SELECT 'access', a.data_version, NULL, NULL, count(*) FROM access a GROUP BY a.data_version
    UNION ALL
    SELECT 'fire', f.data_version, f.config_version, f.history_cutoff, count(*)
      FROM fire f GROUP BY f.data_version, f.config_version, f.history_cutoff
    UNION ALL
    SELECT 'missing', NULL, NULL, NULL, count(*)
      FROM access a LEFT JOIN fire f USING (settlement_id) WHERE f.settlement_id IS NULL
"""


_PREVIOUS_CLASSES_SQL: Final = """
    SELECT DISTINCT ON (settlement_id) settlement_id, risk_class
      FROM fire_exposure
     WHERE settlement_id = ANY(%s) AND config_version = %s
     ORDER BY settlement_id, computed_at DESC
"""


_LOCK_SQL: Final = "SELECT pg_advisory_xact_lock(hashtext('tayers.fire_exposure'))"


_SAVE_SCORES_SQL: Final = """
    UPDATE fire_exposure f
       SET risk_score = u.score, risk_class = u.risk_class, risk_components = u.components
      FROM unnest(%s::bigint[], %s::double precision[], %s::text[], %s::jsonb[])
           AS u(id, score, risk_class, components)
     WHERE f.settlement_id = u.id AND f.config_version = %s
"""


Point = tuple[float, float]


class PostgresFireStore:
    """Yangın modülünün okuma ve yazma işlemleri."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def sites(self, province: str, path_length_m: float) -> list[FireSite]:
        """İlin çekirdek motorda işlenmiş yerleşimleri ve çıkış yollarının ilk kısmı."""
        with transaction(self._dsn, "Yerleşimler okunamadı") as connection:
            rows = connection.execute(_SITES_SQL, (province,)).fetchall()
            ids = [int(row[0]) for row in rows]
            path_rows = connection.execute(
                _PATHS_SQL, {"ids": ids, "length": path_length_m}
            ).fetchall()
        lines: dict[int, dict[int, list[list[Point]]]] = defaultdict(lambda: defaultdict(list))
        for settlement, exit_no, line in path_rows:
            lines[int(settlement)][int(exit_no)].append(
                [(float(x), float(y)) for x, y in wkt.loads(line).coords]
            )
        sites = []
        for row in rows:
            settlement = int(row[0])
            origin = (float(row[3]), float(row[4]))
            paths = tuple(
                tuple(Coordinate(x, y) for x, y in stitch(edges, origin))
                for _, edges in sorted(lines.get(settlement, {}).items())
            )
            sites.append(
                FireSite(
                    settlement_id=settlement,
                    name=str(row[1]),
                    district=str(row[2]),
                    point=Coordinate(*origin),
                    footprint_wkt=str(row[5]),
                    population=row[6],
                    node_disjoint_exits=row[7],
                    bottleneck_capacity_vph=row[8],
                    exit_paths=paths,
                    access_data_version=str(row[9]),
                )
            )
        return sites

    def computed_provinces(self) -> list[str]:
        """Çekirdek motor sonucu olan iller (ada göre)."""
        with transaction(self._dsn, "İller okunamadı") as connection:
            return [str(row[0]) for row in connection.execute(_PROVINCES_SQL).fetchall()]

    def state(self, province: str) -> FireState:
        """İlin kayıtlı sonuçlarının sürümleri."""
        with transaction(self._dsn, "Sonuç sürümleri okunamadı") as connection:
            rows = connection.execute(_STATE_SQL, (province,)).fetchall()
        access = frozenset(str(r[1]) for r in rows if r[0] == "access")
        fire = frozenset((str(r[1]), str(r[2]), r[3]) for r in rows if r[0] == "fire")
        missing = sum(int(r[4]) for r in rows if r[0] == "missing")
        return FireState(access, fire, missing)

    def save_and_rescore(
        self, batch: ExposureBatch, scorer: Scorer, review: Review | None = None
    ) -> RescoreResult:
        """İlin ölçümlerini yeniler ve bütün puanları tek işlemde yeniden hesaplar.

        ``review`` hata verirse işlem geri alınır: ne ölçümler ne puanlar değişir.
        """
        ids = [record.settlement_id for record in batch.records]
        with transaction(self._dsn, "Yangın sonuçları kaydedilemedi") as connection:
            connection.execute(_LOCK_SQL)
            previous = {
                int(settlement): str(risk_class)
                for settlement, risk_class in connection.execute(
                    _PREVIOUS_CLASSES_SQL, (ids, batch.config_version)
                ).fetchall()
                if risk_class is not None
            }
            connection.execute("DELETE FROM fire_exposure WHERE settlement_id = ANY(%s)", (ids,))
            with connection.cursor() as cursor:
                cursor.executemany(_INSERT_SQL, [_row(r, batch) for r in batch.records])
            rows = connection.execute(_RISK_INPUTS_SQL, (batch.config_version,)).fetchall()
            inputs = [_inputs(row) for row in rows]
            scores = scorer(inputs)
            ordered = list(scores)
            connection.execute(
                _SAVE_SCORES_SQL,
                (
                    ordered,
                    [scores[i].score for i in ordered],
                    [scores[i].risk_class for i in ordered],
                    [Jsonb(scores[i].breakdown.as_dict()) for i in ordered],
                    batch.config_version,
                ),
            )
            if review is not None:
                own = set(ids)
                review(previous, {i: score.risk_class for i, score in scores.items() if i in own})
        return RescoreResult(len(inputs), scores)


def _inputs(row: tuple[object, ...]) -> RiskInputs:
    settlement, exits, exit_ratio, deficit, contact, count = row
    return RiskInputs(
        settlement_id=int(str(settlement)),
        exits=int(str(exits)),
        exit_forest_ratio=_float(exit_ratio),
        capacity_deficit=None if deficit is None else bool(deficit),
        forest_contact_ratio=_float(contact),
        fire_history_count=None if count is None else int(str(count)),
    )


def _float(value: object) -> float | None:
    return None if value is None else float(str(value))


def stitch(edges: Sequence[Sequence[Point]], origin: Point) -> list[Point]:
    """Kenar çizgilerini sırayla uç uca ekler; her kenar bir öncekinin bittiği uçtan başlar.

    İlk kenarın yönü ikinci kenara bağlandığı uçtan, tek kenarlı yolda yerleşime yakın uçtan
    belirlenir. Koordinatlar eşitlikle değil en yakın uçla eşleştirilir (yuvarlama payı).
    """
    if not edges:
        return []
    first = list(edges[0])
    if len(edges) > 1:
        following = edges[1]
        start_gap = min(_gap(first[0], following[0]), _gap(first[0], following[-1]))
        end_gap = min(_gap(first[-1], following[0]), _gap(first[-1], following[-1]))
        if start_gap < end_gap:
            first.reverse()
    elif _gap(first[-1], origin) < _gap(first[0], origin):
        first.reverse()
    line = first
    for edge in edges[1:]:
        points = list(edge)
        if _gap(points[-1], line[-1]) < _gap(points[0], line[-1]):
            points.reverse()
        line.extend(points[1:])
    return line


def _gap(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _row(record: ExposureRecord, batch: ExposureBatch) -> tuple[object, ...]:
    return (
        record.settlement_id,
        batch.data_version,
        batch.config_version,
        record.forest_ratio_1km,
        record.forest_contact,
        record.forest_near_edge,
        record.exit_forest_ratio,
        record.forest_exits,
        record.non_forest_exits,
        record.pop_per_capacity,
        record.fires_10y_count,
        record.fires_10y_density,
        record.burned_ha_10y,
        list(record.exit_forest_ratios),
        batch.history_cutoff,
    )

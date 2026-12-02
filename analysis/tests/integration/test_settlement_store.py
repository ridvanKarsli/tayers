"""Yerleşim deposu, iş kaydı ve arşiv kataloğu: GERÇEK V1 şemasıyla (PostGIS)."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import PurePosixPath

import psycopg
import pytest

from tayers_analysis.archive.domain.archive import ArchiveEntry
from tayers_analysis.archive.infrastructure.archive_registry import PostgresArchiveRegistry
from tayers_analysis.settlements.application.ports import Footprint, SettlementRecord
from tayers_analysis.settlements.domain.settlement import MatchStatus, SettlementKind
from tayers_analysis.settlements.infrastructure.settlement_store import PostgresSettlementStore
from tayers_analysis.shared.application.errors import DataStoreError, DataStoreUnavailableError
from tayers_analysis.shared.application.ports import AdminBoundaries
from tayers_analysis.shared.domain.geo import BoundingBox, Coordinate
from tayers_analysis.shared.infrastructure.persistence.job_log import PostgresJobLog
from tests.integration.conftest import TEST_DSN

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(TEST_DSN is None, reason="TAYERS_TEST_DB_DSN tanımlı değil"),
]

SQUARE = "MULTIPOLYGON (((28 37, 29 37, 29 38, 28 38, 28 37)))"
SMALL = "MULTIPOLYGON (((28.1 37.1, 28.2 37.1, 28.2 37.2, 28.1 37.1)))"


class WktBoundary:
    def __init__(self, wkt: str) -> None:
        self.wkt = wkt

    def contains(self, point: Coordinate) -> bool:
        return True

    def is_near(self, point: Coordinate) -> bool:
        return True

    @property
    def bounds(self) -> BoundingBox:
        return BoundingBox(28, 37, 29, 38)


BOUNDARIES = AdminBoundaries(
    "Muğla", WktBoundary(SQUARE), {"Bodrum": WktBoundary(SQUARE), "Milas": WktBoundary(SQUARE)}
)


def settlement(
    name: str,
    osm_id: int,
    tuik: str | None = "1",
    district: str = "Bodrum",
    kind: SettlementKind = SettlementKind.NEIGHBOURHOOD,
) -> SettlementRecord:
    return SettlementRecord(
        name=name,
        district=district,
        tuik_code=tuik,
        tuik_kind=kind if tuik else None,
        osm_id=osm_id,
        match_status=MatchStatus.EXACT if tuik else MatchStatus.UNMATCHED,
        is_rural=True,
        point=Coordinate(28.15, 37.15),
        footprint=Footprint(SMALL, 12),
        pop_registered=270 if tuik else None,
        households_est=100 if tuik else None,
    )


def test_replaces_province_settlements_in_one_transaction(schema_dsn: str) -> None:
    store = PostgresSettlementStore(schema_dsn)
    store.replace_province(BOUNDARIES, [settlement("Eski", 1, "9")])

    written = store.replace_province(
        BOUNDARIES, [settlement("Akçaalan", 10, "1"), settlement("Mezra", -20, None, "Milas")]
    )

    assert written == 2
    with psycopg.connect(schema_dsn) as connection:
        rows = connection.execute(
            "SELECT s.name, s.osm_id, s.tuik_code, s.match_status, s.pop_registered, "
            "       s.buildings_count, d.name, ST_GeometryType(s.footprint), ST_SRID(s.point) "
            "  FROM settlements s JOIN admin_areas d ON d.id = s.district_id ORDER BY s.osm_id"
        ).fetchall()
        areas = connection.execute(
            "SELECT level, name, parent_id IS NULL FROM admin_areas ORDER BY level, name"
        ).fetchall()
    assert rows == [
        ("Mezra", -20, None, "unmatched", None, 12, "Milas", "ST_MultiPolygon", 4326),
        ("Akçaalan", 10, "1", "exact", 270, 12, "Bodrum", "ST_MultiPolygon", 4326),
    ]
    assert areas == [
        ("district", "Bodrum", False),
        ("district", "Milas", False),
        ("province", "Muğla", True),
    ]


def test_failed_write_keeps_previous_settlements(schema_dsn: str) -> None:
    store = PostgresSettlementStore(schema_dsn)
    store.replace_province(BOUNDARIES, [settlement("Eski", 1, "9")])

    with pytest.raises(DataStoreError):
        # Aynı OSM kimliği iki kez: benzersizlik kısıtı tüm işlemi geri alır.
        store.replace_province(BOUNDARIES, [settlement("A", 5, "1"), settlement("B", 5, "2")])

    with psycopg.connect(schema_dsn) as connection:
        assert connection.execute("SELECT name FROM settlements").fetchall() == [("Eski",)]


def test_same_place_matched_by_two_provinces_goes_to_the_exact_name(schema_dsn: str) -> None:
    """D-097: Aydın'ın köyü yere birebir adla, Muğla'nınki bulanık eşleşti; yer Aydın'ındır."""
    store = PostgresSettlementStore(schema_dsn)
    fuzzy = replace(settlement("Alikan", 1, "9"), match_status=MatchStatus.FUZZY)
    store.replace_province(BOUNDARIES, [fuzzy, settlement("Ova", 2, "8")])
    aydin = AdminBoundaries("Aydın", WktBoundary(SQUARE), {"Didim": WktBoundary(SQUARE)})

    store.replace_province(aydin, [settlement("Yenidoğan", 1, "77", "Didim")])
    store.replace_province(BOUNDARIES, [fuzzy, settlement("Ova", 2, "8")])  # sıra değişmez

    assert _names(schema_dsn) == [("Aydın", "Yenidoğan"), ("Muğla", "Ova")]


AYDIN = AdminBoundaries("Aydın", WktBoundary(SQUARE), {"Didim": WktBoundary(SQUARE)})


def _names(dsn: str) -> list[tuple[str, str]]:
    with psycopg.connect(dsn) as connection:
        rows = connection.execute(
            "SELECT p.name, s.name FROM settlements s JOIN admin_areas p ON p.id = s.province_id "
            "ORDER BY p.name, s.name"
        ).fetchall()
    return [(str(a), str(b)) for a, b in rows]


@pytest.mark.parametrize("mugla_first", [True, False])
def test_border_place_goes_to_the_tuik_settlement_whatever_the_order(
    schema_dsn: str, mugla_first: bool
) -> None:
    """D-095: Aydın'ın mezra saydığı yer Muğla'nın TÜİK köyüdür; sıra sonucu değiştirmez."""
    store = PostgresSettlementStore(schema_dsn)
    mugla = [settlement("Sınır köyü", 1, "9")]
    aydin = [settlement("Sınır köyü", 1, None, "Didim"), settlement("Ova", 2, "5", "Didim")]

    if mugla_first:
        store.replace_province(BOUNDARIES, mugla)
        written = store.replace_province(AYDIN, aydin)
        assert written == 1
    else:
        store.replace_province(AYDIN, aydin)
        store.replace_province(BOUNDARIES, mugla)

    assert _names(schema_dsn) == [("Aydın", "Ova"), ("Muğla", "Sınır köyü")]


def test_hamlet_seen_from_two_provinces_is_kept_once(schema_dsn: str) -> None:
    store = PostgresSettlementStore(schema_dsn)
    store.replace_province(BOUNDARIES, [settlement("Mezra", 3, None)])

    store.replace_province(AYDIN, [settlement("Mezra", 3, None, "Didim")])

    assert _names(schema_dsn) == [("Muğla", "Mezra")]


def test_settlement_in_unknown_district_is_rejected_before_writing(schema_dsn: str) -> None:
    with pytest.raises(DataStoreError, match="Datça"):
        PostgresSettlementStore(schema_dsn).replace_province(
            BOUNDARIES, [settlement("X", 1, "1", district="Datça")]
        )


def test_job_log_records_success_and_failure(schema_dsn: str) -> None:
    log = PostgresJobLog(schema_dsn)

    ok = log.start("match-settlements")
    log.succeed(ok, 616)
    failed = log.start("match-settlements")
    log.fail(failed, "x" * 5000)

    with psycopg.connect(schema_dsn) as connection:
        rows = connection.execute(
            "SELECT status, items, length(error), finished_at >= started_at FROM job_runs "
            "ORDER BY id"
        ).fetchall()
    assert rows == [("succeeded", 616, None, True), ("failed", 0, 2000, True)]


def test_latest_files_returns_newest_version_of_each_file_name(schema_dsn: str) -> None:
    registry = PostgresArchiveRegistry(schema_dsn)

    def entry(path: str, checksum: str, day: int) -> ArchiveEntry:
        return ArchiveEntry(
            "tuik", PurePosixPath(path), datetime(2026, 10, day, tzinfo=UTC), checksum, "TÜİK"
        )

    registry.record(entry("raw/tuik/2026-10-01/koy.xls", "1" * 64, 1))
    registry.record(entry("raw/tuik/2026-10-20/koy.xls", "2" * 64, 20))
    registry.record(entry("raw/tuik/2026-10-05/mahalle.xls", "3" * 64, 5))

    files = registry.latest_files("tuik")

    assert [(f.file_path, f.checksum) for f in files] == [
        ("raw/tuik/2026-10-20/koy.xls", "2" * 64),
        ("raw/tuik/2026-10-05/mahalle.xls", "3" * 64),
    ]
    assert registry.latest_files("osm") == []


def test_unreachable_database_is_reported_as_unavailable() -> None:
    dsn = "postgresql://x:y@127.0.0.1:1/yok"

    with pytest.raises(DataStoreUnavailableError):
        PostgresJobLog(dsn).start("x")
    with pytest.raises(DataStoreUnavailableError):
        PostgresArchiveRegistry(dsn, connect_timeout_s=1).latest_files("osm")


def test_village_and_neighbourhood_may_share_a_tuik_code(schema_dsn: str) -> None:
    # TÜİK köy ve mahalle kodlarını ayrı numaralandırır (D-082).
    store = PostgresSettlementStore(schema_dsn)
    village = settlement("Köy", 1, "675", kind=SettlementKind.VILLAGE)
    neighbourhood = settlement("Mahalle", 2, "675", kind=SettlementKind.NEIGHBOURHOOD)

    assert store.replace_province(BOUNDARIES, [village, neighbourhood]) == 2
    with psycopg.connect(schema_dsn) as connection:
        rows = connection.execute(
            "SELECT tuik_kind, tuik_code FROM settlements ORDER BY tuik_kind"
        ).fetchall()
    assert rows == [("köy", "675"), ("mahalle", "675")]

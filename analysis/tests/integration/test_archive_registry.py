"""PostgresArchiveRegistry'nin GERÇEK şemayla testi.

Backend'in V1 migration dosyası, bu teste özel geçici bir PostgreSQL şemasında çalıştırılır;
böylece analiz motorunun yazdığı satırlar Flyway'in kurduğu tablonun kısıtlarına uyar mı,
birebir sınanır. ``TAYERS_TEST_DB_DSN`` tanımlı değilse atlanır.
"""

from datetime import UTC, datetime
from pathlib import PurePosixPath

import psycopg
import pytest

from tayers_analysis.archive.domain.archive import ArchiveEntry
from tayers_analysis.archive.infrastructure.archive_registry import PostgresArchiveRegistry
from tests.integration.conftest import TEST_DSN

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(TEST_DSN is None, reason="TAYERS_TEST_DB_DSN tanımlı değil"),
]


def _entry(
    path: str, checksum: str = "a" * 64, at: datetime = datetime(2026, 10, 30, 12, tzinfo=UTC)
) -> ArchiveEntry:
    return ArchiveEntry(
        source=path.split("/")[1],
        file_path=PurePosixPath(path),
        downloaded_at=at,
        checksum=checksum,
        license="ODbL 1.0",
    )


def test_records_and_finds_entries_by_checksum(schema_dsn: str) -> None:
    registry = PostgresArchiveRegistry(schema_dsn)

    registry.record(_entry("raw/osm/2026-10-30/turkey-latest.osm.pbf"))

    assert (
        registry.find_path_by_checksum("osm", "a" * 64)
        == "raw/osm/2026-10-30/turkey-latest.osm.pbf"
    )
    assert registry.find_path_by_checksum("osm", "b" * 64) is None
    assert registry.find_path_by_checksum("tuik", "a" * 64) is None


def test_recording_same_content_twice_keeps_the_first_entry(schema_dsn: str) -> None:
    registry = PostgresArchiveRegistry(schema_dsn)

    registry.record(_entry("raw/osm/2026-10-30/a.pbf"))
    registry.record(_entry("raw/osm/2026-10-31/a.pbf"))

    assert registry.find_path_by_checksum("osm", "a" * 64) == "raw/osm/2026-10-30/a.pbf"
    with psycopg.connect(schema_dsn) as connection:
        count = connection.execute("SELECT count(*) FROM data_versions").fetchone()
    assert count == (1,)


def test_record_reports_whether_it_inserted(schema_dsn: str) -> None:
    registry = PostgresArchiveRegistry(schema_dsn)

    assert registry.record(_entry("raw/osm/2026-10-30/a.pbf")) is True
    assert registry.record(_entry("raw/osm/2026-10-31/a.pbf")) is False


def test_finds_latest_path_by_exact_file_name(schema_dsn: str) -> None:
    registry = PostgresArchiveRegistry(schema_dsn)
    october_1 = datetime(2026, 10, 1, tzinfo=UTC)
    october_20 = datetime(2026, 10, 20, tzinfo=UTC)
    registry.record(_entry("raw/firms/2026-10-01/MODIS_SP_2021.csv", "1" * 64, october_1))
    registry.record(_entry("raw/firms/2026-10-20/MODIS_SP_2021.csv", "2" * 64, october_20))

    assert (
        registry.find_latest_path_by_name("firms", "MODIS_SP_2021.csv")
        == "raw/firms/2026-10-20/MODIS_SP_2021.csv"
    )
    # "_" SQL LIKE jokeri gibi davranmamalı: MODISXSP_2021.csv eşleşmez.
    assert registry.find_latest_path_by_name("firms", "MODISXSP_2021.csv") is None
    assert registry.find_latest_path_by_name("osm", "MODIS_SP_2021.csv") is None


def test_removed_copies_are_hidden_and_revived_when_the_content_returns(schema_dsn: str) -> None:
    registry = PostgresArchiveRegistry(schema_dsn)
    old = _entry(
        "raw/osm/2026-10-29/turkey-latest.osm.pbf", "1" * 64, datetime(2026, 10, 29, tzinfo=UTC)
    )
    new = _entry("raw/osm/2026-10-30/turkey-latest.osm.pbf", "2" * 64)
    registry.record(old)
    registry.record(new)

    assert [c.checksum for c in registry.copies("osm")] == ["2" * 64, "1" * 64]
    registry.mark_removed("osm", "1" * 64, datetime(2026, 10, 31, tzinfo=UTC))

    assert [c.checksum for c in registry.copies("osm")] == ["2" * 64]
    assert registry.find_path_by_checksum("osm", "1" * 64) is None
    assert [f.checksum for f in registry.latest_files("osm")] == ["2" * 64]
    # Aynı içerik yeniden inerse kayıt yeni dosyayla canlanır.
    again = _entry(
        "raw/osm/2026-11-02/turkey-latest.osm.pbf", "1" * 64, datetime(2026, 11, 2, tzinfo=UTC)
    )
    assert registry.record(again)
    assert (
        registry.find_path_by_checksum("osm", "1" * 64)
        == "raw/osm/2026-11-02/turkey-latest.osm.pbf"
    )
    with psycopg.connect(schema_dsn) as connection:
        assert connection.execute("SELECT count(*) FROM data_versions").fetchone() == (2,)

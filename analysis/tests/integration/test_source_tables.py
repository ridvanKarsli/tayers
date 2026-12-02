"""Kaynak tabloları (D-080): yazma, yükleme kaydı ve il bazında okuma (gerçek PostgreSQL)."""

import pytest

from tayers_analysis.shared.application.errors import ConfigurationError
from tayers_analysis.shared.domain.geo import Coordinate
from tayers_analysis.sources.application.ports import SourceTable
from tayers_analysis.sources.domain.boundaries import BoundaryLevel, BoundaryRecord
from tayers_analysis.sources.domain.households import HouseholdSize
from tayers_analysis.sources.domain.tuik import RegisteredSettlement, SettlementKind
from tayers_analysis.sources.infrastructure.postgres_sources import (
    PostgresBoundarySource,
    PostgresHouseholdSizes,
    PostgresRegisteredSettlementSource,
    PostgresSourceTables,
)
from tests.integration.conftest import TEST_DSN

pytestmark = pytest.mark.skipif(TEST_DSN is None, reason="TAYERS_TEST_DB_DSN tanımlı değil")


def square(west: float, south: float, size: float) -> str:
    e, n = west + size, south + size
    return f"MULTIPOLYGON ((({west} {south}, {e} {south}, {e} {n}, {west} {n}, {west} {south})))"


BOUNDARIES = [
    BoundaryRecord(BoundaryLevel.PROVINCE, "Muğla", "Muğla", square(28, 37, 2)),
    BoundaryRecord(BoundaryLevel.DISTRICT, "Muğla", "Bodrum", square(28, 37, 1)),
    BoundaryRecord(BoundaryLevel.DISTRICT, "Muğla", "Milas", square(29, 37, 1)),
    BoundaryRecord(BoundaryLevel.PROVINCE, "Aydın", "Aydın", square(28, 39, 1)),
    BoundaryRecord(BoundaryLevel.DISTRICT, "Aydın", "Efeler", square(28, 39, 1)),
]


def tuik(
    code: str, year: int, province: str = "Muğla", population: int = 10
) -> RegisteredSettlement:
    return RegisteredSettlement(
        code, year, province, "Bodrum", f"Yer{code}", SettlementKind.VILLAGE, population
    )


def test_boundaries_round_trip_by_province(schema_dsn: str) -> None:
    tables = PostgresSourceTables(schema_dsn)
    assert tables.loaded_checksums(SourceTable.BOUNDARIES) is None

    assert tables.replace_boundaries(BOUNDARIES, ("b" * 64, "a" * 64)) == 5

    assert tables.loaded_checksums(SourceTable.BOUNDARIES) == ("a" * 64, "b" * 64)
    mugla = PostgresBoundarySource(schema_dsn).read_province("Muğla", 1000)
    assert set(mugla.districts) == {"Bodrum", "Milas"}
    assert mugla.province_boundary.contains(Coordinate(29.5, 38.5))
    assert mugla.districts["Bodrum"].is_near(Coordinate(27.995, 37.5))
    # Yeniden yükleme tabloyu değiştirir (eklemez).
    tables.replace_boundaries(BOUNDARIES[:3], ("c" * 64,))
    with pytest.raises(ConfigurationError, match="load-sources"):
        PostgresBoundarySource(schema_dsn).read_province("Aydın", 0)


def test_province_without_districts_is_reported(schema_dsn: str) -> None:
    PostgresSourceTables(schema_dsn).replace_boundaries(BOUNDARIES[:1], ("a" * 64,))

    with pytest.raises(ConfigurationError, match="ilçe sınırı"):
        PostgresBoundarySource(schema_dsn).read_province("Muğla", 0)


def test_registered_settlements_of_the_latest_year(schema_dsn: str) -> None:
    tables = PostgresSourceTables(schema_dsn)
    records = [
        tuik("1", 2024, population=1),
        tuik("1", 2025),
        tuik("2", 2025),
        tuik("9", 2025, "İzmir"),
    ]

    assert tables.replace_tuik(records, ("t" * 64,)) == 4

    source = PostgresRegisteredSettlementSource(schema_dsn)
    mugla = source.registered("Muğla")
    assert [(r.tuik_code, r.year, r.population) for r in mugla] == [
        ("1", 2025, 10),
        ("2", 2025, 10),
    ]
    assert mugla[0].kind is SettlementKind.VILLAGE
    assert source.registered("Yok") == []
    assert tables.loaded_checksums(SourceTable.TUIK) == ("t" * 64,)


def test_unmatched_districts_compare_the_latest_tuik_year(schema_dsn: str) -> None:
    tables = PostgresSourceTables(schema_dsn)
    tables.replace_boundaries(BOUNDARIES, ("a" * 64,))
    stale = RegisteredSettlement("5", 2024, "Muğla", "Eski", "X", SettlementKind.VILLAGE, 1)
    missing = RegisteredSettlement("6", 2025, "Muğla", "Menteşe", "Y", SettlementKind.VILLAGE, 1)
    tables.replace_tuik([tuik("1", 2025), stale, missing], ("t" * 64,))

    assert tables.unmatched_districts() == [("Muğla", "Menteşe")]


def test_same_code_may_belong_to_a_village_and_a_neighbourhood(schema_dsn: str) -> None:
    village = RegisteredSettlement("675", 2025, "Muğla", "Bodrum", "Köy", SettlementKind.VILLAGE, 5)
    neighbourhood = RegisteredSettlement(
        "675", 2025, "Muğla", "Bodrum", "Mahalle", SettlementKind.NEIGHBOURHOOD, 7
    )

    PostgresSourceTables(schema_dsn).replace_tuik([village, neighbourhood], ("t" * 64,))

    loaded = PostgresRegisteredSettlementSource(schema_dsn).registered("Muğla")
    assert [r.key for r in loaded] == ["köy:675", "mahalle:675"]


def test_latest_tuik_year(schema_dsn: str) -> None:
    tables = PostgresSourceTables(schema_dsn)
    assert tables.latest_tuik_year() is None

    tables.replace_tuik([tuik("1", 2024, "Muğla"), tuik("2", 2025, "Muğla")], ("c" * 64,))

    assert tables.latest_tuik_year() == 2025


def test_province_names_come_from_the_boundary_table(schema_dsn: str) -> None:
    tables = PostgresSourceTables(schema_dsn)
    assert tables.province_names() == []

    tables.replace_boundaries(BOUNDARIES, ("b" * 64,))

    assert tables.province_names() == sorted(
        {r.name for r in BOUNDARIES if r.level is BoundaryLevel.PROVINCE}
    )


def test_household_sizes_use_the_latest_year(schema_dsn: str) -> None:
    tables = PostgresSourceTables(schema_dsn)
    assert tables.latest_household_year() is None
    sizes = [
        HouseholdSize(2024, "Muğla", 2.72),
        HouseholdSize(2025, "Muğla", 2.70),
        HouseholdSize(2025, "Şırnak", 4.84),
    ]

    assert tables.replace_households(sizes, ("h" * 64,)) == 3

    lookup = PostgresHouseholdSizes(schema_dsn)
    assert lookup.average_size("Muğla") == 2.70
    assert lookup.average_size("Atlantis") is None
    assert tables.latest_household_year() == 2025
    assert tables.loaded_checksums(SourceTable.HOUSEHOLDS) == ("h" * 64,)

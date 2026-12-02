"""``LoadSources`` (D-080): arşivdeki sınır ve TÜİK dosyalarını kaynak tablolarına eşitler."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tayers_analysis.archive.application.catalog import ArchivedFile
from tayers_analysis.shared.application.errors import ConfigurationError, InputDataError
from tayers_analysis.sources.application.load_sources import JOB_NAME, LoadSources
from tayers_analysis.sources.application.ports import (
    LoadOutcome,
    LoadReport,
    SourceLoad,
    SourceTable,
)
from tayers_analysis.sources.domain.boundaries import BoundaryLevel, BoundaryRecord
from tayers_analysis.sources.domain.households import HouseholdSize
from tayers_analysis.sources.domain.naming import BoundaryNaming
from tayers_analysis.sources.domain.tuik import RegisteredSettlement, SettlementKind

AT = datetime(2026, 10, 30, tzinfo=UTC)
ADM1 = ArchivedFile("geoboundaries", "raw/g/d/geoBoundaries-TUR-ADM1.geojson", "a" * 64, AT)
ADM2 = ArchivedFile("geoboundaries", "raw/g/d/geoBoundaries-TUR-ADM2.geojson", "b" * 64, AT)
KOY = ArchivedFile("tuik", "raw/tuik/d/koy.xls", "c" * 64, AT)
MAH = ArchivedFile("tuik", "raw/tuik/d/mahalle.xls", "d" * 64, AT.replace(minute=1))
SQUARE = "MULTIPOLYGON (((0 0, 1 0, 1 1, 0 1, 0 0)))"


def record(code: str, name: str, year: int = 2025, population: int = 100) -> RegisteredSettlement:
    return RegisteredSettlement(
        code, year, "Muğla", "Bodrum", name, SettlementKind.NEIGHBOURHOOD, population
    )


@dataclass
class World:
    files: dict[str, list[ArchivedFile]] = field(
        default_factory=lambda: {"geoboundaries": [ADM1, ADM2], "tuik": [KOY, MAH]}
    )
    tuik_files: dict[str, list[RegisteredSettlement]] = field(
        default_factory=lambda: {
            "koy.xls": [record("2", "Bitez")],
            "mahalle.xls": [record("1", "Akçaalan"), record("1", "Akçaalan", year=2024)],
        }
    )
    loaded: dict[SourceTable, tuple[str, ...]] = field(default_factory=dict)
    boundaries: list[BoundaryRecord] = field(default_factory=list)
    tuik: list[RegisteredSettlement] = field(default_factory=list)
    jobs: list[tuple[str, object]] = field(default_factory=list)
    progress: list[str] = field(default_factory=list)
    reads: list[str] = field(default_factory=list)
    naming: BoundaryNaming = field(default_factory=BoundaryNaming)
    unmatched: list[tuple[str, str]] = field(default_factory=list)
    household_files: dict[str, list[HouseholdSize]] = field(default_factory=dict)
    households: list[HouseholdSize] = field(default_factory=list)

    # -- portlar -------------------------------------------------------------------------

    def latest_files(self, source: str) -> Sequence[ArchivedFile]:
        return self.files.get(source, [])

    def absolute_path(self, archived: ArchivedFile) -> Path:
        return Path("/veri") / archived.file_path

    def read_all(self, adm1: Path, adm2: Path) -> Sequence[BoundaryRecord]:
        self.reads.append("sınırlar")
        assert (adm1.name, adm2.name) == (ADM1.file_name, ADM2.file_name)
        return [
            BoundaryRecord(BoundaryLevel.PROVINCE, "Muğla", "Muğla", SQUARE),
            BoundaryRecord(BoundaryLevel.DISTRICT, "Muğla", "Bodrum", SQUARE),
            BoundaryRecord(BoundaryLevel.DISTRICT, "Muğla", "Muğla merkez", SQUARE),
        ]

    def read(self, path: Path) -> Sequence[RegisteredSettlement]:
        self.reads.append(path.name)
        return self.tuik_files[path.name]

    def loaded_checksums(self, source: SourceTable) -> tuple[str, ...] | None:
        return self.loaded.get(source)

    def replace_boundaries(
        self, records: Sequence[BoundaryRecord], checksums: tuple[str, ...]
    ) -> int:
        self.boundaries = list(records)
        self.loaded[SourceTable.BOUNDARIES] = checksums
        return len(records)

    def replace_tuik(
        self, records: Sequence[RegisteredSettlement], checksums: tuple[str, ...]
    ) -> int:
        self.tuik = list(records)
        self.loaded[SourceTable.TUIK] = checksums
        return len(records)

    def replace_households(self, sizes: Sequence[HouseholdSize], checksums: tuple[str, ...]) -> int:
        self.households = list(sizes)
        self.loaded[SourceTable.HOUSEHOLDS] = checksums
        return len(sizes)

    def unmatched_districts(self) -> list[tuple[str, str]]:
        return list(self.unmatched)

    def start(self, job_name: str) -> int:
        self.jobs.append(("start", job_name))
        return 1

    def succeed(self, job_id: int, items: int) -> None:
        self.jobs.append(("succeed", items))

    def fail(self, job_id: int, error: str) -> None:
        self.jobs.append(("fail", error))

    def use_case(self) -> LoadSources:
        world = self

        class Households:
            def read(self, path: Path) -> Sequence[HouseholdSize]:
                world.reads.append(path.name)
                return world.household_files[path.name]

        return LoadSources(
            catalog=self,
            boundaries=self,
            tuik=self,
            households=Households(),
            tables=self,
            job_log=self,
            naming=self.naming,
            progress=self.progress.append,
        )


def test_first_run_loads_both_sources_and_records_their_files() -> None:
    world = World()

    report = world.use_case().execute()

    assert report == LoadReport(
        (
            SourceLoad(SourceTable.BOUNDARIES, LoadOutcome.LOADED, 3, 2),
            SourceLoad(SourceTable.TUIK, LoadOutcome.LOADED, 3, 2),
        ),
        (),
    )
    assert world.loaded == {
        SourceTable.BOUNDARIES: ("a" * 64, BoundaryNaming().fingerprint(), "b" * 64),
        SourceTable.TUIK: ("c" * 64, "d" * 64),
    }
    # Sınır adları TÜİK adına çevrilir (D-081).
    assert [r.name for r in world.boundaries] == ["Muğla", "Bodrum", "Merkez"]
    # Bütün yıllar saklanır; sıralama (yıl, kod).
    assert [(r.year, r.tuik_code) for r in world.tuik] == [(2024, "1"), (2025, "1"), (2025, "2")]
    assert world.jobs == [("start", JOB_NAME), ("succeed", 6)]


def test_current_sources_are_not_read_again() -> None:
    world = World()
    world.use_case().execute()
    world.reads.clear()

    report = world.use_case().execute()

    assert [load.outcome for load in report.loads] == [LoadOutcome.CURRENT, LoadOutcome.CURRENT]
    assert world.reads == []


def test_changed_name_aliases_reload_the_boundaries() -> None:
    world = World()
    world.use_case().execute()
    world.naming = BoundaryNaming(districts={("Muğla", "Bodrum"): "Bodrum İlçesi"})

    report = world.use_case().execute()

    assert [load.outcome for load in report.loads] == [LoadOutcome.LOADED, LoadOutcome.CURRENT]
    assert "Bodrum İlçesi" in [r.name for r in world.boundaries]


def test_force_reloads_current_sources() -> None:
    world = World()
    world.use_case().execute()

    report = world.use_case().execute(force=True)

    assert [load.outcome for load in report.loads] == [LoadOutcome.LOADED, LoadOutcome.LOADED]


def test_a_new_tuik_file_triggers_a_reload_of_tuik_only() -> None:
    world = World()
    world.use_case().execute()
    corrected = ArchivedFile("tuik", "raw/tuik/d/koy-2.xls", "e" * 64, AT.replace(hour=1))
    world.files["tuik"] = [KOY, MAH, corrected]
    world.tuik_files["koy-2.xls"] = [record("2", "Bitez", population=999)]
    world.reads.clear()

    report = world.use_case().execute()

    assert [load.outcome for load in report.loads] == [LoadOutcome.CURRENT, LoadOutcome.LOADED]
    # Aynı yıl ve kod: en son arşivlenen dosya geçerli.
    bitez = next(r for r in world.tuik if r.tuik_code == "2")
    assert bitez.population == 999
    assert "sınırlar" not in world.reads


def test_ensure_current_reports_only_what_it_loaded() -> None:
    world = World()

    world.use_case().ensure_current()
    world.use_case().ensure_current()

    assert world.progress.count("Kaynak tablosu yenilendi: TÜİK kayıtları (3)") == 1
    assert world.progress.count("Kaynak tablosu yenilendi: il ve ilçe sınırları (3)") == 1


def test_remaining_name_mismatches_are_reported() -> None:
    world = World(unmatched=[("Antalya", f"İlçe{i}") for i in range(12)])

    report = world.use_case().execute()
    world.use_case().ensure_current()

    assert len(report.unmatched_districts) == 12
    (warning,) = [line for line in world.progress if line.startswith("UYARI")]
    assert "12 TÜİK ilçesi sınır tablosunda yok: Antalya/İlçe0" in warning
    assert "ve 2 tane daha" in warning
    assert "district_aliases" in warning


def test_names_colliding_after_translation_are_a_configuration_error() -> None:
    world = World(naming=BoundaryNaming(districts={("Muğla", "Bodrum"): "Merkez"}))

    with pytest.raises(ConfigurationError, match="iki kez"):
        world.use_case().execute()


def test_upper_case_extensions_are_accepted() -> None:
    upper = ArchivedFile("tuik", "raw/tuik/d/KOY.XLS", "f" * 64, AT)
    world = World(files={"geoboundaries": [ADM1, ADM2], "tuik": [upper]})
    world.tuik_files["KOY.XLS"] = [record("2", "Bitez")]

    (_, tuik) = world.use_case().execute().loads

    assert tuik.rows == 1


def test_identical_duplicate_rows_are_tolerated() -> None:
    world = World()
    world.tuik_files["koy.xls"] = [record("1", "Akçaalan")]

    world.use_case().execute()

    assert [(r.year, r.tuik_code) for r in world.tuik] == [(2024, "1"), (2025, "1")]


@pytest.mark.parametrize(
    ("files", "message"),
    [
        ({"geoboundaries": [ADM1], "tuik": [KOY]}, "-ADM2"),
        ({"geoboundaries": [ADM1, ADM2], "tuik": []}, "import tuik"),
    ],
)
def test_missing_files_explain_what_to_run(
    files: dict[str, list[ArchivedFile]], message: str
) -> None:
    world = World(files=files)

    with pytest.raises(ConfigurationError, match=message):
        world.use_case().execute()
    assert world.jobs[-1][0] == "fail"


def test_empty_tuik_files_fail_without_touching_the_table() -> None:
    world = World(tuik_files={"koy.xls": [], "mahalle.xls": []})

    with pytest.raises(ConfigurationError, match="okunabilir kayıt yok"):
        world.use_case().execute()
    assert SourceTable.TUIK not in world.loaded


def test_reader_errors_close_the_job_as_failed() -> None:
    world = World()

    def broken(path: Path) -> Sequence[RegisteredSettlement]:
        raise InputDataError("bozuk dosya")

    world.read = broken  # type: ignore[method-assign]

    with pytest.raises(InputDataError):
        world.use_case().execute()
    assert world.jobs[-1] == ("fail", "bozuk dosya")


def test_village_and_neighbourhood_with_the_same_code_are_both_kept() -> None:
    # TÜİK köy ve mahalle kodlarını ayrı numaralandırır (D-082); yalnız koda göre
    # tekilleştirmek Türkiye genelinde 2.731 kaydı kaybettirirdi.
    village = RegisteredSettlement(
        "675", 2025, "Adıyaman", "Besni", "Akdurak", SettlementKind.VILLAGE, 523
    )
    neighbourhood = RegisteredSettlement(
        "675", 2025, "Afyonkarahisar", "Merkez", "Yunus Emre", SettlementKind.NEIGHBOURHOOD, 1338
    )
    world = World(tuik_files={"koy.xls": [village], "mahalle.xls": [neighbourhood]})

    world.use_case().execute()

    assert world.tuik == [village, neighbourhood]


def test_household_sizes_are_loaded_when_archived_and_later_files_win() -> None:
    world = World()
    first = ArchivedFile("tuik_hanehalki", "raw/tuik_hanehalki/2026-10-30/hh.xlsx", "e" * 64, AT)
    second = ArchivedFile(
        "tuik_hanehalki", "raw/tuik_hanehalki/2026-10-31/hh-2.xlsx", "f" * 64, AT.replace(day=31)
    )
    world.files["tuik_hanehalki"] = [second, first]
    world.household_files = {
        "hh.xlsx": [HouseholdSize(2025, "Muğla", 2.71), HouseholdSize(2024, "Muğla", 2.72)],
        "hh-2.xlsx": [HouseholdSize(2025, "Muğla", 2.70)],
    }

    report = world.use_case().execute()

    assert report.loads[-1] == SourceLoad(SourceTable.HOUSEHOLDS, LoadOutcome.LOADED, 2, 2)
    assert world.households == [
        HouseholdSize(2024, "Muğla", 2.72),
        HouseholdSize(2025, "Muğla", 2.70),
    ]
    assert world.loaded[SourceTable.HOUSEHOLDS] == ("e" * 64, "f" * 64)
    world.reads.clear()
    assert world.use_case().execute().loads[-1].outcome is LoadOutcome.CURRENT
    assert world.reads == []

"""Arşivleme kullanım senaryoları. Depolama, geçici klasördeki gerçek dosya sistemidir;
kayıt defteri, saat ve kaynaklar sahtedir."""

from dataclasses import dataclass
from pathlib import Path

import pytest

from tayers_analysis.archive.application.archive_data_source import ArchiveDataSource
from tayers_analysis.archive.application.archive_ledger import ArchiveLedger
from tayers_analysis.archive.application.import_manual_file import (
    ImportManualFile,
    find_manual_source,
)
from tayers_analysis.archive.infrastructure.local_archive_storage import LocalArchiveStorage
from tayers_analysis.shared.application.errors import (
    ConfigurationError,
    DownloadError,
    UnknownDataSourceError,
)
from tests.fakes import FixedClock, InMemoryRegistry, StaticSource


@dataclass
class World:
    """Testin dünyası: geçici veri klasörü, bellek içi kayıt defteri, sabit saat."""

    data_dir: Path
    registry: InMemoryRegistry
    clock: FixedClock

    @property
    def storage(self) -> LocalArchiveStorage:
        return LocalArchiveStorage(self.data_dir)

    def archiver(self) -> ArchiveDataSource:
        return ArchiveDataSource(
            self.storage, ArchiveLedger(self.storage, self.registry), self.clock
        )

    def importer(self) -> ImportManualFile:
        return ImportManualFile(
            self.storage, ArchiveLedger(self.storage, self.registry), self.clock
        )


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path / "data", InMemoryRegistry(), FixedClock())


def test_archives_each_planned_file_under_source_and_day(world: World) -> None:
    registry, clock, data_dir = world.registry, world.clock, world.data_dir
    source = StaticSource({"a.csv": b"1", "b.csv": b"2"})

    report = world.archiver().execute(source)

    assert [str(e.file_path) for e in report.archived] == [
        "raw/test/2026-10-30/a.csv",
        "raw/test/2026-10-30/b.csv",
    ]
    assert (data_dir / "raw/test/2026-10-30/a.csv").read_bytes() == b"1"
    entry = registry.entries[0]
    assert entry.license == "Test lisansı"
    assert entry.downloaded_at == clock.at
    assert len(entry.checksum) == 64


def test_rerun_on_same_day_resumes_without_downloading_again(world: World) -> None:
    source = StaticSource({"a.csv": b"1"})
    world.archiver().execute(source)

    second = world.archiver().execute(source)

    assert source.fetch_calls == ["a.csv"]
    assert second.duplicates == ("raw/test/2026-10-30/a.csv",)
    assert (world.data_dir / "raw/test/2026-10-30/a.csv").exists()


def test_identical_content_on_a_later_day_is_not_stored_twice(world: World) -> None:
    registry, clock, data_dir = world.registry, world.clock, world.data_dir
    source = StaticSource({"a.csv": b"1"})
    world.archiver().execute(source)
    clock.advance(days=1)

    report = world.archiver().execute(source)

    assert report.duplicates == ("raw/test/2026-10-30/a.csv",)
    assert not (data_dir / "raw/test/2026-10-31").exists()
    assert len(registry.entries) == 1


def test_changed_content_on_a_later_day_is_a_new_version(world: World) -> None:
    registry, clock = world.registry, world.clock
    world.archiver().execute(StaticSource({"a.csv": b"1"}))
    clock.advance(days=1)

    world.archiver().execute(StaticSource({"a.csv": b"2"}))

    assert [str(e.file_path) for e in registry.entries] == [
        "raw/test/2026-10-30/a.csv",
        "raw/test/2026-10-31/a.csv",
    ]


def test_missing_optional_file_is_reported_not_raised(world: World) -> None:
    source = StaticSource({"land.tif": b"x", "sea.tif": None}, optional=frozenset({"sea.tif"}))

    report = world.archiver().execute(source)

    assert report.missing == ("sea.tif",)
    assert len(report.archived) == 1


def test_missing_required_file_is_a_failure_and_other_files_continue(world: World) -> None:
    source = StaticSource({"zorunlu.pbf": None, "diger.csv": b"1"})

    report = world.archiver().execute(source)

    assert not report.succeeded
    assert report.failures[0].startswith("zorunlu.pbf:")
    assert [e.file_path.name for e in report.archived] == ["diger.csv"]


def test_download_error_on_one_file_does_not_stop_the_source(world: World) -> None:
    source = StaticSource(
        {"a.tif": b"1", "b.tif": b"2"}, failing={"a.tif": DownloadError("bağlantı koptu")}
    )

    report = world.archiver().execute(source)

    assert report.failures == ("a.tif: bağlantı koptu",)
    assert [e.file_path.name for e in report.archived] == ["b.tif"]


def test_immutable_file_already_archived_is_not_downloaded_again(world: World) -> None:
    source = StaticSource({"N36E027.tif": b"karo"}, immutable=frozenset({"N36E027.tif"}))
    world.archiver().execute(source)
    world.clock.advance(days=30)

    report = world.archiver().execute(source)

    assert source.fetch_calls == ["N36E027.tif"]
    assert report.duplicates == ("raw/test/2026-10-30/N36E027.tif",)


def test_partials_from_previous_days_are_cleaned_up(world: World) -> None:
    stale = world.data_dir / "raw/test/2026-10-29/dev.pbf.part"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"yarim")

    world.archiver().execute(StaticSource({"a.csv": b"1"}))

    assert not stale.parent.exists()


def test_concurrent_run_that_recorded_first_wins_and_our_copy_is_removed(world: World) -> None:
    first = StaticSource({"a.csv": b"1"})
    world.archiver().execute(first)
    winner = world.registry.entries.pop()  # Kaydı başka bir çalıştırma yapmış gibi geri al.
    world.registry.concurrent_winner = winner
    world.clock.advance(days=1)

    report = world.archiver().execute(StaticSource({"a.csv": b"1"}))

    assert report.archived == ()
    assert report.duplicates == ("raw/test/2026-10-30/a.csv",)
    assert not (world.data_dir / "raw/test/2026-10-31").exists()


class TestImportManualFile:
    def test_copies_and_records_a_valid_file(self, world: World, tmp_path: Path) -> None:
        upload = tmp_path / "Mugla_ADNKS_2025.xls"
        upload.write_bytes(b"excel")

        report = world.importer().execute(find_manual_source("tuik"), upload)

        assert str(report.archived[0].file_path) == "raw/tuik/2026-10-30/Mugla_ADNKS_2025.xls"
        assert report.archived[0].license == "TÜİK kamu verisi"
        assert upload.exists()  # Özgün dosyaya dokunulmaz.

    def test_importing_same_file_twice_records_once(self, world: World, tmp_path: Path) -> None:
        upload = tmp_path / "nufus.xls"
        upload.write_text("a;b", encoding="utf-8")
        importer = world.importer()
        importer.execute(find_manual_source("tuik"), upload)

        report = importer.execute(find_manual_source("tuik"), upload)

        assert report.duplicates == ("raw/tuik/2026-10-30/nufus.xls",)
        assert len(world.registry.entries) == 1

    def test_corrected_file_on_same_day_is_kept_as_a_new_version(
        self, world: World, tmp_path: Path
    ) -> None:
        upload = tmp_path / "nufus.xls"
        upload.write_text("ilk", encoding="utf-8")
        importer = world.importer()
        importer.execute(find_manual_source("tuik"), upload)
        upload.write_text("düzeltilmiş", encoding="utf-8")

        report = importer.execute(find_manual_source("tuik"), upload)

        assert str(report.archived[0].file_path) == "raw/tuik/2026-10-30/nufus-2.xls"
        assert (world.data_dir / "raw/tuik/2026-10-30/nufus.xls").read_text(
            encoding="utf-8"
        ) == "ilk"

    def test_rejects_unsupported_format(self, world: World, tmp_path: Path) -> None:
        upload = tmp_path / "nufus.pdf"
        upload.write_bytes(b"%PDF")

        with pytest.raises(ConfigurationError, match=r"\.xls"):
            world.importer().execute(find_manual_source("tuik"), upload)

    def test_rejects_missing_file(self, world: World, tmp_path: Path) -> None:
        with pytest.raises(ConfigurationError, match="bulunamadı"):
            world.importer().execute(find_manual_source("effis"), tmp_path / "yok.zip")


def test_unknown_manual_source_lists_known_ones() -> None:
    with pytest.raises(UnknownDataSourceError, match="tuik, tuik_hanehalki, effis"):
        find_manual_source("tapu")


def test_reports_each_file_it_starts_downloading(tmp_path: Path) -> None:

    storage = LocalArchiveStorage(tmp_path)
    messages: list[str] = []
    use_case = ArchiveDataSource(
        storage, ArchiveLedger(storage, InMemoryRegistry()), FixedClock(), messages.append
    )
    source = StaticSource({"a.pbf": b"1", "b.pbf": b"2"}, source_id="osm")

    use_case.execute(source)
    use_case.execute(source)  # aynı gün: dosyalar zaten var, satır yazılmaz

    assert messages == ["a.pbf indiriliyor", "b.pbf indiriliyor"]

"""``sources``, ``fetch`` ve ``import`` komutları. Ağ ve veritabanı sahtedir; arşiv klasörü
geçici klasördür."""

import io
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from tayers_analysis.archive.application.archive_data_source import ArchiveDataSource
from tayers_analysis.archive.application.archive_ledger import ArchiveLedger
from tayers_analysis.archive.application.import_manual_file import ImportManualFile
from tayers_analysis.archive.application.ports import DataSource
from tayers_analysis.archive.domain.archive import PlannedFile
from tayers_analysis.archive.infrastructure.local_archive_storage import LocalArchiveStorage
from tayers_analysis.cli.composition import Container
from tayers_analysis.cli.main import ExitCode, main
from tayers_analysis.shared.application.errors import DownloadError
from tayers_analysis.shared.application.verify_schema import VerifySchemaCompatibility
from tayers_analysis.shared.domain.schema import SchemaVersion
from tayers_analysis.shared.infrastructure.config.runtime_settings import RuntimeSettings
from tests.conftest import REPO_CONFIG_PATH
from tests.fakes import FixedClock, InMemoryRegistry, StaticSource


class _SchemaAt:
    def __init__(self, version: str) -> None:
        self._version = version

    def read_current_version(self) -> SchemaVersion:
        return SchemaVersion.parse(self._version)


def _container(
    sources: dict[str, DataSource], registry: InMemoryRegistry, schema: str = "16"
) -> Callable[[RuntimeSettings], Container]:
    """Gerçek ağ ve veritabanı yerine sahteleri kullanan Container türetir."""

    class _TestContainer(Container):
        def verify_schema(self) -> VerifySchemaCompatibility:
            return VerifySchemaCompatibility(_SchemaAt(schema), self.config().expected_schema)

        def data_sources(self) -> dict[str, DataSource]:
            return sources

        def archive_data_source(self) -> ArchiveDataSource:
            storage = LocalArchiveStorage(self.settings.data_dir)
            return ArchiveDataSource(storage, ArchiveLedger(storage, registry), FixedClock())

        def import_manual_file(self) -> ImportManualFile:
            storage = LocalArchiveStorage(self.settings.data_dir)
            return ImportManualFile(storage, ArchiveLedger(storage, registry), FixedClock())

    return _TestContainer


def _run(
    tmp_path: Path, factory: Callable[[RuntimeSettings], Container], *argv: str
) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    environ = {"TAYERS_CONFIG_PATH": str(REPO_CONFIG_PATH), "TAYERS_DATA_DIR": str(tmp_path)}
    code = main(list(argv), environ=environ, out=out, err=err, container_factory=factory)
    return code, out.getvalue(), err.getvalue()


def test_sources_lists_automatic_and_manual_sources(tmp_path: Path) -> None:
    factory = _container({"osm": StaticSource({}, source_id="osm")}, InMemoryRegistry())

    code, out, _ = _run(tmp_path, factory, "sources")

    assert code == ExitCode.OK
    assert "osm" in out
    assert "tuik" in out
    assert "biruni.tuik.gov.tr" in out


def test_fetch_archives_requested_sources_and_reports(tmp_path: Path) -> None:
    registry = InMemoryRegistry()
    sources: dict[str, DataSource] = {
        "osm": StaticSource({"turkey.osm.pbf": b"pbf"}, source_id="osm"),
        "dem": StaticSource(
            {"deniz.tif": None}, source_id="dem", optional=frozenset({"deniz.tif"})
        ),
    }

    code, out, _ = _run(tmp_path, _container(sources, registry), "fetch", "all")

    assert code == ExitCode.OK
    assert "+ arşive alındı: raw/osm/2026-10-30/turkey.osm.pbf" in out
    assert "- sunucuda yok (isteğe bağlı, atlandı): deniz.tif" in out
    assert [e.source for e in registry.entries] == ["osm"]


def test_fetch_continues_after_a_failing_source_and_reports_it(tmp_path: Path) -> None:
    class BrokenCatalog(StaticSource):
        def plan(self) -> Sequence[PlannedFile]:
            raise DownloadError("katalog alınamadı")

    registry = InMemoryRegistry()
    sources: dict[str, DataSource] = {
        "osm": BrokenCatalog({}, source_id="osm"),
        "dem": StaticSource({"a.tif": b"1"}, source_id="dem"),
        "wc": StaticSource({"b.tif": None}, source_id="wc"),
    }

    code, out, _ = _run(tmp_path, _container(sources, registry), "fetch", "all")

    assert code == ExitCode.ERROR
    assert "! alınamadı: katalog alınamadı" in out
    assert "! alınamadı: b.tif:" in out
    assert [e.source for e in registry.entries] == ["dem"]
    assert "Tamamlanamayan kaynaklar: osm, wc" in out


def test_fetch_refuses_to_write_when_schema_is_incompatible(tmp_path: Path) -> None:
    source = StaticSource({"a.csv": b"1"}, source_id="osm")

    code, out, _ = _run(
        tmp_path, _container({"osm": source}, InMemoryRegistry(), schema="17"), "fetch", "osm"
    )

    assert code == ExitCode.SCHEMA_INCOMPATIBLE
    assert source.fetch_calls == []
    assert "Analiz motorunu" in out


def test_fetch_rejects_unknown_sources_before_downloading(tmp_path: Path) -> None:
    source = StaticSource({"a.csv": b"1"}, source_id="osm")

    code, _, err = _run(
        tmp_path, _container({"osm": source}, InMemoryRegistry()), "fetch", "osm", "tapu"
    )

    assert code == ExitCode.ERROR
    assert "Bilinmeyen kaynak: tapu" in err
    assert source.fetch_calls == []


def test_import_archives_a_manual_file(tmp_path: Path) -> None:
    upload = tmp_path / "Mugla.xls"
    upload.write_bytes(b"excel")
    registry = InMemoryRegistry()

    code, out, _ = _run(tmp_path / "data", _container({}, registry), "import", "tuik", str(upload))

    assert code == ExitCode.OK
    assert "raw/tuik/2026-10-30/Mugla.xls" in out
    assert registry.entries[0].license == "TÜİK kamu verisi"


def test_import_rejects_unknown_manual_source(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        _run(tmp_path, _container({}, InMemoryRegistry()), "import", "tapu", "x.csv")


def test_real_container_builds_every_configured_source(tmp_path: Path) -> None:
    settings = RuntimeSettings.from_environment({"TAYERS_CONFIG_PATH": str(REPO_CONFIG_PATH)})

    with Container(settings) as container:
        assert list(container.data_sources()) == [
            "osm",
            "geoboundaries",
            "worldcover",
            "corine",
            "copernicus_dem",
            "firms",
        ]

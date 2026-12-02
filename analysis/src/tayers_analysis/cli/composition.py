"""Composition root: somut sınıfların oluşturulup birbirine bağlandığı TEK yer.

Diğer modüller somut adaptörleri ``import`` etmez; bağımlılıkları buradan alır. Böylece bir
adaptörü değiştirmek (ör. başka bir veritabanı) yalnızca bu dosyayı etkiler
(Dependency Inversion, Open/Closed). Yeni veri kaynağı eklemek = ``data_sources`` sözlüğüne
bir satır.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import timedelta
from pathlib import Path
from types import TracebackType

import httpx

from tayers_analysis.access.application.compute_access import AccessDependencies, ComputeAccess
from tayers_analysis.access.infrastructure.access_store import PostgresAccessStore
from tayers_analysis.access.infrastructure.network_geometry import ShapelyNetworkGeometryFactory
from tayers_analysis.access.infrastructure.report_writer import CsvAccessReportWriter
from tayers_analysis.access.infrastructure.road_crossings import PyosmiumRoadCrossingCounter
from tayers_analysis.access.infrastructure.road_reader import PyosmiumRoadReader
from tayers_analysis.access.infrastructure.scipy_solver import ScipyNetworkSolver
from tayers_analysis.archive.application.archive_data_source import ArchiveDataSource
from tayers_analysis.archive.application.archive_ledger import ArchiveLedger
from tayers_analysis.archive.application.import_manual_file import (
    ImportManualFile,
    find_manual_source,
)
from tayers_analysis.archive.application.ports import DataSource
from tayers_analysis.archive.application.prune_archive import PruneArchive
from tayers_analysis.archive.domain.archive import ArchiveReport
from tayers_analysis.archive.infrastructure.archive_catalog import LocalArchiveCatalog
from tayers_analysis.archive.infrastructure.archive_registry import PostgresArchiveRegistry
from tayers_analysis.archive.infrastructure.httpx_gateway import HttpxGateway, create_http_client
from tayers_analysis.archive.infrastructure.local_archive_storage import LocalArchiveStorage
from tayers_analysis.archive.infrastructure.sources.copernicus_dem import CopernicusDemSource
from tayers_analysis.archive.infrastructure.sources.corine import CorineSource
from tayers_analysis.archive.infrastructure.sources.firms import FirmsSource
from tayers_analysis.archive.infrastructure.sources.geoboundaries import GeoBoundariesSource
from tayers_analysis.archive.infrastructure.sources.geofabrik import GeofabrikOsmSource
from tayers_analysis.archive.infrastructure.sources.worldcover import WorldCoverSource
from tayers_analysis.automation.application.archive_refresh import (
    JOB_NAME as WORLDCOVER_UPDATE,
)
from tayers_analysis.automation.application.archive_refresh import ArchiveRefresh
from tayers_analysis.automation.application.boundaries_update import (
    JOB_NAME as BOUNDARIES_UPDATE,
)
from tayers_analysis.automation.application.boundaries_update import BoundariesUpdate
from tayers_analysis.automation.application.fire_update import JOB_NAME as FIRE_UPDATE
from tayers_analysis.automation.application.fire_update import FireUpdate
from tayers_analysis.automation.application.osm_update import JOB_NAME as OSM_UPDATE
from tayers_analysis.automation.application.osm_update import OsmUpdate
from tayers_analysis.automation.application.ports import Pipeline
from tayers_analysis.automation.application.scheduler import (
    DiskGuard,
    ScheduledPipeline,
    Scheduler,
)
from tayers_analysis.automation.application.tuik_update import JOB_NAME as TUIK_UPDATE
from tayers_analysis.automation.application.tuik_update import TuikUpdate
from tayers_analysis.automation.domain.schedule import Schedule
from tayers_analysis.automation.infrastructure.disk_monitor import LocalDiskMonitor
from tayers_analysis.automation.infrastructure.postgres_jobs import (
    PostgresJobHistory,
    PostgresJobLock,
)
from tayers_analysis.fire.application.compute_fire_exposure import (
    ComputeFireExposure,
    FireDependencies,
)
from tayers_analysis.fire.application.import_fire_history import ImportFireHistory
from tayers_analysis.fire.application.map_tiles import RenderMapTiles
from tayers_analysis.fire.infrastructure.exposure_meter import ShapelyExposureMeterFactory
from tayers_analysis.fire.infrastructure.fire_store import PostgresFireStore
from tayers_analysis.fire.infrastructure.firms_reader import CsvFirmsReader
from tayers_analysis.fire.infrastructure.history_store import PostgresFireHistoryStore
from tayers_analysis.fire.infrastructure.pmtiles_archive import PmTilesArchive
from tayers_analysis.fire.infrastructure.report_writer import CsvFireReportWriter
from tayers_analysis.fire.infrastructure.tile_rendering import PillowTileRenderer
from tayers_analysis.settlements.application.match_settlements import MatchSettlements
from tayers_analysis.settlements.infrastructure.footprints import ShapelyFootprintBuilder
from tayers_analysis.settlements.infrastructure.place_reader import PyosmiumFeatureReader
from tayers_analysis.settlements.infrastructure.report_writer import CsvMatchingReportWriter
from tayers_analysis.settlements.infrastructure.settlement_store import PostgresSettlementStore
from tayers_analysis.shared.application.config import AnalysisConfig, Households
from tayers_analysis.shared.application.errors import ConfigurationError
from tayers_analysis.shared.application.ports import HouseholdSizes
from tayers_analysis.shared.application.verify_schema import VerifySchemaCompatibility
from tayers_analysis.shared.infrastructure.config.runtime_settings import RuntimeSettings
from tayers_analysis.shared.infrastructure.config.yaml_config_loader import load_analysis_config
from tayers_analysis.shared.infrastructure.geo.forest_grid import WorldCoverForestGridSource
from tayers_analysis.shared.infrastructure.osm.extractor import OsmiumToolExtractor
from tayers_analysis.shared.infrastructure.persistence.flyway_schema_reader import (
    PostgresFlywaySchemaReader,
)
from tayers_analysis.shared.infrastructure.persistence.job_log import PostgresJobLog
from tayers_analysis.shared.infrastructure.system_clock import SystemClock
from tayers_analysis.sources.application.load_sources import LoadSources
from tayers_analysis.sources.domain.naming import BoundaryNaming
from tayers_analysis.sources.infrastructure.boundary_files import GeoBoundariesFileReader
from tayers_analysis.sources.infrastructure.household_reader import TuikHouseholdXlsxReader
from tayers_analysis.sources.infrastructure.postgres_sources import (
    PostgresBoundarySource,
    PostgresHouseholdSizes,
    PostgresRegisteredSettlementSource,
    PostgresSourceTables,
)
from tayers_analysis.sources.infrastructure.tuik_reader import AdnksXlsReader


class Container:
    """Uygulamanın bağımlılıklarını tembel (ihtiyaç anında) üretir; HTTP istemcisini kapatır."""

    def __init__(self, settings: RuntimeSettings) -> None:
        self._settings = settings
        self._config: AnalysisConfig | None = None
        self._http_client: httpx.Client | None = None

    def __enter__(self) -> Container:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Açık kaynakları (HTTP bağlantıları) kapatır."""
        if self._http_client is not None:
            self._http_client.close()
            self._http_client = None

    @property
    def settings(self) -> RuntimeSettings:
        """Çalışma ortamı ayarları."""
        return self._settings

    def config(self) -> AnalysisConfig:
        """Doğrulanmış analiz ayarları (bir kez okunur)."""
        if self._config is None:
            self._config = load_analysis_config(self._settings.config_path)
        return self._config

    def verify_schema(self) -> VerifySchemaCompatibility:
        """Şema uyumluluk kontrolü kullanım senaryosu."""
        reader = PostgresFlywaySchemaReader(self._settings.db_dsn)
        return VerifySchemaCompatibility(reader=reader, expected=self.config().expected_schema)

    def data_sources(self, progress: Callable[[str], None] | None = None) -> dict[str, DataSource]:
        """Programla indirilen kaynaklar, kimliklerine göre (``progress``: büyük indirmeler)."""
        sources = self.config().data_sources
        area = sources.study_bbox.to_domain()
        dem = sources.copernicus_dem
        http = self._gateway(progress)
        catalog: list[DataSource] = [
            GeofabrikOsmSource(sources.osm, reader=http, downloader=http),
            GeoBoundariesSource(sources.geoboundaries, reader=http, downloader=http),
            WorldCoverSource(
                sources.worldcover,
                area=sources.worldcover.bbox.to_domain() if sources.worldcover.bbox else area,
                downloader=http,
            ),
            *([CorineSource(sources.corine, downloader=http)] if sources.corine else []),
            CopernicusDemSource(
                dem,
                area=dem.bbox.to_domain() if dem.bbox else area,
                probe=http,
                downloader=http,
            ),
            FirmsSource(
                sources.firms,
                reader=http,
                map_key=self._settings.firms_map_key,
                progress=progress or (lambda _: None),
            ),
        ]
        return {source.source_id: source for source in catalog}

    def archive_data_source(
        self, progress: Callable[[str], None] = lambda _: None
    ) -> ArchiveDataSource:
        """Kaynak arşivleme kullanım senaryosu (``progress``: indirilen her dosya bir satır)."""
        storage = self._storage()
        return ArchiveDataSource(storage, self._ledger(storage), SystemClock(), progress)

    def import_manual_file(self) -> ImportManualFile:
        """Elle indirilen dosyayı içe aktarma kullanım senaryosu."""
        storage = self._storage()
        return ImportManualFile(storage, self._ledger(storage), SystemClock())

    def load_sources(self, progress: Callable[[str], None]) -> LoadSources:
        """Kaynak tablolarını arşivle eşitleme kullanım senaryosu (D-080)."""
        dsn = self._settings.db_dsn
        return LoadSources(
            catalog=self._catalog(),
            boundaries=GeoBoundariesFileReader(),
            tuik=AdnksXlsReader(),
            households=TuikHouseholdXlsxReader(),
            tables=PostgresSourceTables(dsn),
            job_log=PostgresJobLog(dsn),
            naming=_boundary_naming(self.config()),
            progress=progress,
        )

    def match_settlements(self, progress: Callable[[str], None]) -> MatchSettlements:
        """TÜİK-OSM yerleşim eşleştirmesi kullanım senaryosu (Adım 3)."""
        config = self.config()
        dsn = self._settings.db_dsn
        data_dir = self._settings.data_dir
        return MatchSettlements(
            catalog=LocalArchiveCatalog(PostgresArchiveRegistry(dsn), data_dir),
            boundaries=PostgresBoundarySource(dsn),
            registered=PostgresRegisteredSettlementSource(dsn),
            extractor=self._extractor(),
            osm=PyosmiumFeatureReader(),
            footprints=ShapelyFootprintBuilder(),
            store=PostgresSettlementStore(dsn),
            sources=self.load_sources(progress),
            job_log=PostgresJobLog(dsn),
            reports=CsvMatchingReportWriter(self._settings.reports_dir),
            settings=config.settlement_matching,
            households=self.household_sizes(),
            extract_margin_km=config.road_graph.subgraph_radius_km,
            max_settlement_change_ratio=config.automation.publish_gate.max_settlement_change_ratio,
            progress=progress,
        )

    def compute_access(self, progress: Callable[[str], None]) -> ComputeAccess:
        """Çekirdek motor kullanım senaryosu (Adım 4)."""
        dsn = self._settings.db_dsn
        data_dir = self._settings.data_dir
        dependencies = AccessDependencies(
            catalog=LocalArchiveCatalog(PostgresArchiveRegistry(dsn), data_dir),
            boundaries=PostgresBoundarySource(dsn),
            extractor=self._extractor(),
            roads=PyosmiumRoadReader(),
            geometry=ShapelyNetworkGeometryFactory(),
            forest=WorldCoverForestGridSource(data_dir / "processed" / "forest"),
            store=PostgresAccessStore(dsn),
            job_log=PostgresJobLog(dsn),
            reports=CsvAccessReportWriter(self._settings.reports_dir),
            solver=ScipyNetworkSolver,
            crossings=PyosmiumRoadCrossingCounter(),
            sources=self.load_sources(progress),
        )
        return ComputeAccess(dependencies, self.config(), progress)

    def import_fires(self, progress: Callable[[str], None]) -> ImportFireHistory:
        """FIRMS geçmiş yangınlarını yükleme kullanım senaryosu (Adım 5)."""
        config = self.config()
        dsn = self._settings.db_dsn
        return ImportFireHistory(
            catalog=self._catalog(),
            reader=CsvFirmsReader(),
            store=PostgresFireHistoryStore(dsn),
            job_log=PostgresJobLog(dsn),
            firms=config.data_sources.firms,
            history=config.fire_history,
            gate=config.automation.publish_gate,
            progress=progress,
        )

    def compute_fire(self, progress: Callable[[str], None]) -> ComputeFireExposure:
        """Yangın modülü kullanım senaryosu (Adım 5)."""
        dsn = self._settings.db_dsn
        dependencies = FireDependencies(
            catalog=self._catalog(),
            boundaries=PostgresBoundarySource(dsn),
            forest=WorldCoverForestGridSource(self._settings.data_dir / "processed" / "forest"),
            meters=ShapelyExposureMeterFactory(),
            store=PostgresFireStore(dsn),
            history=PostgresFireHistoryStore(dsn),
            job_log=PostgresJobLog(dsn),
            reports=CsvFireReportWriter(self._settings.reports_dir),
            clock=SystemClock(),
            sources=self.load_sources(progress),
        )
        return ComputeFireExposure(dependencies, self.config(), progress)

    def render_tiles(self, progress: Callable[[str], None]) -> RenderMapTiles:
        """Haritanın Türkiye geneli karoları (D-104)."""
        tiles = self.config().map_tiles
        return RenderMapTiles(
            catalog=self._catalog(),
            renderer=PillowTileRenderer(
                tiles.min_zoom, tiles.max_zoom, tiles.relief_max_zoom, progress
            ),
            archive=PmTilesArchive(self._settings.data_dir / "processed" / "tiles"),
            config=self.config(),
            progress=progress,
        )

    def scheduler(self, progress: Callable[[str], None]) -> Scheduler:
        """Zamanlayıcı ve tanımlı işleri (D-083). Yeni iş = ``_pipelines``'a bir satır."""
        automation = self.config().automation
        dsn = self._settings.db_dsn
        pipelines = self._pipelines(progress)
        unknown = sorted(set(automation.jobs) - set(pipelines))
        if unknown:
            raise ConfigurationError(
                f"automation.jobs altında bilinmeyen iş: {', '.join(unknown)}. "
                f"Tanımlı işler: {', '.join(sorted(pipelines))}"
            )
        retry_after = timedelta(minutes=automation.retry_after_min)
        jobs = [
            ScheduledPipeline(
                name,
                Schedule(timedelta(hours=setting.interval_hours), retry_after),
                pipelines[name](),
            )
            for name, setting in automation.jobs.items()
        ]
        disks = LocalDiskMonitor(
            {"Docker diski": Path("/"), "Veri klasörünün diski": self._settings.data_dir}
        )
        return Scheduler(
            jobs,
            history=PostgresJobHistory(dsn),
            lock=PostgresJobLock(dsn),
            job_log=PostgresJobLog(dsn),
            clock=SystemClock(),
            disk=DiskGuard(disks, automation.min_free_disk_gb),
            progress=progress,
        )

    def _pipelines(self, progress: Callable[[str], None]) -> dict[str, Callable[[], Pipeline]]:
        def fire_update() -> Pipeline:
            firms = self.data_sources(progress)["firms"]
            archive = self.archive_data_source(progress)
            return FireUpdate(
                fetch=lambda: archive.execute(firms),
                history=self.import_fires(progress),
                fire=self.compute_fire(progress),
                provinces=PostgresFireStore(self._settings.db_dsn),
                today=lambda: SystemClock().now().date(),
                max_data_age_days=self.config().automation.fire_data_max_age_days,
                progress=progress,
            )

        def osm_update() -> Pipeline:
            osm = self.data_sources(progress)["osm"]
            archive = self.archive_data_source(progress)
            return OsmUpdate(
                fetch=lambda: archive.execute(osm),
                prune=lambda: self._prune("osm"),
                settlements=self.match_settlements(progress),
                access=self.compute_access(progress),
                provinces=self._matchable_provinces,
                skipped=self._unmatchable_provinces,
                progress=progress,
            )

        def worldcover_update() -> Pipeline:
            # Orman haritası (WorldCover), bitki örtüsünün türü (CORINE, D-100) ve haritadaki
            # kabartma için yükseklik (D-103) birlikte; inmiş karolar yeniden inmez.
            sources = self.data_sources(progress)
            maps = [sources[s] for s in ("worldcover", "corine", "copernicus_dem") if s in sources]
            archive = self.archive_data_source(progress)
            return ArchiveRefresh(
                "Orman ve arazi haritası",
                fetch=lambda: _merged([archive.execute(source) for source in maps]),
                tiles=self.render_tiles(progress),
                progress=progress,
            )

        def boundaries_update() -> Pipeline:
            boundaries = self.data_sources(progress)["geoboundaries"]
            archive = self.archive_data_source(progress)
            loader = self.load_sources(progress)
            return BoundariesUpdate(
                fetch=lambda: archive.execute(boundaries),
                load=loader.execute,
                progress=progress,
            )

        def tuik_update() -> Pipeline:
            inboxes = {
                self._settings.data_dir / "inbox" / "tuik": ("*.xls", find_manual_source("tuik")),
                self._settings.data_dir / "inbox" / "hanehalki": (
                    "*.xlsx",
                    find_manual_source("tuik_hanehalki"),
                ),
            }
            importer = self.import_manual_file()
            tables = PostgresSourceTables(self._settings.db_dsn)

            def inbox() -> list[Path]:
                return [
                    file
                    for folder, (pattern, _) in inboxes.items()
                    if folder.is_dir()
                    for file in sorted(folder.glob(pattern))
                ]

            def latest_year() -> int | None:
                years = [tables.latest_tuik_year(), tables.latest_household_year()]
                known = [year for year in years if year is not None]
                return min(known) if len(known) == len(years) else None

            manual = find_manual_source("tuik")
            return TuikUpdate(
                inbox=inbox,
                archive=lambda file: importer.execute(inboxes[file.parent][1], file),
                processed=_move_to_processed,
                load=self.load_sources(progress).execute,
                latest_year=latest_year,
                today=lambda: SystemClock().now().date(),
                release_day=(2, 15),
                instructions=(
                    f"Köy/mahalle nüfusları (inbox/tuik): {manual.instructions} | Hanehalkı "
                    f"büyüklüğü (inbox/hanehalki): "
                    f"{find_manual_source('tuik_hanehalki').instructions}"
                ),
                progress=progress,
            )

        return {
            TUIK_UPDATE: tuik_update,
            FIRE_UPDATE: fire_update,
            OSM_UPDATE: osm_update,
            BOUNDARIES_UPDATE: boundaries_update,
            WORLDCOVER_UPDATE: worldcover_update,
        }

    def _prune(self, source: str) -> int:
        """Saklama kuralı (D-084): eski kopyalar ve onlardan üretilmiş OSM kesitleri silinir."""
        keep = self.config().automation.keep_copies.get(source)
        if keep is None:
            return 0
        registry = PostgresArchiveRegistry(self._settings.db_dsn)
        removed = PruneArchive(registry, self._storage(), SystemClock()).execute(source, keep)
        if source == "osm":
            self._extractor().prune([copy.checksum for copy in registry.copies(source)])
        return len(removed)

    def study_provinces(self) -> list[str]:
        """Çalışma alanının illeri; ``"*"`` ise sınır tablosundaki bütün iller (D-090)."""
        study = self.config().study_area
        if study.all_provinces:
            return PostgresSourceTables(self._settings.db_dsn).province_names()
        return list(study.provinces)

    def _automated_provinces(self) -> list[str]:
        """Çalışma alanı ve daha önce hesaplanmış iller."""
        computed = PostgresFireStore(self._settings.db_dsn).computed_provinces()
        return sorted({*self.study_provinces(), *computed})

    def household_sizes(self) -> HouseholdSizes:
        """TÜİK tablosu; ayardaki değer varsa onu geçersiz kılar (D-091)."""
        return _OverriddenHouseholdSizes(
            self.config().households, PostgresHouseholdSizes(self._settings.db_dsn)
        )

    def _matchable_provinces(self) -> list[str]:
        """Eşleştirilebilecek iller: hane büyüklüğü bilinenler."""
        households = self.household_sizes()
        return [p for p in self._automated_provinces() if households.average_size(p)]

    def _unmatchable_provinces(self) -> list[str]:
        """Hane büyüklüğü bilinmediği için eşleştirilemeyen iller."""
        households = self.household_sizes()
        return [p for p in self._automated_provinces() if not households.average_size(p)]

    def _extractor(self) -> OsmiumToolExtractor:
        return OsmiumToolExtractor(self._settings.data_dir / "processed" / "osm")

    def _catalog(self) -> LocalArchiveCatalog:
        return LocalArchiveCatalog(
            PostgresArchiveRegistry(self._settings.db_dsn), self._settings.data_dir
        )

    def _storage(self) -> LocalArchiveStorage:
        return LocalArchiveStorage(self._settings.data_dir)

    def _ledger(self, storage: LocalArchiveStorage) -> ArchiveLedger:
        return ArchiveLedger(storage, PostgresArchiveRegistry(self._settings.db_dsn))

    def _gateway(self, progress: Callable[[str], None] | None = None) -> HttpxGateway:
        if self._http_client is None:
            self._http_client = create_http_client()
        # Hata mesajlarında gizlenecek değerler (URL'de taşınan API anahtarları).
        secrets = [self._settings.firms_map_key] if self._settings.firms_map_key else []
        return HttpxGateway(self._http_client, secrets=secrets, progress=progress)


class _OverriddenHouseholdSizes:
    """Ayardaki il değeri tablodakinden önce gelir."""

    def __init__(self, overrides: Households, table: HouseholdSizes) -> None:
        self._overrides = overrides
        self._table = table

    def average_size(self, province: str) -> float | None:
        return self._overrides.average_size(province) or self._table.average_size(province)


def _move_to_processed(file: Path) -> None:
    """İşlenen gelen kutusu dosyası ``islendi/`` altına taşınır (silinmez)."""
    target = file.parent / "islendi"
    target.mkdir(exist_ok=True)
    file.replace(target / file.name)


def _boundary_naming(config: AnalysisConfig) -> BoundaryNaming:
    """Ayardaki sınır adı eşlemeleri (D-081)."""
    names = config.data_sources.geoboundaries
    return BoundaryNaming(
        provinces=dict(names.province_aliases),
        districts={(a.province, a.geo): a.tuik for a in names.district_aliases},
    )


def _merged(reports: Sequence[ArchiveReport]) -> ArchiveReport:
    """Birden çok kaynağın arşiv raporu tek raporda (bir iş birkaç kaynağı eşitlediğinde)."""
    return ArchiveReport(
        source="+".join(r.source for r in reports),
        archived=tuple(e for r in reports for e in r.archived),
        duplicates=tuple(d for r in reports for d in r.duplicates),
        missing=tuple(m for r in reports for m in r.missing),
        failures=tuple(f for r in reports for f in r.failures),
    )

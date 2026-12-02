"""Kullanım senaryosu: bir ilin yangın maruziyeti ve tahliye risk puanı (D-067).

Akış: çekirdek motor sonuçlarını ve çıkış yollarını oku → orman oranı ızgarasını yükle (çekirdek
motorla aynı alan, aynı önbellek) → her yerleşim için ormanla temas, çıkış koridorlarının orman
oranı, nüfus ÷ darboğaz ve 10 yıllık yangın tespitlerini ölç → ili kaydet → aynı ayar sürümüyle
kayıtlı bütün yerleşimleri puanla → rapor yaz.

Puan mutlak ölçektir: her yerleşim bağımsız puanlanır. Yine de aynı ``config_version``'daki
bütün kayıtlar yeniden yazılır; böylece puan formülü değişince tek komut hepsini günceller.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from tayers_analysis.archive.application import inputs as archive_inputs
from tayers_analysis.archive.application.catalog import ArchiveCatalog, ArchivedFile, files_version
from tayers_analysis.archive.application.forest_inputs import forest_files, load_forest_grid
from tayers_analysis.fire.application.ports import (
    ExposureBatch,
    ExposureMeter,
    ExposureMeterFactory,
    ExposureRecord,
    FireHistoryStore,
    FireReport,
    FireReportWriter,
    FireSite,
    FireStore,
    FireSummary,
)
from tayers_analysis.fire.domain.exposure import ContactRule, classify_exits
from tayers_analysis.fire.domain.gate import ChangeGate
from tayers_analysis.fire.domain.history import HistoryWindow
from tayers_analysis.fire.domain.risk import RiskBand, RiskModel, RiskPoints, RiskScore
from tayers_analysis.fire.domain.series import ProductSpan, series_spans
from tayers_analysis.shared.application.config import AnalysisConfig
from tayers_analysis.shared.application.errors import ConfigurationError, PublishHeldError
from tayers_analysis.shared.application.ports import (
    BoundarySource,
    Clock,
    ForestGrid,
    ForestGridSource,
    JobLog,
    SourceGuard,
)

JOB_NAME = "compute-fire"


_PROGRESS_EVERY = 100


@dataclass(frozen=True, slots=True)
class FireDependencies:
    """Kullanım senaryosunun portları (her biri tek bir sorumluluk)."""

    catalog: ArchiveCatalog
    boundaries: BoundarySource
    forest: ForestGridSource
    meters: ExposureMeterFactory
    store: FireStore
    history: FireHistoryStore
    job_log: JobLog
    reports: FireReportWriter
    clock: Clock
    sources: SourceGuard  # Kaynak tabloları arşivle eşit (D-080).


def risk_model(config: AnalysisConfig) -> RiskModel:
    """Ayarlardaki blok puanları ve sınıflarla puanlama modeli."""
    points = config.risk_score.points
    return RiskModel(
        RiskPoints(
            exit_count_points=dict(points.exit_count),
            exit_forest_max=points.exit_forest_max,
            capacity_deficit=points.capacity_deficit,
            surroundings_max=points.surroundings_max,
            history_max=points.history_max,
            history_saturation_count=points.history_saturation_count,
        ),
        [RiskBand(c.name, c.min, c.max) for c in config.risk_score.classes],
    )


class ComputeFireExposure:
    """Bir ilin yangın maruziyetini hesaplar, kaydeder ve bütün puanları yeniler."""

    def __init__(
        self,
        dependencies: FireDependencies,
        config: AnalysisConfig,
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        self._deps = dependencies
        self._config = config
        self._progress = progress
        self._model = risk_model(config)
        gate = config.automation.publish_gate
        self._gate = ChangeGate(gate.max_class_change_ratio, gate.max_scored_drop_ratio)

    def execute(self, province: str, *, gated: bool = False) -> FireReport:
        """İli hesaplar; hata olursa iş kaydı ``failed`` olarak kapanır.

        ``gated``: otomatik güncelleme. Sonuç kalite kapısını geçemezse yazılmaz,
        ``PublishHeldError`` verilir ve iş kaydı ``held`` olarak kapanır (D-083).
        """
        job_id = self._deps.job_log.start(JOB_NAME)
        try:
            report = self._run(province, gated)
            self._deps.reports.write(report)
        except PublishHeldError as held:
            self._deps.job_log.hold(job_id, f"{province}: {held}")
            raise
        except Exception as error:
            self._deps.job_log.fail(job_id, str(error) or type(error).__name__)
            raise
        self._deps.job_log.succeed(job_id, len(report.records))
        return report

    def is_current(self, province: str) -> bool:
        """İlin yangın sonucu bugünkü girdilerle (arşiv, yangın tablosu, çekirdek motor) aynı mı."""
        deps = self._deps
        state = deps.store.state(province)
        if not state.access_versions:
            return True  # Çekirdek motor sonucu yok: hesaplanacak bir şey yok.
        inputs = self._inputs()
        if inputs.loaded is None or state.without_fire:
            return False
        expected = (
            inputs.data_version(state.access_versions),
            self._config.config_version,
            inputs.window.end,
        )
        return state.fire_versions == {expected}

    def _inputs(self) -> _Inputs:
        deps, config = self._deps, self._config
        tiles = forest_files(deps.catalog, config)
        products = counted_products(config)
        firms = archive_inputs.firms_files(
            deps.catalog, products, config.data_sources.firms.area.label
        )
        series = config.fire_history.firms_products
        spans = series_spans(
            series,
            config.data_sources.firms.near_real_time_of,
            lambda product: _first_day(deps.history.loaded_range([product])),
        )
        return _Inputs(
            files=(*tiles, *(archived for periods in firms.values() for _, archived in periods)),
            products=products,
            spans=tuple(spans),
            window=HistoryWindow.before(
                deps.clock.now().date(), config.fire_history.lookback_years
            ),
            loaded=deps.history.loaded_range(products),
        )

    def _run(self, province: str, gated: bool) -> FireReport:
        deps, config = self._deps, self._config
        deps.sources.ensure_current()
        corridor_m = config.forest.exit_corridor_length_km * 1000
        sites = deps.store.sites(province, corridor_m)
        if not sites:
            raise ConfigurationError(
                f"'{province}' için çekirdek motor sonucu yok. "
                f"Önce: tayers compute-access {province}"
            )
        inputs = self._inputs()
        products, window, loaded = inputs.products, inputs.window, inputs.loaded
        if loaded is None:
            raise ConfigurationError(
                f"Geçmiş yangın tablosunda {', '.join(products)} kaydı yok. "
                "Önce: tayers import-fires"
            )

        self._progress("Orman oranı ızgarası yükleniyor")
        meter = deps.meters.build(self._forest_grid(province))

        radius_m = config.fire_history.radius_km * 1000
        self._progress(f"Geçmiş yangınlar sayılıyor ({window.start} – {window.end})")
        detections = deps.history.detections_near(province, radius_m, window, inputs.spans)
        burned = deps.history.burned_area_near(province, radius_m, window)

        _require_exit_paths(province, sites)
        evaluator = _Evaluator(config, meter, detections, burned)
        records: list[ExposureRecord] = []
        for position, site in enumerate(sites, start=1):
            records.append(evaluator.evaluate(site))
            if position % _PROGRESS_EVERY == 0 or position == len(sites):
                self._progress(f"{position}/{len(sites)} yerleşim ölçüldü")

        data_version = inputs.data_version({site.access_data_version for site in sites})
        # Kapı veri hatalarına karşıdır; ayar sürümü değiştiyse değişiklik bilinçlidir (D-100).
        previous = {c for _, c, _ in deps.store.state(province).fire_versions}
        gated = gated and previous <= {config.config_version}
        self._progress("Kaydediliyor; tahliye risk puanları hesaplanıyor")
        result = deps.store.save_and_rescore(
            ExposureBatch(province, records, window.end, data_version, config.config_version),
            self._model.score_all,
            self._review if gated else None,
        )
        scores = result.scores
        own = {
            r.settlement_id: scores[r.settlement_id] for r in records if r.settlement_id in scores
        }
        summary = _summary(
            province,
            records,
            own,
            ranking_population=result.ranking_population,
            window=window,
            data_end=loaded[1] + timedelta(days=1),
            products=products,
            burned_available=burned is not None,
            data_version=data_version,
        )
        return FireReport(summary, sites, records, own)

    def _review(self, previous: Mapping[int, str], current: Mapping[int, str]) -> None:
        if reasons := self._gate.reasons(previous, current):
            raise PublishHeldError(reasons)

    def _forest_grid(self, province: str) -> ForestGrid:
        """Çekirdek motorla aynı alan ve anahtar: önbellekteki ızgara yeniden kullanılır."""
        deps, config = self._deps, self._config
        boundaries = deps.boundaries.read_province(
            province, config.settlement_matching.district_search_buffer_m
        )
        area = boundaries.province_boundary.bounds.expanded_by_km(
            config.road_graph.subgraph_radius_km
        )
        return load_forest_grid(deps.forest, deps.catalog, config, area)


def counted_products(config: AnalysisConfig) -> tuple[str, ...]:
    """Sayıma giren ürünler: serinin SP ürünleri ve ardlarını dolduran NRT eşleri (D-083, D-088).

    Yükleme NRT'yi SP'nin bittiği günden sonrasıyla sınırladığı için ikisi aynı günü saymaz;
    seri içindeki uydular da birbirinin aralığına girmez (``series_spans``).
    """
    firms = config.data_sources.firms
    products: list[str] = []
    for product in config.fire_history.firms_products:
        products.append(product)
        if (nrt := firms.near_real_time_of(product)) is not None:
            products.append(nrt)
    return tuple(products)


@dataclass(frozen=True, slots=True)
class _Inputs:
    """Bir hesabın arşiv ve tablo girdileri."""

    files: tuple[ArchivedFile, ...]
    products: tuple[str, ...]
    spans: tuple[ProductSpan, ...]
    window: HistoryWindow
    loaded: tuple[date, date] | None

    def data_version(self, access_versions: Iterable[str]) -> str:
        loaded = "yok" if self.loaded is None else f"{self.loaded[0]}..{self.loaded[1]}"
        series = "+".join(span.label() for span in self.spans)
        return files_version(
            self.files, *set(access_versions), f"firms-yuklu:{loaded}", f"seri:{series}"
        )


def _first_day(loaded: tuple[date, date] | None) -> date | None:
    return None if loaded is None else loaded[0]


def _require_exit_paths(province: str, sites: Sequence[FireSite]) -> None:
    """Çıkış sayısı kadar çıkış yolu saklanmış olmalı.

    V2 şemasından önce çalıştırılmış çekirdek motor sonuçlarında yol yoktur; o durumda bütün
    çıkışlar "ormansız 0" sayılır ve puan en riskli değere kayardı.
    """
    missing = [
        s.name
        for s in sites
        if s.node_disjoint_exits is not None and len(s.exit_paths) != s.node_disjoint_exits
    ]
    if missing:
        raise ConfigurationError(
            f"{len(missing)} yerleşimin çıkış yolları eksik (ör. {missing[0]}); çekirdek motor "
            f"sonuçları eski. Önce: tayers compute-access {province}"
        )


class _Evaluator:
    """Tek bir yerleşimin ölçümleri."""

    def __init__(
        self,
        config: AnalysisConfig,
        meter: ExposureMeter,
        detections: Mapping[int, int],
        burned: Mapping[int, float] | None,
    ) -> None:
        forest = config.forest
        self._meter = meter
        self._detections = detections
        self._burned = burned
        self._contact = ContactRule(forest.contact_min_ratio)
        self._contact_radius_m = forest.contact_radius_km * 1000
        self._edge_distance_m = forest.contact_edge_distance_m
        self._edge_cell_ratio = forest.contact_edge_cell_min_ratio
        self._corridor_length_m = forest.exit_corridor_length_km * 1000
        self._corridor_width_m = forest.exit_corridor_width_m
        self._forested_min = forest.forested_exit_min_ratio
        self._history_radius_m = config.fire_history.radius_km * 1000

    def evaluate(self, site: FireSite) -> ExposureRecord:
        meter = self._meter
        surrounding = meter.surrounding_forest_ratio(site.footprint_wkt, self._contact_radius_m)
        near_edge = meter.forest_near_edge(
            site.footprint_wkt, self._edge_distance_m, self._edge_cell_ratio
        )
        count = self._detections.get(site.settlement_id, 0)
        area_km2 = meter.buffer_area_km2(site.footprint_wkt, self._history_radius_m)
        corridors = (
            ()
            if site.node_disjoint_exits is None
            else tuple(
                meter.corridor_forest_ratio(path, self._corridor_length_m, self._corridor_width_m)
                for path in site.exit_paths
            )
        )
        exits = (
            None
            if site.node_disjoint_exits is None
            else classify_exits(corridors, self._forested_min)
        )
        capacity = site.bottleneck_capacity_vph
        return ExposureRecord(
            settlement_id=site.settlement_id,
            forest_ratio_1km=surrounding,
            forest_near_edge=near_edge,
            forest_contact=self._contact.is_contact(surrounding, near_edge),
            exit_forest_ratio=exits.best_ratio if exits else None,
            forest_exits=exits.forest_exits if exits else None,
            non_forest_exits=exits.non_forest_exits if exits else None,
            pop_per_capacity=(
                site.population / capacity
                if exits and site.population is not None and capacity
                else None
            ),
            fires_10y_count=count,
            fires_10y_density=count / area_km2 if area_km2 > 0 else 0.0,
            burned_ha_10y=(
                self._burned.get(site.settlement_id, 0.0) if self._burned is not None else None
            ),
            exit_forest_ratios=corridors,
        )


def _summary(  # noqa: PLR0913 - özetin her alanı ayrı bir girdidir
    province: str,
    records: Sequence[ExposureRecord],
    scores: Mapping[int, RiskScore],
    *,
    ranking_population: int,
    window: HistoryWindow,
    data_end: date,
    products: tuple[str, ...],
    burned_available: bool,
    data_version: str,
) -> FireSummary:
    contact = [r for r in records if r.forest_contact]
    return FireSummary(
        province=province,
        settlements=len(records),
        forest_contact=len(contact),
        scored=len(scores),
        unscored_contact=sum(1 for r in contact if not r.scorable),
        by_class=dict(Counter(score.risk_class for score in scores.values())),
        single_exit=sum(
            1
            for r in records
            if r.scorable and (r.forest_exits or 0) + (r.non_forest_exits or 0) == 1
        ),
        rescored_population=ranking_population,
        history_window=window,
        history_data_end=data_end,
        firms_products=products,
        burned_area_available=burned_available,
        data_version=data_version,
    )

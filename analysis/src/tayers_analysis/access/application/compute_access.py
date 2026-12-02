"""Kullanım senaryosu: bir ilin yerleşimleri için çekirdek motoru çalıştırmak (Bölüm 7.2).

Akış: arşivden girdileri bul → yerleşimleri oku → OSM kesitinden yol grafını kur → WorldCover'dan
orman oranı ızgarasını yükle → her yerleşim için kaynak düğümlerini, güvenli bölgeyi ve çıkış
ölçütlerini hesapla → yol ağını ve sonuçları tek işlemde kaydet → rapor yaz.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from tayers_analysis.access.application.ports import (
    AccessRecord,
    AccessReport,
    AccessReportWriter,
    AccessResults,
    AccessStore,
    AccessSummary,
    AuditArea,
    CriticalRoad,
    ExitAudit,
    ExitPathRecord,
    NetworkGeometry,
    NetworkGeometryFactory,
    RoadCrossingCounter,
    RoadData,
    RoadNetworkSource,
    SettlementSite,
    edge_index,
    edge_record_id,
)
from tayers_analysis.access.domain.access import (
    AccessAnalyzer,
    AccessProblem,
    AccessResult,
    ExitPath,
)
from tayers_analysis.access.domain.audit import (
    AuditFlag,
    audit_exits,
    is_inconsistent,
    roads_unmapped,
)
from tayers_analysis.access.domain.cova import CovaRule, assess
from tayers_analysis.access.domain.flow import NetworkSolver
from tayers_analysis.access.domain.gate import ExitChangeGate
from tayers_analysis.access.domain.road_network import RoadNetwork
from tayers_analysis.access.domain.safe_zone import (
    SafeZone,
    SafeZoneCandidate,
    SafeZoneRules,
    SafeZoneTier,
    select_safe_zone,
)
from tayers_analysis.archive.application import inputs as archive_inputs
from tayers_analysis.archive.application.catalog import ArchiveCatalog, ArchivedFile, files_version
from tayers_analysis.archive.application.forest_inputs import forest_files, load_forest_grid
from tayers_analysis.shared.application.config import AnalysisConfig
from tayers_analysis.shared.application.errors import ConfigurationError, PublishHeldError
from tayers_analysis.shared.application.ports import (
    BoundarySource,
    ForestGrid,
    ForestGridSource,
    JobLog,
    OsmExtractor,
    SourceGuard,
)
from tayers_analysis.shared.domain.geo import Coordinate
from tayers_analysis.shared.domain.naming import normalize_settlement_name

JOB_NAME = "compute-access"


_PROGRESS_EVERY = 50


_TIER_ORDER = (SafeZoneTier.STRICT, SafeZoneTier.RELAXED, SafeZoneTier.DISTRICT)


@dataclass(frozen=True, slots=True)
class AccessDependencies:
    """Kullanım senaryosunun portları (her biri tek bir sorumluluk)."""

    catalog: ArchiveCatalog
    boundaries: BoundarySource
    extractor: OsmExtractor
    roads: RoadNetworkSource
    geometry: NetworkGeometryFactory
    forest: ForestGridSource
    store: AccessStore
    job_log: JobLog
    reports: AccessReportWriter
    solver: Callable[[RoadNetwork], NetworkSolver]
    crossings: RoadCrossingCounter  # Bağımsız denetim (D-075).
    sources: SourceGuard  # Kaynak tabloları arşivle eşit (D-080).


class ComputeAccess:
    """Bir ilin çıkış ölçütlerini hesaplar ve kaydeder."""

    def __init__(
        self,
        dependencies: AccessDependencies,
        config: AnalysisConfig,
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        self._deps = dependencies
        self._config = config
        self._progress = progress
        gate = config.automation.publish_gate
        self._gate = ExitChangeGate(gate.max_exit_change_ratio, gate.max_scored_drop_ratio)

    def is_current(self, province: str) -> bool:
        """İlin sonuçları bugünkü arşiv dosyaları, eşleştirme ve ayarlarla mı üretilmiş."""
        state = self._deps.store.state(province)
        if state.without_result:
            return False
        expected = (
            self._data_version(self._inputs(), state.match_version),
            self._config.config_version,
        )
        return state.versions == {expected}

    def execute(self, province: str, *, gated: bool = False) -> AccessReport:
        """İli hesaplar; hata olursa iş kaydı ``failed`` olarak kapanır.

        ``gated`` (otomatik güncelleme): sonuç kalite kapısını geçemezse yazılmaz,
        ``PublishHeldError`` verilir ve iş ``held`` kapanır (D-084).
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

    # -- adımlar -------------------------------------------------------------------------

    def _inputs(self) -> tuple[ArchivedFile, ...]:
        catalog = self._deps.catalog
        adm1, adm2 = archive_inputs.boundary_files(catalog)
        return (
            archive_inputs.osm_file(catalog),
            adm1,
            adm2,
            *archive_inputs.tuik_files(catalog),
            *forest_files(catalog, self._config),
        )

    @staticmethod
    def _data_version(inputs: Sequence[ArchivedFile], match_version: str | None) -> str:
        """Arşiv dosyaları ve ilin eşleştirme sürümü: yerleşim alanları değişince de yenilenir."""
        return files_version(inputs, f"eslestirme:{match_version or 'yok'}")

    def _review(
        self, previous: Mapping[int, int | None], current: Mapping[int, int | None]
    ) -> None:
        if reasons := self._gate.reasons(previous, current):
            raise PublishHeldError(reasons)

    def _run(self, province: str, gated: bool) -> AccessReport:
        deps, config = self._deps, self._config
        sites = deps.store.settlements(province)
        if not sites:
            raise ConfigurationError(
                f"'{province}' için yerleşim yok. Önce: tayers match-settlements {province}"
            )
        inputs = self._inputs()
        osm = inputs[0]
        deps.sources.ensure_current()
        boundaries = deps.boundaries.read_province(
            province, config.settlement_matching.district_search_buffer_m
        )
        area = boundaries.province_boundary.bounds.expanded_by_km(
            config.road_graph.subgraph_radius_km
        )
        self._progress("Yol ağı kuruluyor")
        extract = deps.extractor.extract(deps.catalog.absolute_path(osm), osm.checksum, area)
        roads = deps.roads.read(extract, config.road_graph)
        self._progress(
            f"{roads.network.node_count} kavşak, {len(roads.network.edges)} yol parçası; "
            "orman oranı ızgarası yükleniyor"
        )
        forest = load_forest_grid(deps.forest, deps.catalog, config, area)
        centers = {
            name: roads.towns.get(normalize_settlement_name(name), boundary.center)
            for name, boundary in boundaries.districts.items()
        }
        evaluator = _Evaluator(
            config=config,
            roads=roads,
            geometry=deps.geometry.build(roads),
            forest=forest,
            district_centers=centers,
            analyzer=AccessAnalyzer(
                roads.network,
                deps.solver(roads.network),
                config.road_graph.max_counted_exits,
            ),
        )
        records: list[AccessRecord] = []
        for position, site in enumerate(sites, start=1):
            records.append(evaluator.evaluate(site))
            if position % _PROGRESS_EVERY == 0 or position == len(sites):
                self._progress(f"{position}/{len(sites)} yerleşim hesaplandı")

        self._progress("Bağımsız denetim: ham OSM'de alan sınırını kesen yollar sayılıyor")
        audits = self._audit(extract, sites, records, roads)
        records = [
            replace(
                r,
                location_doubt=AuditFlag.LOCATION_DOUBT in audits[r.settlement_id].flags,
                roads_unmapped=roads_unmapped(r.node_disjoint_exits, audits[r.settlement_id].flags),
            )
            for r in records
        ]

        state = deps.store.state(province)
        data_version = self._data_version(inputs, state.match_version)
        # Kapı veri hatalarına karşıdır; ayar sürümü değiştiyse değişiklik bilinçlidir (D-100).
        gated = gated and {c for _, c in state.versions} <= {config.config_version}
        deps.store.replace_results(
            AccessResults(
                province=province,
                roads=roads,
                safe_tiers=evaluator.safe_tiers,
                records=records,
                data_version=data_version,
                config_version=config.config_version,
            ),
            self._review if gated else None,
        )
        return AccessReport(
            _summary(province, records, data_version, audits), sites, records, audits
        )

    def _audit(
        self,
        extract: Path,
        sites: Sequence[SettlementSite],
        records: Sequence[AccessRecord],
        roads: RoadData,
    ) -> dict[int, ExitAudit]:
        """Motor sayısını ham OSM sayımıyla karşılaştırır (D-075, D-077)."""
        rules = self._config.road_graph
        counted = self._deps.crossings.count(
            extract,
            [AuditArea(s.footprint_wkt, s.point) for s in sites],
            frozenset(rules.excluded_highway_classes),
            rules.audit_center_radius_m,
        )
        return {
            site.settlement_id: ExitAudit(
                crossings,
                audit_exits(record.node_disjoint_exits, crossings),
                _critical_roads(site.point, record.critical_edge_ids, roads),
            )
            for site, record, crossings in zip(sites, records, counted, strict=True)
        }


def _critical_roads(
    point: Coordinate, edge_ids: Sequence[int], roads: RoadData
) -> tuple[CriticalRoad, ...]:
    """Kritik kenarlar: OSM yolu, orta noktası ve yerleşime uzaklığı (yakından uzağa)."""
    found = []
    for edge_id in edge_ids:
        index = edge_index(edge_id)
        line = roads.geometries[index]
        middle = line[len(line) // 2]
        found.append(
            CriticalRoad(
                roads.network.edges[index].osm_way_id, middle, round(point.distance_m(middle))
            )
        )
    return tuple(sorted(found, key=lambda road: road.distance_m))


class _Evaluator:
    """Tek bir yerleşimin ölçütleri; düğüm orman oranlarını önbelleğe alır."""

    def __init__(  # noqa: PLR0913 - her biri ayrı bir girdi
        self,
        *,
        config: AnalysisConfig,
        roads: RoadData,
        geometry: NetworkGeometry,
        forest: ForestGrid,
        district_centers: dict[str, Coordinate],
        analyzer: AccessAnalyzer,
    ) -> None:
        self._config = config
        self._roads = roads
        self._geometry = geometry
        self._forest = forest
        self._analyzer = analyzer
        safe = config.safe_zone
        self._rules = SafeZoneRules(
            min_distance_m=safe.min_distance_km * 1000,
            max_forest_ratio=safe.max_forest_ratio,
            relaxed_max_forest_ratio=safe.relaxed_max_forest_ratio,
        )
        self._connecting = roads.network.nodes_on(safe.connecting_road_classes)
        self._fallback = roads.network.nodes_on(safe.district_fallback_road_classes)
        self._near_center = {
            district: frozenset(geometry.nodes_within(center, safe.district_center_radius_m))
            for district, center in district_centers.items()
        }
        self._forest_cache: dict[int, float | None] = {}
        self._cova = [
            CovaRule(r.min_households, r.max_households, r.min_exits, r.max_households_per_exit)
            for r in config.cova_min_exits
        ]
        self.safe_tiers: dict[int, SafeZoneTier] = {}

    def evaluate(self, site: SettlementSite) -> AccessRecord:
        sources = self._geometry.source_nodes(
            site.footprint_wkt, self._config.road_graph.max_source_distance_m
        )
        if not sources:
            return _unscored(site)
        radius_m = self._config.road_graph.subgraph_radius_km * 1000
        nearby = self._geometry.nodes_within(site.point, radius_m)
        zone = self._safe_zone(site, nearby)
        if zone.tier is SafeZoneTier.NONE:
            return _unscored(site)
        for node in zone.nodes:
            current = self.safe_tiers.get(node)
            if current is None or _TIER_ORDER.index(zone.tier) < _TIER_ORDER.index(current):
                self.safe_tiers[node] = zone.tier
        allowed = frozenset(nearby)
        result = self._analyzer.analyse(
            AccessProblem(sources.nodes, zone.nodes, allowed, sources_outside=not sources.inside)
        )
        if result.node_disjoint_exits == 0:
            result = self._past_fragment(site, sources.nodes, zone, allowed) or result
        return self._record(site, zone, result)

    def _past_fragment(
        self, site: SettlementSite, sources: frozenset[int], zone: SafeZone, allowed: frozenset[int]
    ) -> AccessResult | None:
        """Kaynaklar ağdan kopuk bir yol parçasındaysa, yakındaki asıl ağdan yeniden say (D-107).

        OSM'de bağlantısı çizilmemiş kısa bir orman yolu köyü sıfır çıkışlı gösterir. Parça
        güvenli bölgeye hiç değmiyorsa kaynak, ``max_source_distance_m`` içinde parçanın
        dışındaki en yakın düğüm olur. Öyle bir düğüm yoksa (Adalar gibi) sıfır kalır.
        """
        fragment = self._roads.network.component(sources)
        if fragment & zone.nodes:
            return None
        node = self._geometry.nearest_node(
            site.footprint_wkt, self._config.road_graph.max_source_distance_m, fragment
        )
        if node is None:
            return None
        return self._analyzer.analyse(
            AccessProblem(frozenset({node}), zone.nodes, allowed, sources_outside=True)
        )

    def _safe_zone(self, site: SettlementSite, nearby: dict[int, float]) -> SafeZone:
        near_center = self._near_center.get(site.district, frozenset())
        min_distance = self._rules.min_distance_m
        candidates = [
            SafeZoneCandidate(
                node=node,
                distance_m=distance,
                forest_ratio=self._forest_ratio(node) if node in self._connecting else None,
                on_connecting_road=node in self._connecting,
                on_district_fallback_road=node in self._fallback,
                near_district_center=node in near_center,
            )
            for node, distance in nearby.items()
            if distance >= min_distance and (node in self._connecting or node in self._fallback)
        ]
        return select_safe_zone(candidates, self._rules)

    def _forest_ratio(self, node: int) -> float | None:
        if node not in self._forest_cache:
            self._forest_cache[node] = self._forest.ratio_around(
                self._roads.coordinates[node], self._config.safe_zone.forest_check_radius_m
            )
        return self._forest_cache[node]

    def _record(self, site: SettlementSite, zone: SafeZone, result: AccessResult) -> AccessRecord:
        network = self._roads.network
        exits = result.node_disjoint_exits
        exit_lanes = sum(network.edge(path.first_edge).lanes for path in result.exits)
        cova = assess(site.households, exits, self._cova) if site.households else None
        ucsb = self._config.ucsb_comparison
        return AccessRecord(
            settlement_id=site.settlement_id,
            safe_zone_status=zone.tier,
            edge_disjoint_exits=result.edge_disjoint_exits,
            node_disjoint_exits=exits,
            ucsb_style_exits=self._geometry.crossing_roads(
                site.footprint_wkt,
                ucsb.footprint_buffer_km * 1000,
                frozenset(ucsb.excluded_road_classes),
            ),
            worst_single_closure_exits=result.worst_single_closure_exits,
            critical_edge_ids=tuple(edge_record_id(e) for e in result.critical_edges),
            critical_node_ids=tuple(network.osm_node_id(n) for n in result.critical_nodes),
            best_path_ids=tuple(edge_record_id(e) for e in result.best_path),
            bottleneck_capacity_vph=result.bottleneck_capacity_vph,
            households_per_exit=(
                site.households / exits if site.households is not None and exits else None
            ),
            pop_per_lane=(
                site.population / exit_lanes if site.population is not None and exit_lanes else None
            ),
            cova_required_exits=cova.required_exits if cova else None,
            cova_deficit=cova.deficit if cova else None,
            exit_paths=tuple(
                _exit_path_record(network, path, edge_record_id)
                for path in result.exits
                if path.edges
            ),
        )


def _exit_path_record(
    network: RoadNetwork, path: ExitPath, edge_record_id: Callable[[int], int]
) -> ExitPathRecord:
    edges = [network.edge(e) for e in path.edges]
    length = sum(e.length_m for e in edges)
    track = sum(e.length_m for e in edges if e.is_track)
    return ExitPathRecord(
        edge_ids=tuple(edge_record_id(e) for e in path.edges),
        length_m=length,
        track_ratio=round(track / length, 4) if length else 0.0,
    )


def _unscored(site: SettlementSite) -> AccessRecord:
    """Güvenli bölge ya da yol bağlantısı yok: puanlanmaz (Bölüm 7.2/5)."""
    return AccessRecord(
        settlement_id=site.settlement_id,
        safe_zone_status=SafeZoneTier.NONE,
        edge_disjoint_exits=None,
        node_disjoint_exits=None,
        ucsb_style_exits=None,
        worst_single_closure_exits=None,
        critical_edge_ids=(),
        critical_node_ids=(),
        best_path_ids=(),
        bottleneck_capacity_vph=None,
        households_per_exit=None,
        pop_per_lane=None,
        cova_required_exits=None,
        cova_deficit=None,
    )


def _summary(
    province: str,
    records: Sequence[AccessRecord],
    data_version: str,
    audits: Mapping[int, ExitAudit],
) -> AccessSummary:
    scored = [r for r in records if r.node_disjoint_exits is not None]
    return AccessSummary(
        province=province,
        settlements=len(records),
        evaluated=len(scored),
        by_tier=dict(Counter(r.safe_zone_status.value for r in records)),
        single_exit=sum(1 for r in scored if r.node_disjoint_exits == 1),
        no_exit=sum(1 for r in scored if r.node_disjoint_exits == 0),
        cova_deficit=sum(1 for r in records if r.cova_deficit),
        data_version=data_version,
        audit_inconsistent=sum(1 for a in audits.values() if is_inconsistent(a.flags)),
        audit_to_review=sum(1 for a in audits.values() if a.flags and not is_inconsistent(a.flags)),
    )

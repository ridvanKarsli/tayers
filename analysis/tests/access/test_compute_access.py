"""ComputeAccess kullanım senaryosu; dış dünya sahte, domain ve çözücü gerçek."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tayers_analysis.access.application.compute_access import (
    JOB_NAME,
    AccessDependencies,
    ComputeAccess,
)
from tayers_analysis.access.application.ports import (
    AccessReport,
    AccessResults,
    AccessState,
    AuditArea,
    ExitReview,
    NetworkGeometry,
    RoadData,
    SettlementSite,
    SourceNodes,
)
from tayers_analysis.access.domain.audit import AuditFlag, RoadCrossings
from tayers_analysis.access.domain.flow import PythonNetworkSolver
from tayers_analysis.access.domain.road_network import RoadEdge, RoadNetwork
from tayers_analysis.access.domain.safe_zone import SafeZoneTier
from tayers_analysis.archive.application.catalog import ArchivedFile
from tayers_analysis.shared.application.config import RoadGraph
from tayers_analysis.shared.application.errors import ConfigurationError, PublishHeldError
from tayers_analysis.shared.application.ports import AdminBoundaries, ForestGrid, LandCoverWeights
from tayers_analysis.shared.domain.geo import BoundingBox, Coordinate
from tayers_analysis.shared.infrastructure.config.yaml_config_loader import load_analysis_config
from tests.conftest import REPO_CONFIG_PATH
from tests.fakes import SourceGuardSpy

CONFIG = load_analysis_config(REPO_CONFIG_PATH)
AT = datetime(2026, 10, 30, tzinfo=UTC)
FILES = {
    "osm": [ArchivedFile("osm", "raw/osm/d/tr.osm.pbf", "a" * 64, AT)],
    "geoboundaries": [
        ArchivedFile("geoboundaries", "raw/g/d/geoBoundaries-TUR-ADM1.geojson", "b" * 64, AT),
        ArchivedFile("geoboundaries", "raw/g/d/geoBoundaries-TUR-ADM2.geojson", "c" * 64, AT),
    ],
    "tuik": [ArchivedFile("tuik", "raw/tuik/d/m.xls", "d" * 64, AT)],
    "worldcover": [ArchivedFile("worldcover", "raw/w/d/N36E027.tif", "e" * 64, AT)],
    "corine": [ArchivedFile("corine", "raw/c/d/CLC2018_N36E027.tif", "c" * 64, AT)],
}


def edge(index: int, u: int, v: int, road_class: str = "secondary") -> RoadEdge:
    return RoadEdge(index, 500 + index, u, v, road_class, 1000.0, 1, True, 1200, False)


# Köy düğümü 0; iki ayrı yol 1 ve 2 üzerinden güvenli düğüm 3'e (secondary yolda).
NETWORK = RoadNetwork(
    [10, 11, 12, 13, 14],
    [edge(0, 0, 1), edge(1, 1, 3), edge(2, 0, 2), edge(3, 2, 3), edge(4, 3, 4, "trunk")],
)
COORDINATES = [Coordinate(28.0 + 0.01 * n, 37.0) for n in range(5)]
ROADS = RoadData(NETWORK, COORDINATES, [(c, c) for c in COORDINATES], {}, 0)
DISTANCES = {0: 0.0, 1: 1000.0, 2: 1000.0, 3: 2500.0, 4: 3500.0}


@dataclass
class Box:
    def contains(self, point: Coordinate) -> bool:
        return True

    def is_near(self, point: Coordinate) -> bool:
        return True

    @property
    def bounds(self) -> BoundingBox:
        return BoundingBox(27.9, 36.9, 28.1, 37.1)

    @property
    def wkt(self) -> str:
        return "MULTIPOLYGON EMPTY"

    @property
    def center(self) -> Coordinate:
        return Coordinate(28.04, 37.0)


@dataclass
class Geometry:
    sources: frozenset[int] = frozenset({0})
    nearest: int | None = None

    def source_nodes(self, footprint_wkt: str, max_distance_m: float) -> SourceNodes:
        return SourceNodes(self.sources if footprint_wkt != "UZAK" else frozenset(), inside=True)

    def nearest_node(
        self, footprint_wkt: str, max_distance_m: float, excluded: frozenset[int]
    ) -> int | None:
        return None if self.nearest in excluded else self.nearest

    def nodes_within(self, point: Coordinate, radius_m: float) -> dict[int, float]:
        return {n: d for n, d in DISTANCES.items() if d <= radius_m}

    def crossing_roads(self, footprint_wkt: str, buffer_m: float, excluded: frozenset[str]) -> int:
        return 2


@dataclass
class Forest:
    ratio: float | None = 0.05

    def ratio_around(self, point: Coordinate, radius_m: float) -> float | None:
        return self.ratio

    def cells_within(self, area_wkt: str) -> Sequence[tuple[float, float]]:
        return []


@dataclass
class World:
    sites: list[SettlementSite] = field(
        default_factory=lambda: [
            SettlementSite(1, "Köy", "Ula", Coordinate(28.0, 37.0), "ALAN", 270, 100, True),
            SettlementSite(2, "Mezra", "Ula", Coordinate(28.0, 37.0), "ALAN", None, None, True),
            SettlementSite(3, "Kopuk", "Ula", Coordinate(28.0, 37.0), "UZAK", 50, 19, True),
        ]
    )
    forest: Forest = field(default_factory=Forest)
    files: dict[str, list[ArchivedFile]] = field(default_factory=lambda: dict(FILES))
    saved: list[AccessResults] = field(default_factory=list)
    jobs: list[tuple[str, object]] = field(default_factory=list)
    reports: list[AccessReport] = field(default_factory=list)
    progress: list[str] = field(default_factory=list)
    audited: list[AuditArea] = field(default_factory=list)
    roads: RoadData = ROADS
    sources: SourceGuardSpy = field(default_factory=SourceGuardSpy)
    access_state: AccessState = AccessState(frozenset(), 3, "eslesme-v1")
    previous_exits: dict[int, int | None] = field(default_factory=dict)
    geometry: Geometry = field(default_factory=Geometry)

    # portlar
    def latest_files(self, source: str) -> Sequence[ArchivedFile]:
        return self.files.get(source, [])

    def absolute_path(self, archived: ArchivedFile) -> Path:
        return Path("/veri") / archived.file_path

    def read_province(self, province: str, search_buffer_m: float) -> AdminBoundaries:
        return AdminBoundaries(province, Box(), {"Ula": Box()})

    def extract(self, source: Path, source_checksum: str, area: BoundingBox) -> Path:
        return Path("/kesit.osm.pbf")

    def count(
        self,
        osm_extract: Path,
        areas: Sequence[AuditArea],
        excluded_classes: frozenset[str],
        center_radius_m: float,
    ) -> list[RoadCrossings]:
        # Köy: 2 kesişim (motorun 2 çıkışı sığar); Mezra: 2 çıkışa 1 kesişim (tutarsız);
        # Kopuk: değerlendirilmedi; merkezinde ne yol ne yapı var, konum kuşkulu (D-078).
        assert osm_extract == Path("/kesit.osm.pbf")
        assert "footway" in excluded_classes
        assert center_radius_m == CONFIG.road_graph.audit_center_radius_m
        self.audited = list(areas)
        return [
            RoadCrossings(2, 2, 0, 2, 4),
            RoadCrossings(1, 1, 0, 1, 0),
            RoadCrossings(0, 0, 0, 0, 0),
        ][: len(areas)]

    def read(self, path: Path, rules: RoadGraph) -> RoadData:
        return self.roads

    def build(self, roads: RoadData) -> NetworkGeometry:
        return self.geometry

    def load(  # noqa: PLR0913 - portun imzası
        self,
        tiles: Sequence[Path],
        area: BoundingBox,
        forest_classes: Sequence[int],
        aggregation_pixels: int,
        cache_key: str,
        *,
        land_cover: LandCoverWeights | None = None,
    ) -> ForestGrid:
        self.land_cover = land_cover
        return self.forest

    def settlements(self, province: str) -> Sequence[SettlementSite]:
        return self.sites

    def replace_results(self, results: AccessResults, review: ExitReview | None = None) -> int:
        if review is not None:
            review(
                self.previous_exits,
                {r.settlement_id: r.node_disjoint_exits for r in results.records},
            )
        self.saved.append(results)
        return len(results.records)

    def state(self, province: str) -> AccessState:
        return self.access_state

    def hold(self, job_id: int, reason: str) -> None:
        self.jobs.append(("hold", reason))

    def start(self, job_name: str) -> int:
        self.jobs.append(("start", job_name))
        return 1

    def succeed(self, job_id: int, items: int) -> None:
        self.jobs.append(("succeed", items))

    def fail(self, job_id: int, error: str) -> None:
        self.jobs.append(("fail", error))

    def write(self, report: AccessReport) -> Sequence[Path]:
        self.reports.append(report)
        return []

    def use_case(self) -> ComputeAccess:
        world = self

        class Roads:
            def read(self, path: Path, rules: RoadGraph) -> RoadData:
                return world.read(path, rules)

        return ComputeAccess(
            AccessDependencies(
                catalog=self,
                boundaries=self,
                extractor=self,
                roads=Roads(),
                geometry=self,
                forest=self,
                store=self,
                job_log=self,
                reports=self,
                solver=PythonNetworkSolver,
                crossings=self,
                sources=self.sources,
            ),
            CONFIG,
            self.progress.append,
        )


def test_computes_saves_and_reports() -> None:
    world = World()

    report = world.use_case().execute("Muğla")

    records = {r.settlement_id: r for r in report.records}
    village = records[1]
    assert village.safe_zone_status is SafeZoneTier.STRICT
    assert (village.edge_disjoint_exits, village.node_disjoint_exits) == (2, 2)
    assert village.worst_single_closure_exits == 1
    assert village.bottleneck_capacity_vph == 2400
    assert village.households_per_exit == 50
    assert village.pop_per_lane == 135  # 270 kişi / 2 şerit
    assert (village.cova_required_exits, village.cova_deficit) == (2, False)
    # İki düğüm-ayrık çıkış (0-1-3 ve 0-2-3); kenar kimlikleri indeks + 1, yerleşimden dışarı.
    assert sorted(p.edge_ids for p in village.exit_paths) == [(1, 2), (3, 4)]
    assert {p.length_m for p in village.exit_paths} == {2000.0}
    assert {p.track_ratio for p in village.exit_paths} == {0.0}
    assert village.ucsb_style_exits == 2
    assert village.best_path_ids == (1, 2)  # Kenar kimlikleri = indeks + 1
    hamlet = records[2]
    assert hamlet.node_disjoint_exits == 2
    assert (hamlet.households_per_exit, hamlet.cova_deficit) == (None, None)
    cut_off = records[3]
    assert cut_off.safe_zone_status is SafeZoneTier.NONE
    assert cut_off.node_disjoint_exits is None
    assert cut_off.exit_paths == ()
    # Bağımsız denetim (D-075): köyün 2 çıkışı 2 kesişime sığar; ulaşılamayan yerleşimde çıkış
    # bayrağı yok, ama merkezinde ne yol ne yapı olduğu için konum kuşkulu (D-078).
    assert report.audits[1].flags == ()
    assert report.audits[2].flags == (
        AuditFlag.EXITS_EXCEED_CROSSINGS,
        AuditFlag.MANY_EXITS_FEW_ROADS,
    )
    assert report.audits[3].flags == (AuditFlag.LOCATION_DOUBT,)
    assert [r.location_doubt for r in report.records] == [False, False, True]  # Kayda da (D-079).
    assert not any(r.roads_unmapped for r in report.records)
    assert [a.footprint_wkt for a in world.audited] == ["ALAN", "ALAN", "UZAK"]
    assert world.sources.calls == 1  # Kaynak tabloları arşivle eşitlendi (D-080).
    assert {a.center for a in world.audited} == {Coordinate(28.0, 37.0)}
    assert (report.summary.audit_inconsistent, report.summary.audit_to_review) == (1, 1)

    (saved,) = world.saved
    assert saved.safe_tiers == {3: SafeZoneTier.STRICT, 4: SafeZoneTier.STRICT}
    assert saved.config_version == CONFIG.config_version
    assert len(saved.data_version) == 16
    assert report.summary.evaluated == 2
    assert report.summary.by_tier == {"strict": 2, "none": 1}
    assert world.jobs == [("start", JOB_NAME), ("succeed", 3)]
    assert world.reports == [report]
    assert any("3/3" in line for line in world.progress)


def test_forested_surroundings_fall_back_to_relaxed_then_district() -> None:
    relaxed = World(forest=Forest(0.15)).use_case().execute("Muğla")
    district = World(forest=Forest(0.9)).use_case().execute("Muğla")

    assert relaxed.records[0].safe_zone_status is SafeZoneTier.RELAXED
    # İlçe merkezine 3 km içindeki trunk düğümü (3) kabul edilir.
    assert district.records[0].safe_zone_status is SafeZoneTier.DISTRICT


def test_missing_forest_data_means_no_strict_safe_zone() -> None:
    report = World(forest=Forest(None)).use_case().execute("Muğla")

    assert report.records[0].safe_zone_status is SafeZoneTier.DISTRICT


def test_province_without_settlements_points_to_step_3() -> None:
    world = World(sites=[])

    with pytest.raises(ConfigurationError, match="match-settlements"):
        world.use_case().execute("Muğla")
    assert world.jobs[-1][0] == "fail"


def test_missing_worldcover_points_to_fetch() -> None:
    world = World()
    world.files["worldcover"] = []

    with pytest.raises(ConfigurationError, match="fetch worldcover"):
        world.use_case().execute("Muğla")


def test_single_exit_reports_the_critical_road_location() -> None:
    # Köy (0) yalnızca 0-1 parçasıyla ağa bağlı; ötesinde iki yol 3'e gider. 0-1 kapanırsa köy
    # kopar: denetim raporu bu parçanın OSM yolunu ve yerini verir (elle kontrol için).
    network = RoadNetwork(
        [10, 11, 12, 13, 14],
        [edge(0, 0, 1), edge(1, 1, 3), edge(2, 1, 2), edge(3, 2, 3), edge(4, 3, 4, "trunk")],
    )
    lines = [[COORDINATES[e.u], COORDINATES[e.v]] for e in network.edges]
    world = World(roads=RoadData(network, COORDINATES, lines, {}, 0))

    report = world.use_case().execute("Muğla")

    village = next(r for r in report.records if r.settlement_id == 1)
    assert (village.edge_disjoint_exits, village.critical_edge_ids) == (1, (1,))
    (road,) = report.audits[1].critical_roads
    assert road.osm_way_id == 500
    assert road.location == COORDINATES[1]  # İki noktalı çizginin ortası: ikinci nokta.
    assert road.distance_m == pytest.approx(890, abs=5)  # 0,01° boylam, 37° enlemde.
    assert report.audits[3].critical_roads == ()  # Değerlendirilemeyen yerleşimde yok.


def test_gated_run_holds_when_many_exit_counts_change() -> None:
    world = World(previous_exits={1: 5, 2: 5, 3: None})

    with pytest.raises(PublishHeldError, match="bağımsız çıkış"):
        world.use_case().execute("Muğla", gated=True)

    assert world.saved == []
    assert world.jobs[-1][0] == "hold"


def test_gate_is_open_when_the_config_version_changed() -> None:
    """D-100: ayar (yöntem) değişince sonuçların değişmesi beklenir; kapı bekletmez."""
    world = World(previous_exits={1: 5, 2: 5, 3: None})
    world.access_state = AccessState(frozenset({("eski-veri", "2026.10.13")}), 0, "eslesme-v1")

    world.use_case().execute("Muğla", gated=True)

    assert len(world.saved) == 1


def test_gate_is_open_without_previous_results_and_without_gated_flag() -> None:
    first = World()
    changed = World(previous_exits={1: 5, 2: 5})

    first.use_case().execute("Muğla", gated=True)
    changed.use_case().execute("Muğla")

    assert len(first.saved) == len(changed.saved) == 1


def test_province_is_current_only_with_same_files_match_and_config() -> None:
    world = World()
    world.use_case().execute("Muğla")
    (saved,) = world.saved
    stored = frozenset({(saved.data_version, saved.config_version)})

    world.access_state = AccessState(stored, 0, "eslesme-v1")
    assert world.use_case().is_current("Muğla")
    world.access_state = AccessState(stored, 0, "eslesme-v2")
    assert not world.use_case().is_current("Muğla")  # yeniden eşleştirildi
    world.access_state = AccessState(stored, 1, "eslesme-v1")
    assert not world.use_case().is_current("Muğla")  # sonucu olmayan yerleşim


# Asıl ağ (0–4) ve köyün yanındaki kopuk orman yolu parçası (5–6).
FRAGMENTED = RoadNetwork(
    [10, 11, 12, 13, 14, 15, 16],
    [*NETWORK.edges, edge(5, 5, 6, "track")],
)
FRAGMENTED_COORDINATES = [*COORDINATES, Coordinate(27.99, 37.0), Coordinate(27.98, 37.0)]
FRAGMENTED_ROADS = RoadData(
    FRAGMENTED, FRAGMENTED_COORDINATES, [(c, c) for c in FRAGMENTED_COORDINATES], {}, 0
)


@pytest.mark.parametrize(("nearest", "exits"), [(0, 1), (None, 0), (6, 0)])
def test_fragment_sources_fall_back_to_the_nearby_network(nearest: int | None, exits: int) -> None:
    # Köy kopuk parçadaysa çıkışlar 1 km içindeki asıl ağ düğümünden sayılır (D-107; dışarıdan
    # seçilen kaynak gibi birim kapasiteyle, D-069);
    # yakında asıl ağ yoksa ya da en yakın düğüm de parçadaysa sıfır kalır (Adalar).
    world = World(
        roads=FRAGMENTED_ROADS, geometry=Geometry(sources=frozenset({5}), nearest=nearest)
    )

    report = world.use_case().execute("mugla")

    assert report.records[0].node_disjoint_exits == exits

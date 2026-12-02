"""MatchSettlements kullanım senaryosu; tüm portlar sahte."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from tayers_analysis.archive.application.catalog import ArchivedFile
from tayers_analysis.settlements.application.match_settlements import JOB_NAME, MatchSettlements
from tayers_analysis.settlements.application.ports import (
    Footprint,
    FootprintRules,
    MatchingReport,
    OsmFeatures,
    SettlementRecord,
)
from tayers_analysis.settlements.domain.settlement import (
    MatchStatus,
    OsmElement,
    OsmPlace,
    RegisteredSettlement,
    SettlementKind,
)
from tayers_analysis.shared.application.config import Households, SettlementMatching
from tayers_analysis.shared.application.errors import (
    ConfigurationError,
    InputDataError,
    PublishHeldError,
)
from tayers_analysis.shared.application.ports import AdminBoundaries
from tayers_analysis.shared.domain.geo import BoundingBox, Coordinate
from tests.fakes import SourceGuardSpy

SETTINGS: dict[str, Any] = {
    "max_levenshtein_distance": 2,
    "place_types": ["village", "hamlet", "neighbourhood"],
    "rural_place_types": ["village", "hamlet"],
    "hamlet_place_types": ["hamlet"],
    "osm_name_tags": ["name"],
    "district_search_buffer_m": 1000,
    "footprint_building_radius_m": 500,
    "footprint_fallback_buffer_m": 300,
    "footprint_min_buildings": 3,
    "footprint_hull_margin_m": 15,
    "footprint_core_buffer_m": 200,
    "acceptance": {
        "min_match_rate": 0.5,
        "max_fuzzy_error_rate": 0.05,
        "fuzzy_review_sample_size": 50,
        "fuzzy_review_seed": 1,
    },
}

AT = datetime(2026, 10, 30, tzinfo=UTC)
OSM = ArchivedFile("osm", "raw/osm/2026-10-30/turkey-latest.osm.pbf", "a" * 64, AT)
ADM1 = ArchivedFile(
    "geoboundaries", "raw/geoboundaries/d/geoBoundaries-TUR-ADM1.geojson", "b" * 64, AT
)
ADM2 = ArchivedFile(
    "geoboundaries", "raw/geoboundaries/d/geoBoundaries-TUR-ADM2.geojson", "c" * 64, AT
)
KOY = ArchivedFile("tuik", "raw/tuik/d/koy.xls", "d" * 64, AT)
MAH = ArchivedFile("tuik", "raw/tuik/d/mahalle.xls", "e" * 64, AT)


@dataclass(frozen=True)
class Square:
    west: float
    east: float

    def contains(self, point: Coordinate) -> bool:
        return self.west <= point.lon <= self.east and 0 <= point.lat <= 1

    def is_near(self, point: Coordinate) -> bool:
        return self.contains(point)

    @property
    def bounds(self) -> BoundingBox:
        return BoundingBox(self.west, 0, self.east, 1)

    @property
    def wkt(self) -> str:
        return "MULTIPOLYGON EMPTY"


def record(
    code: str, name: str, year: int = 2025, province: str = "Muğla", population: int = 270
) -> RegisteredSettlement:
    return RegisteredSettlement(
        code, year, province, "Bodrum", name, SettlementKind.NEIGHBOURHOOD, population
    )


def osm_place(osm_id: int, name: str, kind: str = "village") -> OsmPlace:
    return OsmPlace(OsmElement.NODE, osm_id, kind, name, Coordinate(0.5, 0.5))


@dataclass
class World:
    files: dict[str, list[ArchivedFile]] = field(
        default_factory=lambda: {"osm": [OSM], "geoboundaries": [ADM1, ADM2], "tuik": [KOY, MAH]}
    )
    tuik: list[RegisteredSettlement] = field(
        default_factory=lambda: [
            record("2", "Bitez"),
            record("9", "İzmirköy", province="İzmir"),
            record("1", "Akçaalan"),
            record("3", "Yok"),
        ]
    )
    places: list[OsmPlace] = field(
        default_factory=lambda: [
            osm_place(10, "Akçaalan"),
            osm_place(11, "Bitez"),
            osm_place(12, "Mezra", "hamlet"),
            osm_place(13, "Site", "neighbourhood"),
        ]
    )
    households: dict[str, float] = field(default_factory=lambda: {"Muğla": 2.7})
    settings: dict[str, Any] = field(default_factory=lambda: SETTINGS)
    sources: SourceGuardSpy = field(default_factory=SourceGuardSpy)
    saved: list[SettlementRecord] = field(default_factory=list)
    stored_version: str | None = None
    stored_count: int = 0
    jobs: list[tuple[str, object]] = field(default_factory=list)
    reports: list[MatchingReport] = field(default_factory=list)
    extracted: list[BoundingBox] = field(default_factory=list)
    progress: list[str] = field(default_factory=list)

    # -- portlar -------------------------------------------------------------------------

    def latest_files(self, source: str) -> Sequence[ArchivedFile]:
        return self.files.get(source, [])

    def absolute_path(self, archived: ArchivedFile) -> Path:
        return Path("/veri") / archived.file_path

    def read_province(self, province: str, search_buffer_m: float) -> AdminBoundaries:
        assert search_buffer_m == 1000
        return AdminBoundaries(province, Square(0, 1), {"Bodrum": Square(0, 1)})

    def registered(self, province: str) -> Sequence[RegisteredSettlement]:
        return [r for r in self.tuik if r.province == province]

    def extract(self, source: Path, source_checksum: str, area: BoundingBox) -> Path:
        assert source_checksum == OSM.checksum
        self.extracted.append(area)
        return Path("/kesit.osm.pbf")

    def read_features(self) -> OsmFeatures:
        return OsmFeatures(self.places, [Coordinate(0.5, 0.5)])

    def build(
        self, points: Sequence[Coordinate], buildings: Sequence[Coordinate], rules: FootprintRules
    ) -> Sequence[Footprint]:
        assert rules == FootprintRules(500, 300, 3, 15, 200)
        return [Footprint(f"ALAN{i}", i) for i, _ in enumerate(points)]

    def replace_province(
        self,
        boundaries: AdminBoundaries,
        settlements: Sequence[SettlementRecord],
        version: str = "",
    ) -> int:
        self.saved = list(settlements)
        self.stored_version = version
        return len(settlements)

    def version(self, province: str) -> str | None:
        return self.stored_version

    def count(self, province: str) -> int:
        return self.stored_count

    def hold(self, job_id: int, reason: str) -> None:
        self.jobs.append(("hold", reason))

    def start(self, job_name: str) -> int:
        self.jobs.append(("start", job_name))
        return 7

    def succeed(self, job_id: int, items: int) -> None:
        self.jobs.append(("succeed", items))

    def fail(self, job_id: int, error: str) -> None:
        self.jobs.append(("fail", error))

    def write(self, report: MatchingReport) -> Sequence[Path]:
        self.reports.append(report)
        return []

    def use_case(self) -> MatchSettlements:
        world = self

        class _Osm:
            def read(
                self, path: Path, place_types: Sequence[str], name_tags: Sequence[str]
            ) -> OsmFeatures:
                assert list(place_types) == SETTINGS["place_types"]
                return world.read_features()

        return MatchSettlements(
            catalog=self,
            boundaries=self,
            registered=self,
            extractor=self,
            osm=_Osm(),
            footprints=self,
            store=self,
            sources=self.sources,
            job_log=self,
            reports=self,
            settings=SettlementMatching.model_validate(self.settings),
            households=Households(average_size_by_province=self.households),
            extract_margin_km=30,
            max_settlement_change_ratio=0.05,
            progress=self.progress.append,
        )


def test_matches_saves_and_reports_one_province() -> None:
    world = World()

    report = world.use_case().execute("Muğla")

    by_name = {r.name: r for r in world.saved}
    assert set(by_name) == {"Akçaalan", "Bitez", "Mezra"}
    akcaalan = by_name["Akçaalan"]
    assert (akcaalan.tuik_code, akcaalan.osm_id, akcaalan.match_status) == ("1", 10, "exact")
    assert akcaalan.is_rural
    assert akcaalan.households_est == 100  # 270 / 2,7
    assert akcaalan.footprint.wkt.startswith("ALAN")
    mezra = by_name["Mezra"]
    assert (mezra.tuik_code, mezra.pop_registered, mezra.households_est) == (None, None, None)
    assert mezra.match_status is MatchStatus.UNMATCHED
    assert mezra.footprint == Footprint("ALAN2", 2)  # Mezralar eşleşenlerden sonra gelir.

    assert report.summary.unmatched == 1  # "Yok"
    assert [u.place.label for u in report.unused_places] == ["Site"]
    assert report.accepted
    assert report.inputs == (OSM, ADM1, ADM2, KOY, MAH)
    assert world.reports == [report]
    assert world.jobs == [("start", JOB_NAME), ("succeed", 3)]
    assert world.extracted[0].min_lon < 0  # İl kutusu yol ağı yarıçapı kadar genişletildi.
    assert any("eşleştiriliyor" in line for line in world.progress)
    assert world.sources.calls == 1  # Kaynak tabloları arşivle eşitlendi (D-080).


def test_tuik_district_missing_from_boundaries_lists_both_sides() -> None:
    world = World()
    world.tuik = [
        RegisteredSettlement("5", 2025, "Muğla", "Mentese", "X", SettlementKind.VILLAGE, 1)
    ]

    with pytest.raises(InputDataError, match=r"Mentese.*Sınır dosyasındaki ilçeler: Bodrum"):
        world.use_case().execute("Muğla")
    assert world.jobs[-1][0] == "fail"


def test_unexpected_errors_still_close_the_job() -> None:
    world = World()

    def broken() -> OsmFeatures:
        raise RuntimeError

    world.read_features = broken  # type: ignore[method-assign]

    with pytest.raises(RuntimeError):
        world.use_case().execute("Muğla")
    assert world.jobs[-1] == ("fail", "RuntimeError")


@pytest.mark.parametrize(
    ("files", "message"),
    [
        ({"osm": [], "geoboundaries": [ADM1, ADM2], "tuik": [KOY]}, "fetch osm"),
        ({"osm": [OSM, OSM], "geoboundaries": [ADM1, ADM2], "tuik": [KOY]}, "fetch osm"),
        ({"osm": [OSM], "geoboundaries": [ADM1], "tuik": [KOY]}, "-ADM2"),
        ({"osm": [OSM], "geoboundaries": [ADM1, ADM2], "tuik": []}, "import tuik"),
    ],
)
def test_missing_inputs_explain_what_to_run(
    files: dict[str, list[ArchivedFile]], message: str
) -> None:
    world = World(files=files)

    with pytest.raises(ConfigurationError, match=message):
        world.use_case().execute("Muğla")
    assert world.jobs == [("start", JOB_NAME), ("fail", world.jobs[-1][1])]
    assert world.reports == []


def test_province_without_household_size_is_a_configuration_error() -> None:
    world = World(households={"İzmir": 2.8})

    with pytest.raises(ConfigurationError, match="inbox/hanehalki"):
        world.use_case().execute("Muğla")


def test_province_missing_from_tuik_table_is_reported() -> None:
    world = World(households={"Datça İli": 2.7})  # Hane ayarı var; TÜİK'te il yok.

    with pytest.raises(ConfigurationError, match="TÜİK kaynak tablosunda 'Datça İli' yok"):
        world.use_case().execute("Datça İli")


def test_reader_errors_close_the_job_as_failed() -> None:
    world = World()

    def broken(province: str) -> Sequence[RegisteredSettlement]:
        raise InputDataError("bozuk dosya")

    world.registered = broken  # type: ignore[method-assign]

    with pytest.raises(InputDataError):
        world.use_case().execute("Muğla")
    assert world.jobs[-1] == ("fail", "bozuk dosya")


def test_low_match_rate_is_reported_as_not_accepted() -> None:
    world = World(places=[])

    report = world.use_case().execute("Muğla")

    assert not report.accepted
    assert world.saved == []


# -- konum düzeltmeleri (D-076) -------------------------------------------------------------


def with_override(lon: float, lat: float) -> dict[str, Any]:
    return {
        **SETTINGS,
        "location_override_max_shift_km": 10,
        "location_overrides": [
            {
                "tuik_code": "1",
                "tuik_kind": "mahalle",
                "lat": lat,
                "lon": lon,
                "reason": "Maden nedeniyle taşındı.",
                "source": "Haber, 2011",
            }
        ],
    }


def test_location_override_moves_point_and_footprint(monkeypatch: pytest.MonkeyPatch) -> None:
    world = World()
    built: list[Sequence[Coordinate]] = []
    original_build = world.build

    def recording_build(
        points: Sequence[Coordinate], buildings: Sequence[Coordinate], rules: FootprintRules
    ) -> Sequence[Footprint]:
        built.append(list(points))
        return original_build(points, buildings, rules)

    monkeypatch.setattr(world, "build", recording_build)
    world.settings = with_override(0.51, 0.5)

    report = world.use_case().execute("Muğla")

    moved = Coordinate(0.51, 0.5)
    by_name = {r.name: r for r in world.saved}
    assert by_name["Akçaalan"].point == moved
    assert by_name["Bitez"].point == Coordinate(0.5, 0.5)
    assert moved in built[0]  # Alan yeni noktanın çevresinde kurulur.
    (applied,) = report.location_overrides
    assert applied.override.tuik_code == "1"
    assert 1_000 < applied.shift_m < 1_200


def test_location_override_beyond_limit_fails_the_job() -> None:
    world = World(settings=with_override(0.7, 0.5))  # ~22 km

    with pytest.raises(ConfigurationError, match="location_overrides"):
        world.use_case().execute("Muğla")
    assert world.jobs[-1][0] == "fail"
    assert world.saved == []


def test_province_is_current_after_matching_until_an_input_changes() -> None:
    world = World()
    assert not world.use_case().is_current("Muğla")

    world.use_case().execute("Muğla")

    assert world.use_case().is_current("Muğla")
    world.settings = {**world.settings, "district_search_buffer_m": 2000}
    assert not world.use_case().is_current("Muğla")  # ayar değişti


def test_gated_matching_holds_when_settlement_count_jumps() -> None:
    world = World(stored_count=100)

    with pytest.raises(PublishHeldError, match="yerleşim sayısı 100 → 3"):
        world.use_case().execute("Muğla", gated=True)

    assert world.saved == []
    assert world.jobs[-1][0] == "hold"
    # Yayımlanmayan sonucun raporu yine yazılır: neden bekletildiği incelenebilir (D-094).
    assert [r.settlements_written for r in world.reports] == [0]


def test_gated_matching_publishes_small_changes() -> None:
    world = World(stored_count=3)

    world.use_case().execute("Muğla", gated=True)

    assert len(world.saved) == 3

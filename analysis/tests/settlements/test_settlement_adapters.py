"""Yerleşim adaptörleri: TÜİK .xls, geoBoundaries, yerleşim alanı, OSM, rapor, katalog."""

import csv
import json
import subprocess
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import osmium
import pytest
from shapely import wkt as shapely_wkt

from tayers_analysis.archive.application.catalog import ArchivedFile
from tayers_analysis.archive.infrastructure.archive_catalog import LocalArchiveCatalog
from tayers_analysis.settlements.application.ports import FootprintRules, MatchingReport
from tayers_analysis.settlements.domain.location_override import AppliedOverride, LocationOverride
from tayers_analysis.settlements.domain.matching import MatchingSummary
from tayers_analysis.settlements.domain.settlement import (
    LocatedPlace,
    MatchStatus,
    OsmElement,
    OsmPlace,
    RegisteredSettlement,
    SettlementKind,
    SettlementMatch,
)
from tayers_analysis.settlements.infrastructure.footprints import ShapelyFootprintBuilder
from tayers_analysis.settlements.infrastructure.place_reader import PyosmiumFeatureReader
from tayers_analysis.settlements.infrastructure.report_writer import CsvMatchingReportWriter
from tayers_analysis.shared.application.errors import (
    ConfigurationError,
    InputDataError,
    OutputWriteError,
)
from tayers_analysis.shared.domain.geo import BoundingBox, Coordinate
from tayers_analysis.shared.infrastructure.osm.extractor import OsmiumToolExtractor
from tayers_analysis.shared.infrastructure.report_files import province_slug

AT = datetime(2026, 10, 30, tzinfo=UTC)

# -- yerleşim alanı ---------------------------------------------------------------------------

RULES = FootprintRules(
    building_radius_m=500, fallback_buffer_m=300, min_buildings=3, hull_margin_m=0
)
DEG_PER_100M = 100 / 111_320


def test_building_cluster_becomes_hull_and_sparse_village_gets_circle() -> None:
    village = Coordinate(28.0, 37.0)
    hamlet = Coordinate(28.1, 37.0)  # ~9 km uzakta.
    buildings = [
        Coordinate(28.0 + dx * DEG_PER_100M, 37.0 + dy * DEG_PER_100M)
        for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1), (0, 0))
    ] + [Coordinate(28.1, 37.0 + DEG_PER_100M)]

    village_area, hamlet_area = ShapelyFootprintBuilder().build([village, hamlet], buildings, RULES)

    assert village_area.buildings_count == 5
    hull = shapely_wkt.loads(village_area.wkt)
    assert hull.geom_type == "MultiPolygon"
    assert hull.bounds == pytest.approx((27.999102, 36.999102, 28.000898, 37.000898), abs=1e-6)
    assert hamlet_area.buildings_count == 1
    circle = shapely_wkt.loads(hamlet_area.wkt)
    # 300 m yarıçaplı daire: kuzey-güney ~600 m.
    assert circle.bounds[3] - circle.bounds[1] == pytest.approx(600 / 111_320, rel=0.01)


def test_each_building_is_counted_once_for_its_nearest_settlement() -> None:
    west, east = Coordinate(28.0, 37.0), Coordinate(28.0 + 6 * DEG_PER_100M * 1.25, 37.0)
    shared = Coordinate(28.0 + 2 * DEG_PER_100M * 1.25, 37.0)  # Batıya daha yakın.

    first, second = ShapelyFootprintBuilder().build([west, east], [shared], RULES)

    assert (first.buildings_count, second.buildings_count) == (1, 0)


def test_hull_is_widened_by_the_margin() -> None:
    corners = [
        Coordinate(28.0 + dx * DEG_PER_100M, 37.0 + dy * DEG_PER_100M)
        for dx, dy in ((0, 0), (1, 0), (1, 1), (0, 1))
    ]
    rules = FootprintRules(500, 300, 3, hull_margin_m=10)

    (area,) = ShapelyFootprintBuilder().build([Coordinate(28.0, 37.0)], corners, rules)

    south, north = shapely_wkt.loads(area.wkt).bounds[1::2]
    assert (north - south) * 111_320 == pytest.approx(120, abs=1)  # 100 m + 2 × 10 m


def test_hull_is_unioned_with_the_core_circle_around_the_point() -> None:
    # Köyün OSM'deki üç binası noktanın 400 m doğusunda kümelenmiş olsun.
    cluster = [
        Coordinate(28.0 + (4 + dx) * DEG_PER_100M * 1.25, 37.0 + dy * DEG_PER_100M)
        for dx, dy in ((0, 0), (0.5, 0), (0, 0.5))
    ]
    rules = FootprintRules(500, 300, 3, hull_margin_m=0, core_buffer_m=200)

    (area,) = ShapelyFootprintBuilder().build([Coordinate(28.0, 37.0)], cluster, rules)

    shape = shapely_wkt.loads(area.wkt)
    assert area.buildings_count == 3
    assert shape.contains(shapely_wkt.loads("POINT(28.0 37.0)"))  # çekirdek: köy noktası içeride
    assert shape.covers(shapely_wkt.loads(f"POINT({28.0 + 4.1 * DEG_PER_100M * 1.25} 37.0)"))
    west, _, east, _ = shape.bounds
    # Batı ucu çekirdeğin (200 m), doğu ucu kümenin (400 + 50 m) sınırıdır.
    assert (east - west) * 111_320 / 1.25 == pytest.approx(650, rel=0.05)


def test_collinear_buildings_and_empty_inputs_fall_back_to_circle() -> None:
    line = [Coordinate(28.0 + i * DEG_PER_100M, 37.0) for i in range(4)]

    (area,) = ShapelyFootprintBuilder().build([Coordinate(28.0, 37.0)], line, RULES)
    (no_buildings,) = ShapelyFootprintBuilder().build([Coordinate(28.0, 37.0)], [], RULES)

    assert area.buildings_count == 4
    assert shapely_wkt.loads(area.wkt).area == pytest.approx(
        shapely_wkt.loads(no_buildings.wkt).area
    )
    assert ShapelyFootprintBuilder().build([], line, RULES) == []


# -- OSM ---------------------------------------------------------------------------------------


def write_pbf(path: Path) -> Path:
    writer = osmium.SimpleWriter(str(path))
    nodes = [
        (1, (28.10, 37.10), {"place": "village", "name": "Akçaalan", "alt_name": "Eski;Akçaalan"}),
        (2, (28.20, 37.10), {"place": "locality", "name": "Burun"}),
        (3, (28.30, 37.10), {"place": "hamlet"}),  # Adsız: alınmaz.
        (4, (28.40, 37.10), {"place": "hamlet", "name": "Mezra"}),
        (5, (28.50, 37.10), {"place": "hamlet", "name": "None"}),  # Yer tutucu ad: adsız sayılır.
    ]
    for node_id, location, tags in nodes:
        writer.add_node(osmium.osm.mutable.Node(id=node_id, location=location, tags=tags))
    corners = [(28.0, 37.0), (28.002, 37.0), (28.002, 37.002), (28.0, 37.002)]
    for offset, corner in enumerate(corners):
        writer.add_node(osmium.osm.mutable.Node(id=100 + offset, location=corner))
    ring = [100, 101, 102, 103, 100]
    writer.add_way(osmium.osm.mutable.Way(id=1, nodes=ring, tags={"building": "yes"}))
    writer.add_way(
        osmium.osm.mutable.Way(id=2, nodes=ring, tags={"place": "neighbourhood", "name": "Site"})
    )
    writer.add_way(osmium.osm.mutable.Way(id=3, nodes=[999], tags={"building": "yes"}))
    writer.close()
    return path


def test_reads_named_places_of_wanted_types_and_building_centroids(tmp_path: Path) -> None:
    features = PyosmiumFeatureReader().read(
        write_pbf(tmp_path / "k.osm.pbf"),
        place_types=["village", "hamlet", "neighbourhood"],
        name_tags=["name", "alt_name"],
    )

    by_name = {p.label: p for p in features.places}
    assert set(by_name) == {"Akçaalan", "Mezra", "Site"}
    assert by_name["Akçaalan"].aliases == ("Eski",)
    site = by_name["Site"]
    assert (site.element, site.osm_id) == (OsmElement.WAY, -2)
    assert site.location.lon == pytest.approx(28.001)  # Kapalı yolun tekrar eden ucu sayılmaz.
    (building,) = features.buildings
    assert (building.lon, building.lat) == pytest.approx((28.001, 37.001))


def test_unreadable_extract_is_an_input_error(tmp_path: Path) -> None:
    broken = tmp_path / "bozuk.osm.pbf"
    broken.write_bytes(b"\x00\x01")

    with pytest.raises(InputDataError, match="okunamadı"):
        PyosmiumFeatureReader().read(broken, ["village"], ["name"])


class FakeRunner:
    def __init__(self, returncode: int = 0, stderr: str = "") -> None:
        self.commands: list[Sequence[str]] = []
        self._returncode = returncode
        self._stderr = stderr

    def __call__(self, command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        self.commands.append(command)
        output = Path(command[command.index("--output") + 1])
        if self._returncode == 0:
            output.write_bytes(b"pbf")
        return subprocess.CompletedProcess(command, self._returncode, "", self._stderr)


AREA = BoundingBox(27.5, 36.0, 29.75, 37.5)


def test_extract_is_cached_by_source_checksum_and_area(tmp_path: Path) -> None:
    runner = FakeRunner()
    extractor = OsmiumToolExtractor(tmp_path / "cache", run=runner)

    first = extractor.extract(Path("/tr.pbf"), "abcdef0123456789", AREA)
    again = extractor.extract(Path("/tr.pbf"), "abcdef0123456789", AREA)

    assert first == again
    assert first.name == "abcdef012345_27p5000_36p0000_29p7500_37p5000.osm.pbf"
    assert len(runner.commands) == 1
    command = runner.commands[0]
    assert command[:2] == ["osmium", "extract"]
    assert "simple" in command
    assert AREA.as_csv() in command
    assert not list((tmp_path / "cache").glob("*.part"))


def test_prune_removes_extracts_of_osm_files_no_longer_archived(tmp_path: Path) -> None:
    extractor = OsmiumToolExtractor(tmp_path / "cache", run=FakeRunner())
    kept = extractor.extract(Path("/tr.pbf"), "abcdef0123456789", AREA)
    old = extractor.extract(Path("/tr.pbf"), "0000000000009999", AREA)
    (tmp_path / "cache" / "notlar.txt").write_text("dokunulmaz")

    assert extractor.prune(["abcdef0123456789ffff"]) == 1

    assert kept.exists()
    assert not old.exists()
    assert (tmp_path / "cache" / "notlar.txt").exists()
    assert OsmiumToolExtractor(tmp_path / "yok").prune([]) == 0


def test_failed_extract_leaves_no_file_and_reports_osmium_message(tmp_path: Path) -> None:
    extractor = OsmiumToolExtractor(tmp_path, run=FakeRunner(1, "Bozuk PBF"))

    with pytest.raises(InputDataError, match="Bozuk PBF"):
        extractor.extract(Path("/tr.pbf"), "abc", BoundingBox(-1.5, -1, 1, 1))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("code", [-9, 137])
def test_killed_osmium_is_reported_as_out_of_memory(tmp_path: Path, code: int) -> None:
    extractor = OsmiumToolExtractor(tmp_path, run=FakeRunner(code))

    with pytest.raises(InputDataError, match="bellek yetmedi.*colima start --memory 4"):
        extractor.extract(Path("/tr.pbf"), "abc", AREA)


def test_silent_failure_still_shows_the_exit_code(tmp_path: Path) -> None:
    with pytest.raises(InputDataError, match=r"çıkış kodu 2\): -"):
        OsmiumToolExtractor(tmp_path, run=FakeRunner(2)).extract(Path("/tr.pbf"), "abc", AREA)


def test_missing_osmium_tool_explains_how_to_fix(tmp_path: Path) -> None:
    def missing(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError(command[0])

    with pytest.raises(ConfigurationError, match="docker compose build analysis"):
        OsmiumToolExtractor(tmp_path, run=missing).extract(Path("/tr.pbf"), "abc", AREA)


def test_osmium_that_cannot_be_executed_is_a_configuration_error(tmp_path: Path) -> None:
    def denied(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        raise PermissionError(command[0])

    with pytest.raises(ConfigurationError, match="çalıştırılamadı"):
        OsmiumToolExtractor(tmp_path, run=denied).extract(Path("/tr.pbf"), "abc", AREA)


def test_unwritable_cache_folder_is_a_configuration_error(tmp_path: Path) -> None:
    blocker = tmp_path / "dosya"
    blocker.write_text("x", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="klasörü"):
        OsmiumToolExtractor(blocker / "alt").extract(Path("/tr.pbf"), "abc", AREA)


@pytest.mark.skipif(
    subprocess.run(["which", "osmium"], capture_output=True, check=False).returncode != 0,
    reason="osmium-tool kurulu değil",
)
def test_real_osmium_extract_keeps_only_the_area(tmp_path: Path) -> None:
    source = write_pbf(tmp_path / "tr.osm.pbf")

    extract = OsmiumToolExtractor(tmp_path / "cache").extract(
        source, "f" * 64, BoundingBox(28.05, 37.05, 28.25, 37.15)
    )
    features = PyosmiumFeatureReader().read(extract, ["village", "locality"], ["name"])

    assert sorted(p.label for p in features.places) == ["Akçaalan", "Burun"]
    assert features.buildings == []


# -- raporlar ----------------------------------------------------------------------------------


def make_report() -> MatchingReport:
    def registered(code: str, name: str) -> RegisteredSettlement:
        return RegisteredSettlement(
            code, 2025, "Muğla", "Milas", name, SettlementKind.NEIGHBOURHOOD, 10
        )

    pinar = OsmPlace(OsmElement.NODE, 9, "village", "Pınar", Coordinate(27.9, 37.1))
    site = OsmPlace(OsmElement.WAY, 5, "neighbourhood", "Site", Coordinate(27.8, 37.2))
    matches = [
        SettlementMatch(registered("1", "Pinar"), pinar, MatchStatus.FUZZY, 1, True, 2),
        SettlementMatch(registered("2", "Hüsamlar"), None, MatchStatus.UNMATCHED),
    ]
    return MatchingReport(
        province="Muğla",
        summary=MatchingSummary.of(matches, frozenset({"village"})),
        min_match_rate=0.9,
        matches=matches,
        hamlets=[],
        unused_places=[LocatedPlace(site, "Milas")],
        review_sample=matches[:1],
        urban=[],
        max_fuzzy_error_rate=0.05,
        inputs=[ArchivedFile("tuik", "raw/tuik/d/m.xls", "e" * 64, AT)],
        settlements_written=1,
        location_overrides=[
            AppliedOverride(
                LocationOverride(
                    "1",
                    SettlementKind.NEIGHBOURHOOD,
                    Coordinate(27.91, 37.1),
                    "Maden nedeniyle taşındı.",
                    "Haber, 2011",
                ),
                matches[0],
                pinar.location,
                1500,
            )
        ],
    )


def read_csv(path: Path) -> list[list[str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.reader(handle, delimiter=";"))


def test_writes_the_four_reports(tmp_path: Path) -> None:
    paths = CsvMatchingReportWriter(tmp_path / "reports").write(make_report())

    assert [p.name for p in paths] == [
        "unmatched_mugla.csv",
        "fuzzy_review_mugla.csv",
        "unmatched_osm_mugla.csv",
        "urban_mugla.csv",
        "matching_mugla.json",
    ]
    assert read_csv(paths[0])[1] == ["2", "Muğla", "Milas", "Hüsamlar", "mahalle", "10"]
    review = read_csv(paths[1])
    assert review[0][-3:] == ["takma_adla", "dogru_mu", "not"]
    assert review[1][:8] == ["1", "Milas", "Pinar", "Pınar", "village", "1", "E", "2"]
    assert review[1][10] == "https://www.openstreetmap.org/node/9"
    assert read_csv(paths[2])[1][-1] == "https://www.openstreetmap.org/way/5"
    assert review[1][11] == "H"  # takma_adla
    assert read_csv(paths[3]) == [
        ["tuik_kodu", "ilce", "ad", "nufus", "osm_turu", "osm_baglantisi"]
    ]
    summary = json.loads(paths[4].read_text(encoding="utf-8"))
    assert summary["konum_duzeltmeleri"] == [
        {
            "tuik_kodu": "1",
            "ad": "Pinar",
            "ilce": "Milas",
            "kayma_m": 1500,
            "gerekce": "Maden nedeniyle taşındı.",
            "kaynak": "Haber, 2011",
        }
    ]
    assert summary["bulanik_hata_kontrolu"].startswith("elle kontrol bekliyor")
    assert summary["kirsal_eslesme_orani"] == 0.5
    assert summary["eslesme_esigi_saglandi"] is False
    assert summary["girdiler"][0]["sha256"] == "e" * 64
    assert paths[0].read_bytes().startswith(b"\xef\xbb\xbf")  # Excel için BOM.


def test_report_folder_problems_are_output_errors(tmp_path: Path) -> None:
    blocker = tmp_path / "dosya"
    blocker.write_text("x", encoding="utf-8")

    with pytest.raises(OutputWriteError, match="Rapor yazılamadı"):
        CsvMatchingReportWriter(blocker).write(make_report())


@pytest.mark.parametrize(
    ("province", "slug"),
    [
        ("Muğla", "mugla"),
        ("Kahramanmaraş", "kahramanmaras"),
        ("Afyon Karahisar", "afyon-karahisar"),
    ],
)
def test_province_slug(province: str, slug: str) -> None:
    assert province_slug(province) == slug


# -- arşiv kataloğu ----------------------------------------------------------------------------


class Registry:
    def latest_files(self, source: str) -> Sequence[ArchivedFile]:
        return [ArchivedFile(source, "raw/osm/d/tr.osm.pbf", "a", AT)]


def test_catalog_resolves_existing_files_inside_the_data_folder(tmp_path: Path) -> None:
    (tmp_path / "raw/osm/d").mkdir(parents=True)
    (tmp_path / "raw/osm/d/tr.osm.pbf").write_bytes(b"x")
    catalog = LocalArchiveCatalog(Registry(), tmp_path)

    (archived,) = catalog.latest_files("osm")

    assert catalog.absolute_path(archived) == (tmp_path / "raw/osm/d/tr.osm.pbf").resolve()
    assert archived.file_name == "tr.osm.pbf"


def test_catalog_rejects_missing_files_and_paths_outside_the_folder(tmp_path: Path) -> None:
    catalog = LocalArchiveCatalog(Registry(), tmp_path)

    with pytest.raises(ConfigurationError, match="diskte yok"):
        catalog.absolute_path(ArchivedFile("osm", "raw/osm/d/yok.pbf", "a", AT))
    with pytest.raises(ConfigurationError, match="dışında"):
        catalog.absolute_path(ArchivedFile("osm", "../etc/passwd", "a", AT))


def test_review_answers_survive_a_rerun_only_for_the_same_match(tmp_path: Path) -> None:
    writer = CsvMatchingReportWriter(tmp_path)
    (review,) = [p for p in writer.write(make_report()) if p.name.startswith("fuzzy_review")]
    rows = read_csv(review)
    rows[1][12:14] = ["E", "Vikipedi koordinatı 0,1 km"]
    with review.open("w", encoding="utf-8-sig", newline="") as handle:
        csv.writer(handle, delimiter=";").writerows(rows)

    writer.write(make_report())  # aynı eşleşme: cevap korunur
    assert read_csv(review)[1][12:14] == ["E", "Vikipedi koordinatı 0,1 km"]

    moved = make_report()
    other = OsmPlace(OsmElement.NODE, 77, "village", "Pınar", Coordinate(27.95, 37.05))
    match = SettlementMatch(moved.matches[0].registered, other, MatchStatus.FUZZY, 1, True, 2)
    writer.write(replace(moved, matches=[match, *moved.matches[1:]], review_sample=[match]))
    assert read_csv(review)[1][12:14] == ["", ""]  # eşleşme değişti: eski cevap geçersiz

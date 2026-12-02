"""Çekirdek motor adaptörleri: OSM yol okuyucu, mekânsal sorgular, orman ızgarası, rapor."""

import csv
import json
from pathlib import Path

import numpy as np
import osmium
import pytest
import rasterio
from rasterio.transform import from_origin

from tayers_analysis.access.application.ports import (
    AccessRecord,
    AccessReport,
    AccessSummary,
    AuditArea,
    CriticalRoad,
    ExitAudit,
    SettlementSite,
    SourceNodes,
)
from tayers_analysis.access.domain.audit import AuditFlag, RoadCrossings
from tayers_analysis.access.domain.safe_zone import SafeZoneTier
from tayers_analysis.access.infrastructure.network_geometry import (
    ShapelyNetworkGeometry,
    ShapelyNetworkGeometryFactory,
)
from tayers_analysis.access.infrastructure.report_writer import CsvAccessReportWriter
from tayers_analysis.access.infrastructure.road_crossings import PyosmiumRoadCrossingCounter
from tayers_analysis.access.infrastructure.road_reader import PyosmiumRoadReader
from tayers_analysis.shared.application.errors import (
    ConfigurationError,
    InputDataError,
    OutputWriteError,
)
from tayers_analysis.shared.application.ports import LandCoverWeights
from tayers_analysis.shared.domain.geo import BoundingBox, Coordinate
from tayers_analysis.shared.infrastructure.config.yaml_config_loader import load_analysis_config
from tayers_analysis.shared.infrastructure.geo.forest_grid import WorldCoverForestGridSource
from tests.conftest import REPO_CONFIG_PATH

RULES = load_analysis_config(REPO_CONFIG_PATH).road_graph
STEP = 0.001  # ~ 90-110 m


def write_roads(path: Path) -> Path:
    """Bir T kavşağı (düğüm 3), bağlantı yolu, toprak yol, yürüme yolu ve kasaba."""
    writer = osmium.SimpleWriter(str(path))
    coordinates = {
        1: (28.000, 37.000),
        2: (28.001, 37.000),
        3: (28.002, 37.000),
        4: (28.003, 37.000),
        5: (28.002, 37.001),
        6: (28.002, 37.002),
        7: (28.010, 37.010),
        8: (28.011, 37.010),
    }
    for node_id, location in coordinates.items():
        writer.add_node(osmium.osm.mutable.Node(id=node_id, location=location))
    writer.add_node(
        osmium.osm.mutable.Node(id=9, location=(28.0, 37.0), tags={"place": "town", "name": "Ula"})
    )
    ways = [
        (10, [1, 2, 3, 4], {"highway": "primary", "lanes": "4"}),  # 2 ve 3'te bölünür.
        (11, [3, 5, 6], {"highway": "primary_link", "oneway": "yes", "lanes": "2"}),
        (12, [6, 999, 4], {"highway": "track"}),  # 999 kesit dışında: yol kopar.
        (13, [7, 8], {"highway": "footway"}),
        (14, [4, 2], {"highway": "residential", "surface": "gravel"}),
    ]
    for way_id, refs, tags in ways:
        writer.add_way(osmium.osm.mutable.Way(id=way_id, nodes=refs, tags=tags))
    writer.close()
    return path


def test_road_reader_builds_junction_graph(tmp_path: Path) -> None:
    roads = PyosmiumRoadReader().read(write_roads(tmp_path / "r.osm.pbf"), RULES)
    net = roads.network

    pieces = sorted((e.osm_way_id, net.osm_node_id(e.u), net.osm_node_id(e.v)) for e in net.edges)
    assert pieces == [(10, 1, 2), (10, 2, 3), (10, 3, 4), (11, 3, 6), (14, 4, 2)]
    assert roads.ignored_ways == 1  # footway
    primary = next(e for e in net.edges if e.osm_way_id == 10)
    assert (primary.lanes, primary.lanes_assumed, primary.capacity_vph) == (2, False, 3000)
    link = next(e for e in net.edges if e.osm_way_id == 11)
    assert (link.road_class, link.lanes, link.capacity_vph) == ("primary", 2, 3000)
    gravel = next(e for e in net.edges if e.osm_way_id == 14)
    assert gravel.is_track
    assert gravel.lanes_assumed
    assert primary.length_m == pytest.approx(89, rel=0.01)  # 0,001° boylam, 37° enlemde
    assert len(roads.geometries[primary.index]) == 2
    assert roads.towns == {"ula": Coordinate(28.0, 37.0)}


def test_road_reader_reports_broken_files(tmp_path: Path) -> None:
    broken = tmp_path / "x.osm.pbf"
    broken.write_bytes(b"\x00")

    with pytest.raises(InputDataError, match="okunamadı"):
        PyosmiumRoadReader().read(broken, RULES)


def test_empty_extract_gives_empty_network(tmp_path: Path) -> None:
    path = tmp_path / "bos.osm.pbf"
    osmium.SimpleWriter(str(path)).close()

    roads = PyosmiumRoadReader().read(path, RULES)

    assert roads.network.node_count == 0
    with pytest.raises(InputDataError, match="boş"):
        ShapelyNetworkGeometry(roads)


def square(lon: float, lat: float, half: float = 0.0001) -> str:
    w, e, s, n = lon - half, lon + half, lat - half, lat + half
    return f"MULTIPOLYGON ((({w} {s}, {e} {s}, {e} {n}, {w} {n}, {w} {s})))"


def test_network_geometry_queries(tmp_path: Path) -> None:
    roads = PyosmiumRoadReader().read(write_roads(tmp_path / "r.osm.pbf"), RULES)
    geometry = ShapelyNetworkGeometryFactory().build(roads)
    net = roads.network
    index = {net.osm_node_id(n): n for n in range(net.node_count)}
    around_node_3 = square(28.002, 37.0)
    far_away = square(28.002, 37.005)

    assert geometry.source_nodes(around_node_3, 1000) == SourceNodes(frozenset({index[3]}), True)
    # Düğümsüz yerden geçen kenarlar (3-4 ana yol, 4-2 toprak yol): uçları kaynak olur (D-069).
    assert geometry.source_nodes(square(28.0025, 37.0, half=0.00005), 1000) == SourceNodes(
        frozenset({index[2], index[3], index[4]}), inside=False
    )
    # En yakın düğüm (~330 m), alan dışı.
    assert geometry.source_nodes(far_away, 1000) == SourceNodes(frozenset({index[6]}), False)
    assert not geometry.source_nodes(far_away, 100)
    assert geometry.nearest_node(far_away, 1000, frozenset()) == index[6]
    assert geometry.nearest_node(far_away, 1000, frozenset({index[6]})) not in {index[6], None}
    assert geometry.nearest_node(far_away, 100, frozenset()) is None
    nearby = geometry.nodes_within(Coordinate(28.0, 37.0), 200)
    assert set(nearby) == {index[1], index[2], index[3]}
    assert nearby[index[1]] == pytest.approx(0, abs=0.01)
    assert nearby[index[3]] == pytest.approx(178, rel=0.01)
    # 50 m tamponun sınırını 3'e bağlı üç "primary" kenar ve üstlerinden geçen toprak yol keser.
    assert geometry.crossing_roads(around_node_3, 50, frozenset()) == 4
    assert geometry.crossing_roads(around_node_3, 50, frozenset({"primary"})) == 1


# -- orman ızgarası ---------------------------------------------------------------------------

RES = 1 / 12000  # WorldCover piksel boyutu


def write_tile(path: Path, west: float, north: float, pixels: np.ndarray) -> Path:
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=pixels.shape[0],
        width=pixels.shape[1],
        count=1,
        dtype="uint8",
        crs="EPSG:4326",
        transform=from_origin(west, north, RES, RES),
    ) as dataset:
        dataset.write(pixels, 1)
    return path


def test_forest_grid_aggregates_and_caches(tmp_path: Path) -> None:
    pixels = np.full((120, 240), 30, dtype=np.uint8)  # 30: çayır
    pixels[:, :120] = 10  # Batı yarısı ağaç
    pixels[:12, 120:132] = 0  # Veri yok hücresi
    tile = write_tile(tmp_path / "t.tif", 28.0, 37.01, pixels)
    area = BoundingBox(28.0, 37.0, 28.02, 37.01)
    source = WorldCoverForestGridSource(tmp_path / "cache")

    grid = source.load([tile], area, [10, 20], 12, "v1")

    assert grid.ratios.shape == (10, 20)
    assert np.nanmax(grid.ratios[:, :10]) == 1.0
    assert np.nanmax(grid.ratios[:, 10:]) == 0.0
    assert np.isnan(grid.ratios[0, 10])
    assert grid.ratio_around(Coordinate(28.002, 37.005), 100) == 1.0
    assert grid.ratio_around(Coordinate(28.018, 37.005), 100) == 0.0
    assert grid.ratio_around(Coordinate(28.010, 37.005), 300) == pytest.approx(0.5, abs=0.1)
    assert grid.ratio_around(Coordinate(29.0, 38.0), 100) is None  # Izgaranın dışı
    cached = list((tmp_path / "cache").glob("forest_*.npz"))
    assert len(cached) == 1
    again = source.load([], area, [10, 20], 12, "v1")  # Karo gerekmez: önbellekten.
    assert np.array_equal(again.ratios, grid.ratios, equal_nan=True)


def test_area_without_tiles_has_no_forest_data(tmp_path: Path) -> None:
    tile = write_tile(tmp_path / "t.tif", 28.0, 37.01, np.full((120, 120), 10, dtype=np.uint8))
    grid = WorldCoverForestGridSource(tmp_path).load(
        [tile], BoundingBox(30.0, 37.0, 30.01, 37.01), [10], 12, "x"
    )

    assert grid.ratio_around(Coordinate(30.005, 37.005), 100) is None


def test_forest_grid_errors(tmp_path: Path) -> None:
    area = BoundingBox(28.0, 37.0, 28.01, 37.01)
    broken = tmp_path / "b.tif"
    broken.write_bytes(b"not a tiff")
    blocker = tmp_path / "dosya"
    blocker.write_text("x", encoding="utf-8")
    tile = write_tile(tmp_path / "t.tif", 28.0, 37.01, np.full((120, 120), 10, dtype=np.uint8))

    with pytest.raises(InputDataError, match="karosu yok"):
        WorldCoverForestGridSource(tmp_path).load([], area, [10], 12, "x")
    with pytest.raises(InputDataError, match="açılamadı"):
        WorldCoverForestGridSource(tmp_path).load([broken], area, [10], 12, "y")
    with pytest.raises(OutputWriteError, match="kaydedilemedi"):
        WorldCoverForestGridSource(blocker / "alt").load([tile], area, [10], 12, "z")


def write_codes(path: Path, codes: np.ndarray) -> Path:
    """Coğrafi etiketsiz CORINE karosu (servis de etiket vermeyebilir; yer addan okunur)."""
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=codes.shape[0],
        width=codes.shape[1],
        count=1,
        dtype="int16",
    ) as dataset:
        dataset.write(codes.astype(np.int16), 1)
    return path


def test_land_cover_weights_scale_forest_by_vegetation_type(tmp_path: Path) -> None:
    """D-100: aynı ağaç örtüsü, kızılçamda tam, çay/fındık bahçesinde sıfır sayılır."""
    pixels = np.full((120, 240), 10, dtype=np.uint8)  # her yer ağaç örtüsü
    tile = write_tile(tmp_path / "t.tif", 28.0, 37.01, pixels)
    # 1°'lik karo 37–38 K, 28–29 D; satır 0 = 38° (kuzey). Izgara 37.00–37.01'in batısı
    # (ilk 10 sütun) iğne yapraklı (312), doğusu meyve-çay bahçesi (222), bir hücre veri yok.
    codes = np.full((1000, 1000), 222, dtype=np.int16)
    codes[990:1000, 0:10] = 312
    codes[990, 15] = -32768
    clc = write_codes(tmp_path / "CLC2018_N37E028.tif", codes)
    area = BoundingBox(28.0, 37.0, 28.02, 37.01)
    weights = LandCoverWeights(
        tiles=[clc],
        class_weights={312: 1.0, 311: 0.5},
        missing_weight=1.0,
        pixels_per_degree=1000,
        tile_degrees=1,
    )

    grid = WorldCoverForestGridSource(tmp_path / "cache").load(
        [tile], area, [10, 20], 12, "v1", land_cover=weights
    )

    assert np.all(grid.ratios[:, :10] == 1.0)
    assert grid.ratios[0, 15] == 1.0  # CORINE verisi yok: temkinli ağırlık
    assert grid.ratios[1, 15] == 0.0  # bahçe
    assert np.count_nonzero(grid.ratios[:, 10:]) == 1


def test_land_cover_must_share_the_grid_resolution(tmp_path: Path) -> None:
    tile = write_tile(tmp_path / "t.tif", 28.0, 37.01, np.full((120, 120), 10, dtype=np.uint8))
    clc = write_codes(tmp_path / "CLC2018_N37E028.tif", np.full((100, 100), 312))
    weights = LandCoverWeights([clc], {312: 1.0}, 1.0, pixels_per_degree=100, tile_degrees=1)

    with pytest.raises(ConfigurationError, match="pixels_per_degree"):
        WorldCoverForestGridSource(tmp_path).load(
            [tile], BoundingBox(28.0, 37.0, 28.01, 37.01), [10], 12, "x", land_cover=weights
        )


# -- rapor ---------------------------------------------------------------------------------------


def test_access_report(tmp_path: Path) -> None:
    site = SettlementSite(
        7, "Akçaalan", "Bodrum", Coordinate(27.4, 37.0), "MULTIPOLYGON EMPTY", 270, 100, True
    )
    record = AccessRecord(
        7, SafeZoneTier.STRICT, 2, 1, 4, 0, (11,), (99,), (11, 12), 900, 100.0, 270.0, 2, True
    )
    hamlet = SettlementSite(
        8, "Mezra", "Bodrum", Coordinate(27.5, 37.0), "MULTIPOLYGON EMPTY", None, None, True
    )
    unscored = AccessRecord(
        8, SafeZoneTier.NONE, None, None, None, None, (), (), (), None, None, None, None, None
    )
    summary = AccessSummary("Muğla", 2, 1, {"strict": 1, "none": 1}, 1, 0, 1, "abc", 1, 0)
    audits = {
        7: ExitAudit(
            RoadCrossings(1, 1, 0, 3, 5),
            (AuditFlag.EXITS_EXCEED_CROSSINGS,),
            (
                CriticalRoad(501, Coordinate(27.41, 37.002), 940),
                CriticalRoad(502, Coordinate(27.43, 37.01), 2750),
            ),
        )
    }

    table, info, check = CsvAccessReportWriter(tmp_path).write(
        AccessReport(summary, [site, hamlet], [record, unscored], audits)
    )

    with check.open(encoding="utf-8-sig", newline="") as handle:
        checks = list(csv.reader(handle, delimiter=";"))
    assert checks[1] == [
        "7",
        "Akçaalan",
        "Bodrum",
        "270",
        "1",
        "1",
        "1",
        "0",
        "3",
        "5",
        "CIKIS_KESISIMDEN_FAZLA",
        "way/501@37.00200,27.41000(0.9km) way/502@37.01000,27.43000(2.8km)",
    ]
    assert checks[0][-1] == "kritik_yol"
    assert len(checks) == 2  # Denetimi olmayan mezra satır almaz.

    with table.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle, delimiter=";"))
    assert rows[1][:11] == [
        "7",
        "Akçaalan",
        "Bodrum",
        "E",
        "270",
        "100",
        "strict",
        "2",
        "1",
        "0",
        "1",
    ]
    assert rows[1][-3:] == ["2", "E", "4"]
    assert rows[2][6:9] == ["none", "", ""]
    info_content = json.loads(info.read_text(encoding="utf-8"))
    assert (info_content["tek_cikisli"], info_content["denetim_tutarsiz"]) == (1, 1)
    blocker = tmp_path / "dosya"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(OutputWriteError):
        CsvAccessReportWriter(blocker).write(AccessReport(summary, [], []))


def test_road_crossing_counter_counts_boundary_cuts_from_raw_osm(tmp_path: Path) -> None:
    path = write_roads(tmp_path / "r.osm.pbf")
    # Köy 3 numaralı kavşağın çevresi: ana yol (1-2-3-4) iki kez, bağlantı yolu (3-5-6) bir kez
    # keser; 4-2 toprak yolu da iki kez keser. Yürüme yolu (7-8) süzülür, uzak kare boştur.
    around_node_3 = AuditArea(square(28.002, 37.0, half=0.0003), Coordinate(28.002, 37.0))
    far_away = AuditArea(square(28.010, 37.010, half=0.00005), Coordinate(28.010, 37.010))

    counted = PyosmiumRoadCrossingCounter().count(
        path, [around_node_3, far_away], frozenset({"footway"}), 300
    )

    # Merkez (düğüm 3) yakınında ana yol, bağlantı yolu, 4-2 yolu ve 6-4 toprak yolu (~90 m)
    # geçer; toprak yol da sayılır (D-078). Bu veride yapı yok.
    assert counted[0] == RoadCrossings(
        boundary_crossings=5,
        major_ways=3,
        minor_ways=0,
        roads_near_center=4,
        built_near_center=0,
    )
    assert counted[1] == RoadCrossings(0, 0, 0, 0, 0)  # 1,2 km uzakta; yalnız yürüme yolu var.
    assert PyosmiumRoadCrossingCounter().count(path, [], frozenset(), 300) == []
    with pytest.raises(InputDataError, match="okunamadı"):
        PyosmiumRoadCrossingCounter().count(tmp_path / "yok.osm.pbf", [far_away], frozenset(), 300)


def test_center_radius_is_measured_in_meters(tmp_path: Path) -> None:
    path = write_roads(tmp_path / "r.osm.pbf")
    # Düğüm 6'nın 200 m kuzeyi: bağlantı yolu (11) ve 6-4 toprak yolu (12) 200 m'de başlar;
    # 4-2 yolu ve ana yol ~420 m'de.
    north = Coordinate(28.002, 37.0038)
    area = AuditArea(square(28.002, 37.0038, half=0.00005), north)

    (wide,) = PyosmiumRoadCrossingCounter().count(path, [area], frozenset({"footway"}), 250)
    (narrow,) = PyosmiumRoadCrossingCounter().count(path, [area], frozenset({"footway"}), 150)

    assert wide.roads_near_center == 2
    assert narrow.roads_near_center == 0


def write_built_up(path: Path) -> Path:
    """Merkeze 50 m'de bir bina, 600 m'de bir konut alanı; açık halka ve building=no sayılmaz."""
    writer = osmium.SimpleWriter(str(path))
    rings = {
        1: [(28.0005, 37.0004), (28.0007, 37.0004), (28.0007, 37.0006), (28.0005, 37.0006)],
        2: [(28.0065, 37.0), (28.0075, 37.0), (28.0075, 37.001), (28.0065, 37.001)],
        3: [(28.0001, 37.0001), (28.0002, 37.0001), (28.0002, 37.0002)],
        4: [(28.0003, 37.0001), (28.0004, 37.0001), (28.0004, 37.0002), (28.0003, 37.0002)],
    }
    tags = {
        1: {"building": "house"},
        2: {"landuse": "residential"},
        3: {"building": "yes"},  # Kapanmayan halka: yok sayılır.
        4: {"building": "no"},
    }
    open_rings = {3}
    node_id = 100
    for way_id, ring in rings.items():
        refs = []
        for lon, lat in ring:
            writer.add_node(osmium.osm.mutable.Node(id=node_id, location=(lon, lat)))
            refs.append(node_id)
            node_id += 1
        nodes = refs if way_id in open_rings else [*refs, refs[0]]
        writer.add_way(osmium.osm.mutable.Way(id=way_id, nodes=nodes, tags=tags[way_id]))
    writer.close()
    return path


def test_built_up_area_near_center_is_counted(tmp_path: Path) -> None:
    path = write_built_up(tmp_path / "b.osm.pbf")
    center = Coordinate(28.0, 37.0)
    area = AuditArea(square(28.0, 37.0, half=0.00005), center)

    (near,) = PyosmiumRoadCrossingCounter().count(path, [area], frozenset(), 300)
    (far,) = PyosmiumRoadCrossingCounter().count(path, [area], frozenset(), 700)

    assert (near.roads_near_center, near.built_near_center) == (0, 1)  # Yalnız bina 1.
    assert far.built_near_center == 2  # Konut alanı da (~580 m).

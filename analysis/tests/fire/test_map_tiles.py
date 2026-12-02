"""Haritanın Türkiye geneli karoları (D-104): karo ağı, üretici, arşiv ve kullanım senaryosu."""

import io
from collections.abc import Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pytest
import rasterio
from PIL import Image
from rasterio.transform import from_bounds

from tayers_analysis.fire.application.map_tiles import FOREST, RELIEF, RenderMapTiles
from tayers_analysis.fire.application.ports import TileSink, VegetationInputs
from tayers_analysis.fire.domain.web_mercator import Tile, tiles_covering
from tayers_analysis.fire.infrastructure.pmtiles_archive import PmTilesArchive
from tayers_analysis.fire.infrastructure.tile_rendering import PillowTileRenderer
from tayers_analysis.shared.application.errors import OutputWriteError
from tests.fire.test_fire_use_cases import CONFIG, Catalog, archived

# -- karo ağı -------------------------------------------------------------------------------


def test_tile_bounds_and_cover() -> None:
    west, south, east, north = Tile(1, 1, 0).bounds_deg()
    assert (west, east) == pytest.approx((0, 180))
    assert north == pytest.approx(85.0511, abs=1e-4)
    assert south == pytest.approx(0, abs=1e-9)
    # Bodrum yarımadası z13'te birkaç karo.
    tiles = tiles_covering(27.3, 36.95, 27.5, 37.1, 13)
    assert {t.x for t in tiles} == {4717, 4718, 4719, 4720, 4721}
    assert Tile(13, 4719, 3191).parent() == Tile(12, 2359, 1595)
    assert len(Tile(10, 1, 1).children(2)) == 16


# -- üretici ----------------------------------------------------------------------------------

AREA = (27.60, 37.10, 27.66, 37.14)  # Küçük bir alan: z13'te birkaç karo.


def write(path: Path, data: np.ndarray, bounds: tuple[float, float, float, float]) -> Path:
    rows, cols = data.shape
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=cols,
        height=rows,
        count=1,
        dtype=data.dtype.name,
        crs="EPSG:4326",
        transform=from_bounds(*bounds, cols, rows),
    ) as raster:
        raster.write(data, 1)
    return path


@dataclass
class Sink:
    tiles: dict[tuple[int, int, int], bytes] = field(default_factory=dict)

    def put(self, z: int, x: int, y: int, png: bytes) -> None:
        self.tiles[(z, x, y)] = png

    def alpha(self, key: tuple[int, int, int]) -> np.ndarray:
        image = Image.open(io.BytesIO(self.tiles[key])).convert("RGBA")
        return np.asarray(image)[:, :, 3]


def landscape(tmp_path: Path) -> VegetationInputs:
    """27,5–27,8° D, 37,0–37,3° K; batı yarısı orman (sınıf 10), doğu yarısı tarla (40).

    CORINE: 37–38° K, 27–28° D; 27,64°'ün doğusu meyve bahçesi (222, ağırlık 0), batısı kızılçam
    (312, ağırlık 1).
    """
    classes = np.full((360, 360), 40, dtype=np.uint8)
    classes[:, :180] = 10
    worldcover = write(tmp_path / "wc.tif", classes, (27.5, 37.0, 27.8, 37.3))
    codes = np.full((1000, 1000), 312, dtype=np.int16)
    codes[:, 640:] = 222
    corine = write(tmp_path / "CLC2018_N37E027.tif", codes, (27.0, 37.0, 28.0, 38.0))
    return VegetationInputs(
        worldcover=[worldcover],
        forest_classes=[10, 20],
        corine=[corine],
        class_weights={312: 1.0, 222: 0.0},
        missing_weight=1.0,
        corine_pixels_per_degree=1000,
    )


def test_forest_tiles_follow_land_cover_and_weights(tmp_path: Path) -> None:
    sink = Sink()

    written = PillowTileRenderer(11, 13, 13).vegetation(landscape(tmp_path), AREA, sink)

    assert written == len(sink.tiles) > 0
    assert {z for z, _, _ in sink.tiles} == {11, 12, 13}
    # Tek z11 karosu alanın tamamını kapsar: batıdaki kızılçam koyu, doğudaki tarla saydam.
    (key,) = [k for k in sink.tiles if k[0] == 11]
    alpha = sink.alpha(key)
    west, south, east, north = Tile(*key).bounds_deg()

    def column(lon: float) -> int:
        return int((lon - west) / (east - west) * 256)

    row = int((north - 37.12) / (north - south) * 256)
    assert alpha[row, column(27.60)] > 200  # orman × kızılçam
    assert alpha[row, column(27.70)] == 0  # tarla
    assert alpha[row, column(27.72)] == 0  # orman sınırının doğusu


def test_corine_weight_zero_hides_forest(tmp_path: Path) -> None:
    inputs = landscape(tmp_path)
    everywhere_fruit = VegetationInputs(
        worldcover=inputs.worldcover,
        forest_classes=inputs.forest_classes,
        corine=inputs.corine,
        class_weights={312: 0.0, 222: 0.0},
        missing_weight=1.0,
        corine_pixels_per_degree=1000,
    )
    sink = Sink()

    assert PillowTileRenderer(11, 13, 13).vegetation(everywhere_fruit, AREA, sink) == 0


def test_relief_shades_slopes_and_leaves_flat_land_out(tmp_path: Path) -> None:
    heights = np.zeros((360, 360), dtype=np.float32)
    cols = np.arange(180)[None, :]
    heights[:, 180:] = cols * 8.0  # doğu yarısı doğuya doğru yükselen yamaç
    flat = write(tmp_path / "flat.tif", np.zeros((360, 360), np.float32), (27.5, 37.0, 27.8, 37.3))
    slope = write(tmp_path / "slope.tif", heights, (27.5, 37.0, 27.8, 37.3))
    renderer = PillowTileRenderer(11, 13, 13)

    assert renderer.relief([flat], AREA, Sink()) == 0
    sink = Sink()
    assert renderer.relief([slope], AREA, sink) > 0


def test_relief_can_stop_lower(tmp_path: Path) -> None:
    heights = np.random.default_rng(1).normal(500, 50, (360, 360)).astype(np.float32)
    dem = write(tmp_path / "dem.tif", heights, (27.5, 37.0, 27.8, 37.3))
    sink = Sink()

    PillowTileRenderer(11, 13, 12).relief([dem], AREA, sink)

    assert max(z for z, _, _ in sink.tiles) == 12


# -- arşiv -------------------------------------------------------------------------------------


def test_archive_replaces_the_set_only_when_writing_succeeds(tmp_path: Path) -> None:
    archive = PmTilesArchive(tmp_path / "tiles")
    assert archive.version("orman") is None
    png = Image.new("P", (256, 256))
    buffer = io.BytesIO()
    png.save(buffer, format="PNG")

    with archive.writing("orman", "v1", AREA) as sink:
        sink.put(13, 4724, 3180, buffer.getvalue())
    assert archive.version("orman") == "v1"

    with pytest.raises(RuntimeError):
        _fail_midway(archive)
    assert archive.version("orman") == "v1"
    assert not list((tmp_path / "tiles").glob("*.part"))

    with pytest.raises(OutputWriteError), archive.writing("orman", "v3", AREA):
        pass  # hiç karo yok
    assert archive.version("orman") == "v1"


def _fail_midway(archive: PmTilesArchive) -> None:
    with archive.writing("orman", "v2", AREA) as sink:
        sink.put(13, 4724, 3180, b"x")
        raise RuntimeError("üretim yarıda kaldı")


# -- kullanım senaryosu --------------------------------------------------------------------


@dataclass
class Renderer:
    calls: list[str] = field(default_factory=list)
    dem: list[Sequence[Path]] = field(default_factory=list)

    def vegetation(self, inputs: VegetationInputs, area: object, sink: TileSink) -> int:
        self.calls.append(FOREST)
        sink.put(13, 1, 1, b"png")
        return 1

    def relief(self, dem: Sequence[Path], area: object, sink: TileSink) -> int:
        self.calls.append(RELIEF)
        self.dem.append(dem)
        sink.put(13, 1, 1, b"png")
        return 1


@dataclass
class Archive:
    versions: dict[str, str] = field(default_factory=dict)

    def version(self, name: str) -> str | None:
        return self.versions.get(name)

    def writing(self, name: str, version: str, area: object) -> AbstractContextManager[TileSink]:
        @contextmanager
        def write():  # type: ignore[no-untyped-def]
            yield _NullSink()
            self.versions[name] = version

        return write()  # type: ignore[no-any-return]


class _NullSink:
    def put(self, z: int, x: int, y: int, png: bytes) -> None:
        pass


def with_dem() -> Catalog:
    catalog = Catalog()
    catalog.files["copernicus_dem"] = [
        archived("copernicus_dem", "Copernicus_DSM_COG_30_N36_00_E027_00_DEM.tif", "7"),
        archived("copernicus_dem", "Copernicus_DSM_COG_10_N36_00_E027_00_DEM.tif", "8"),
    ]
    return catalog


def test_both_sets_are_produced_once_and_relief_uses_30_m() -> None:
    renderer, archive = Renderer(), Archive()
    use_case = RenderMapTiles(with_dem(), renderer, archive, CONFIG)  # type: ignore[arg-type]
    assert not use_case.is_current()

    report = use_case.execute()

    assert report.tiles == {FOREST: 1, RELIEF: 1}
    assert [p.name for p in renderer.dem[0]] == ["Copernicus_DSM_COG_10_N36_00_E027_00_DEM.tif"]
    assert use_case.is_current()
    assert use_case.execute().tiles == {}
    assert use_case.execute(force=True).tiles == {FOREST: 1, RELIEF: 1}


def test_without_elevation_only_forest_is_produced_and_new_files_make_it_stale() -> None:
    renderer, archive = Renderer(), Archive()
    RenderMapTiles(Catalog(), renderer, archive, CONFIG).execute()  # type: ignore[arg-type]
    assert renderer.calls == [FOREST]

    catalog = Catalog()
    catalog.files["worldcover"] = [archived("worldcover", "N36E027.tif", "9")]
    stale = RenderMapTiles(catalog, renderer, archive, CONFIG)  # type: ignore[arg-type]
    assert not stale.is_current()

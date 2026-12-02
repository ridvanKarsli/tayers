"""``TileRenderer`` portunun numpy/rasterio/Pillow uygulaması (D-104).

Karolar bloklar hâlinde üretilir: en yüksek yakınlıkta 8×8 karoluk (2048×2048 piksel) bir blok
için kaynak pikseller doğrudan Web Mercator'a örneklenir, karolara bölünür ve aynı blok 2'şer 2'şer
küçültülerek üç üst yakınlığın karoları da çıkarılır. Daha alt yakınlıklar bu karolardan
birleştirilir. Bellekte aynı anda tek blok ve küçük bir özet katmanı durur.

* Orman: WorldCover pikseli (10 m) orman/çalı sınıfındaysa 1, değilse 0; CORINE sınıfının
  ağırlığıyla çarpılır (D-100). Hedef pikselin değeri kapladığı kaynak piksellerin ortalamasıdır
  (yangına yatkın örtünün payı). Sabit çam yeşili, pay saydamlıkta.
* Arazi: yükseklik çift doğrusal örneklenir, kuzeybatıdan gelen ışıkla gölgelendirilir; gölge
  koyu, ışık alan yamaç açık, düz zemin saydam.

Karolar paletli PNG'dir (en çok 32 renk): boyut küçük, kodlama hızlı. Boş karo yazılmaz.
"""

from __future__ import annotations

import io
import math
import re
import warnings
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import rasterio
from PIL import Image
from rasterio.errors import NotGeoreferencedWarning, RasterioError
from rasterio.transform import Affine, from_bounds
from rasterio.warp import Resampling, reproject
from rasterio.windows import Window
from rasterio.windows import from_bounds as window_from_bounds
from scipy.ndimage import gaussian_filter

from tayers_analysis.fire.application.ports import TileSink, VegetationInputs
from tayers_analysis.fire.domain.web_mercator import (
    EARTH_RADIUS_M,
    TILE_PIXELS,
    Tile,
    tiles_covering,
)
from tayers_analysis.shared.application.errors import InputDataError

_MERCATOR: Final = "EPSG:3857"
_WGS84: Final = "EPSG:4326"
_BLOCK_DEPTH: Final = 3  # Blok = 2³ × 2³ karo.
_PAD: Final = 2  # Kabartmada eğim hesabı için blok kenarı payı (piksel).

# Orman: sabit renk, 16 saydamlık kademesi.
_FOREST_RGB: Final = (47, 122, 75)
_FOREST_LEVELS: Final = 15
_FOREST_MIN: Final = 0.04
_FOREST_GAMMA: Final = 0.8

# Arazi: ışık kuzeybatıdan (315°, 45°), hafif yükseltilmiş eğim.
_AZIMUTH: Final = math.radians(315)
_ALTITUDE: Final = math.radians(45)
_EXAGGERATION: Final = 1.6
_SHADOW_LEVELS: Final = 12
_LIGHT_LEVELS: Final = 6
_MAX_SHADOW: Final = 0.75
_MAX_LIGHT: Final = 0.45
_GAIN: Final = 1.8

_WEIGHT_SMOOTHING: Final = 0.8  # CORINE hücresi cinsinden (≈ 80 m)
_CORINE_NO_DATA: Final = 999
_CORINE_CODES: Final = 1000
_TILE_NAME: Final = re.compile(r"([NS])(\d{2})([EW])(\d{3})")

# Blok değerlerini üreten fonksiyon: Mercator dönüşümü ve boyut → değer dizisi (NaN = boş).
_Sampler = Callable[[Affine, tuple[int, int]], np.ndarray]


@dataclass(frozen=True, slots=True)
class _Layer:
    """Bir katmanın üretimi: blok değerleri, kaynak kapsamı ve karo kodlaması."""

    sample: _Sampler
    covers: Callable[[tuple[float, float, float, float]], bool]
    encode: Callable[[np.ndarray], bytes | None]


class PillowTileRenderer:
    """Karo kümelerini üretir."""

    def __init__(
        self,
        min_zoom: int,
        max_zoom: int,
        relief_max_zoom: int,
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        self._min_zoom = min_zoom
        self._max_zoom = max_zoom
        self._relief_max_zoom = relief_max_zoom
        self._progress = progress

    def vegetation(
        self, inputs: VegetationInputs, area: tuple[float, float, float, float], sink: TileSink
    ) -> int:
        """Orman ve maki karoları."""
        source = _VegetationSource(inputs)
        return self._render(
            _Layer(source.sample, source.covers, _forest_png), area, sink, self._max_zoom
        )

    def relief(
        self, dem: Sequence[Path], area: tuple[float, float, float, float], sink: TileSink
    ) -> int:
        """Gölgeli kabartma karoları."""
        if not dem:
            raise InputDataError("Arazi karoları için yükseklik karosu yok.")
        source = _ReliefSource(dem)
        top = min(self._relief_max_zoom, self._max_zoom)
        return self._render(_Layer(source.sample, source.covers, _relief_png), area, sink, top)

    def _render(
        self, layer: _Layer, area: tuple[float, float, float, float], sink: TileSink, top: int
    ) -> int:
        sample, covers, encode = layer.sample, layer.covers, layer.encode
        depth = min(_BLOCK_DEPTH, top - self._min_zoom)
        anchor_zoom = top - depth
        anchors = [t for t in tiles_covering(*area, anchor_zoom) if covers(t.bounds_deg())]
        summaries: dict[Tile, np.ndarray] = {}
        written = 0
        for position, anchor in enumerate(anchors, start=1):
            values = _block(sample, anchor, depth)
            if values is None:
                continue
            for z_offset in range(depth, -1, -1):
                for tile, data in _cut(values, anchor, z_offset):
                    if (png := encode(data)) is not None:
                        sink.put(tile.z, tile.x, tile.y, png)
                        written += 1
                    if tile.z == anchor_zoom:
                        summaries[tile] = data
                values = _halve(values) if z_offset else values
            if position % 50 == 0 or position == len(anchors):
                self._progress(f"{position}/{len(anchors)} blok")
        for _ in range(anchor_zoom - self._min_zoom):
            summaries = _parents(summaries)
            for tile, data in summaries.items():
                if (png := encode(data)) is not None:
                    sink.put(tile.z, tile.x, tile.y, png)
                    written += 1
        return written


def _block(sample: _Sampler, anchor: Tile, depth: int) -> np.ndarray | None:
    """Bloğun en yüksek yakınlıktaki değerleri; tamamen boşsa ``None``."""
    size = TILE_PIXELS * 2**depth
    west, south, east, north = anchor.bounds_m()
    values = sample(from_bounds(west, south, east, north, size, size), (size, size))
    if not np.any(np.nan_to_num(values) != 0):
        return None
    return values


def _cut(values: np.ndarray, anchor: Tile, z_offset: int) -> Iterator[tuple[Tile, np.ndarray]]:
    """Bloğu ``anchor.z + z_offset`` karolarına böler."""
    for tile in anchor.children(z_offset):
        row = (tile.y - anchor.y * 2**z_offset) * TILE_PIXELS
        col = (tile.x - anchor.x * 2**z_offset) * TILE_PIXELS
        yield tile, values[row : row + TILE_PIXELS, col : col + TILE_PIXELS]


def _halve(values: np.ndarray) -> np.ndarray:
    """2×2 piksellerin ortalaması (boş pikseller sayılmaz)."""
    rows, cols = values.shape
    blocks = values.reshape(rows // 2, 2, cols // 2, 2)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        halved: np.ndarray = np.nanmean(blocks, axis=(1, 3)).astype(np.float32)
    return halved


def _parents(tiles: Mapping[Tile, np.ndarray]) -> dict[Tile, np.ndarray]:
    """Karoları bir üst yakınlıkta birleştirir (eksik çocuk boş sayılır)."""
    groups: dict[Tile, np.ndarray] = {}
    for tile, data in tiles.items():
        parent = tile.parent()
        canvas = groups.get(parent)
        if canvas is None:
            canvas = np.full((TILE_PIXELS * 2, TILE_PIXELS * 2), np.nan, dtype=np.float32)
            groups[parent] = canvas
        row, col = (tile.y % 2) * TILE_PIXELS, (tile.x % 2) * TILE_PIXELS
        canvas[row : row + TILE_PIXELS, col : col + TILE_PIXELS] = data
    return {parent: _halve(canvas) for parent, canvas in groups.items()}


# -- Kaynaklar ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Raster:
    path: Path
    bounds: tuple[float, float, float, float]  # batı, güney, doğu, kuzey (derece)


def _rasters(paths: Sequence[Path]) -> list[_Raster]:
    rasters = []
    for path in paths:
        try:
            with rasterio.open(path) as dataset:
                b = dataset.bounds
                rasters.append(_Raster(path, (b.left, b.bottom, b.right, b.top)))
        except RasterioError as error:
            raise InputDataError(f"Raster okunamadı ({path.name}): {error}") from error
    return rasters


def _intersects(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _degrees(transform: Affine, shape: tuple[int, int]) -> tuple[float, float, float, float]:
    """Mercator ızgarasının derece kutusu."""
    height, width = shape
    west, north = transform @ (0, 0)
    east, south = transform @ (width, height)

    def lon(x: float) -> float:
        return math.degrees(x / EARTH_RADIUS_M)

    def lat(y: float) -> float:
        return math.degrees(2 * math.atan(math.exp(y / EARTH_RADIUS_M)) - math.pi / 2)

    return lon(west), lat(south), lon(east), lat(north)


class _VegetationSource:
    """WorldCover × CORINE ağırlığı; Mercator bloğuna ortalamayla örneklenir."""

    def __init__(self, inputs: VegetationInputs) -> None:
        self._worldcover = _rasters(inputs.worldcover)
        self._classes = np.array(sorted(inputs.forest_classes))
        self._corine = {_corner(p): p for p in inputs.corine}
        self._weighted = bool(inputs.class_weights)
        self._ppd = inputs.corine_pixels_per_degree
        self._missing = inputs.missing_weight
        self._lookup = np.zeros(_CORINE_CODES + 1, dtype=np.float32)
        for code, weight in inputs.class_weights.items():
            self._lookup[code] = weight
        self._lookup[:100] = inputs.missing_weight
        self._lookup[_CORINE_NO_DATA] = inputs.missing_weight
        self._lookup[_CORINE_CODES] = inputs.missing_weight

    def covers(self, box: tuple[float, float, float, float]) -> bool:
        return any(_intersects(r.bounds, box) for r in self._worldcover)

    def sample(self, transform: Affine, shape: tuple[int, int]) -> np.ndarray:
        box = _degrees(transform, shape)
        result = np.full(shape, np.nan, dtype=np.float32)
        for raster in self._worldcover:
            if not _intersects(raster.bounds, box):
                continue
            with rasterio.open(raster.path) as dataset:
                window = _window(dataset, box)
                if window is None:
                    continue
                classes = dataset.read(1, window=window)
                src_transform = dataset.window_transform(window)
                values = np.isin(classes, self._classes).astype(np.float32)
                if self._weighted:
                    values *= self._weights(src_transform, classes.shape, dataset.res[0])
                values[classes == 0] = np.nan  # WorldCover "veri yok"
            part = np.full(shape, np.nan, dtype=np.float32)
            reproject(
                values,
                part,
                src_transform=src_transform,
                src_crs=_WGS84,
                src_nodata=np.nan,
                dst_transform=transform,
                dst_crs=_MERCATOR,
                dst_nodata=np.nan,
                resampling=Resampling.average,
            )
            result = np.where(np.isnan(result), part, result)
        return result

    def _weights(self, transform: Affine, shape: tuple[int, int], resolution: float) -> np.ndarray:
        """Her WorldCover pikselinin CORINE ağırlığı, hücreler arasında yumuşak geçişle.

        CORINE 100 m'lik hücrelerdir ve sınırları genelleştirilmiştir (en küçük alan 25 ha);
        ağırlık en yakın hücreden alınsa orman köy ölçeğinde 100 m'lik karelerle kesilir. Ağırlık
        ızgarası hafifçe yumuşatılır ve piksel merkezlerine çift doğrusal aradeğerlenir.
        """
        rows, cols = shape
        west, north = transform.c, transform.f
        # Piksel merkezlerinin CORINE ağındaki (küresel, hücre merkezine göre) kesirli konumu.
        row_pos = (90 - (north - (np.arange(rows) + 0.5) * resolution)) * self._ppd - 0.5
        col_pos = (west + (np.arange(cols) + 0.5) * resolution + 180) * self._ppd - 0.5
        r0, c0 = math.floor(row_pos.min()) - 2, math.floor(col_pos.min()) - 2
        r1, c1 = math.ceil(row_pos.max()) + 3, math.ceil(col_pos.max()) + 3
        codes = np.full((r1 - r0, c1 - c0), _CORINE_CODES, dtype=np.int32)
        for (south, west_deg), path in self._corine.items():
            tile_r0 = round((90 - (south + 1)) * self._ppd)
            tile_c0 = round((west_deg + 180) * self._ppd)
            top, left = max(r0, tile_r0), max(c0, tile_c0)
            bottom, right = min(r1, tile_r0 + self._ppd), min(c1, tile_c0 + self._ppd)
            if top >= bottom or left >= right:
                continue
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", NotGeoreferencedWarning)
                with rasterio.open(path) as dataset:
                    block = dataset.read(
                        1, window=Window(left - tile_c0, top - tile_r0, right - left, bottom - top)
                    ).astype(np.int32)
            block = np.where((block < 0) | (block >= _CORINE_CODES), _CORINE_CODES, block)
            codes[top - r0 : bottom - r0, left - c0 : right - c0] = block
        weights = gaussian_filter(self._lookup[codes], sigma=_WEIGHT_SMOOTHING, mode="nearest")
        by_row = _interpolate(weights, row_pos - r0, axis=0)
        return _interpolate(by_row, col_pos - c0, axis=1)


def _interpolate(values: np.ndarray, positions: np.ndarray, axis: int) -> np.ndarray:
    """Tek eksen boyunca doğrusal aradeğer (konumlar ``values`` dizinine göre kesirli)."""
    size = values.shape[axis]
    lower = np.clip(np.floor(positions).astype(np.int64), 0, size - 2)
    fraction = np.clip(positions - lower, 0.0, 1.0).astype(np.float32)
    a = np.take(values, lower, axis=axis)
    b = np.take(values, lower + 1, axis=axis)
    shape = [1, 1]
    shape[axis] = -1
    weight = fraction.reshape(shape)
    blended: np.ndarray = (a * (1 - weight) + b * weight).astype(np.float32)
    return blended


class _ReliefSource:
    """Yükseklik → gölgeli kabartma (düz zemine göre fark; NaN = veri yok)."""

    def __init__(self, dem: Sequence[Path]) -> None:
        self._dem = _rasters(dem)

    def covers(self, box: tuple[float, float, float, float]) -> bool:
        return any(_intersects(r.bounds, box) for r in self._dem)

    def sample(self, transform: Affine, shape: tuple[int, int]) -> np.ndarray:
        height, width = shape
        pixel = transform.a
        padded_transform = transform @ Affine.translation(-_PAD, -_PAD)
        padded = (height + 2 * _PAD, width + 2 * _PAD)
        box = _degrees(padded_transform, padded)
        heights = np.full(padded, np.nan, dtype=np.float32)
        for raster in self._dem:
            if not _intersects(raster.bounds, box):
                continue
            part = np.full(padded, np.nan, dtype=np.float32)
            with rasterio.open(raster.path) as dataset:
                reproject(
                    rasterio.band(dataset, 1),
                    part,
                    src_nodata=dataset.nodata,
                    dst_transform=padded_transform,
                    dst_crs=_MERCATOR,
                    dst_nodata=np.nan,
                    resampling=Resampling.bilinear,
                )
            heights = np.where(np.isnan(heights), part, heights)
        top = padded_transform.f
        shade = _hillshade(heights, pixel_m=pixel, top=top)
        delta = shade - math.sin(_ALTITUDE)
        delta[np.isnan(heights)] = np.nan
        cropped: np.ndarray = delta[_PAD : _PAD + height, _PAD : _PAD + width]
        return cropped


def _hillshade(heights: np.ndarray, *, pixel_m: float, top: float) -> np.ndarray:
    """Işıklandırma (0–1); düz zeminde ``sin(yükseklik açısı)``."""
    filled = np.where(np.isnan(heights), 0.0, heights).astype(np.float64)
    rows = filled.shape[0]
    y = top - (np.arange(rows) + 0.5) * pixel_m
    lat = 2 * np.arctan(np.exp(y / EARTH_RADIUS_M)) - np.pi / 2
    ground = (pixel_m * np.cos(lat))[:, None]  # Mercator metresi → yerdeki metre
    d_row, d_col = np.gradient(filled)
    dz_dx = d_col / ground * _EXAGGERATION
    dz_dy = -d_row / ground * _EXAGGERATION
    facing = -dz_dx * math.sin(_AZIMUTH) - dz_dy * math.cos(_AZIMUTH)
    shade = (math.sin(_ALTITUDE) + math.cos(_ALTITUDE) * facing) / np.sqrt(1 + dz_dx**2 + dz_dy**2)
    shaded: np.ndarray = np.clip(shade, 0.0, 1.0).astype(np.float32)
    return shaded


def _window(
    dataset: rasterio.DatasetReader, box: tuple[float, float, float, float]
) -> Window | None:
    """Kutunun karodaki penceresi (1 piksel pay, karoya kırpılmış)."""
    west, south, east, north = box
    res = dataset.res[0]
    window = (
        window_from_bounds(
            west - res, south - res, east + res, north + res, transform=dataset.transform
        )
        .round_offsets()
        .round_lengths()
    )
    window = window.intersection(Window(0, 0, dataset.width, dataset.height))
    return window if window.width > 0 and window.height > 0 else None


def _corner(path: Path) -> tuple[int, int]:
    """CORINE karosunun adındaki güneybatı köşesi (enlem, boylam)."""
    match = _TILE_NAME.search(path.name)
    if match is None:
        raise InputDataError(f"Arazi örtüsü karosunun adında köşe yok: {path.name}")
    lat_sign, lat, lon_sign, lon = match.groups()
    return int(lat) * (1 if lat_sign == "N" else -1), int(lon) * (1 if lon_sign == "E" else -1)


# -- Kodlama ------------------------------------------------------------------------------


def _palette_png(indices: np.ndarray, palette: Sequence[tuple[int, int, int, int]]) -> bytes:
    image = Image.fromarray(indices.astype(np.uint8), mode="P")
    image.putpalette([channel for r, g, b, _ in palette for channel in (r, g, b)])
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", transparency=bytes(a for *_, a in palette), compress_level=9)
    return buffer.getvalue()


_FOREST_PALETTE: Final = [(0, 0, 0, 0)] + [
    (*_FOREST_RGB, round(255 * level / _FOREST_LEVELS)) for level in range(1, _FOREST_LEVELS + 1)
]

_RELIEF_PALETTE: Final = (
    [(0, 0, 0, 0)]
    + [
        (0, 0, 0, round(255 * _MAX_SHADOW * s / _SHADOW_LEVELS))
        for s in range(1, _SHADOW_LEVELS + 1)
    ]
    + [
        (255, 255, 255, round(255 * _MAX_LIGHT * s / _LIGHT_LEVELS))
        for s in range(1, _LIGHT_LEVELS + 1)
    ]
)


def _forest_png(ratios: np.ndarray) -> bytes | None:
    """Pay (0–1) → saydamlık kademesi; hiç örtü yoksa ``None``."""
    values = np.nan_to_num(ratios, nan=0.0).clip(0.0, 1.0)
    levels = np.where(
        values >= _FOREST_MIN, np.ceil(values**_FOREST_GAMMA * _FOREST_LEVELS), 0
    ).astype(np.uint8)
    if not levels.any():
        return None
    return _palette_png(levels, _FOREST_PALETTE)


def _relief_png(delta: np.ndarray) -> bytes | None:
    """Düz zemine göre ışık farkı → gölge ya da ışık kademesi; düz karo ``None``."""
    values = np.nan_to_num(delta, nan=0.0) * _GAIN
    shadow = np.round(np.clip(-values / _MAX_SHADOW, 0, 1) * _SHADOW_LEVELS).astype(np.uint8)
    light = np.round(np.clip(values / _MAX_LIGHT, 0, 1) * _LIGHT_LEVELS).astype(np.uint8)
    indices = np.where(shadow > 0, shadow, np.where(light > 0, _SHADOW_LEVELS + light, 0))
    if not indices.any():
        return None
    return _palette_png(indices, _RELIEF_PALETTE)

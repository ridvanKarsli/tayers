"""WorldCover karolarından orman oranı ızgarası (``ForestGridSource`` portu, rasterio).

WorldCover 10 m çözünürlüktedir; bir ilin tamamı yüz milyonlarca piksel eder. Her hücresi
``aggregation_pixels × aggregation_pixels`` piksel (~100 m) olan bir oran ızgarası bir kez
üretilir ve ``data/processed/forest/`` altında saklanır. Oran = orman sınıfındaki piksel /
verisi olan piksel (0 = veri yok sayılmaz). Karo olmayan yerde hücre boştur (``NaN``); oran
sorgusu orada ``None`` döner, böylece verisi olmayan düğüm güvenli bölge sayılmaz.

Tüm WorldCover karoları aynı küresel piksel ağını paylaşır (1/12000°); hücreler bu ağa
hizalanır, böylece karo sınırlarında kayma olmaz.

Yangına yatkınlık (D-100): arazi örtüsü (CORINE, 100 m) verilirse her hücrenin oranı, hücreye
düşen sınıfın ağırlığıyla çarpılır. WorldCover çay, fındık ve meyve bahçelerini de "ağaç örtüsü"
sayar; CORINE bunları ormandan ve makiden ayırır. CORINE karoları aynı 0,001°'lik ağdadır.
"""

from __future__ import annotations

import hashlib
import math
import re
import warnings
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

import numpy as np
import rasterio
import shapely
from rasterio.errors import NotGeoreferencedWarning, RasterioError
from rasterio.windows import Window
from shapely import wkt

from tayers_analysis.shared.application.errors import (
    ConfigurationError,
    InputDataError,
    OutputWriteError,
)
from tayers_analysis.shared.application.ports import LandCoverWeights
from tayers_analysis.shared.domain.geo import BoundingBox, Coordinate

_METERS_PER_DEGREE: Final = 111_320.0


_NO_DATA: Final = 0


_ROWS_PER_READ: Final = 64


# CORINE kodları üç basamaklıdır; 999 "veri yok", negatif değerler servisin boş değeridir.
_CORINE_CODES: Final = 1000
_CORINE_NO_DATA: Final = 999


# Hücre boyu ile arazi örtüsü pikseli aynı olmalı (kayan nokta payı).
_ALIGNMENT_TOLERANCE: Final = 1e-6


_TILE_NAME: Final = re.compile(r"([NS])(\d{2})([EW])(\d{3})")


# Hücre sınırına denk gelen kenarlar kayan nokta yuvarlamasıyla ~1e-12'lik paylar üretir.
_MIN_SHARE: Final = 1e-6  # Hücre satırı; bir okuma ~ 64 × 12 piksel satırı.


class NumpyForestGrid:
    """Hücre başına orman oranı (``NaN`` = veri yok)."""

    def __init__(self, ratios: np.ndarray, west: float, north: float, cell_degrees: float) -> None:
        self._ratios = ratios
        self._west = west
        self._north = north
        self._cell = cell_degrees

    @property
    def ratios(self) -> np.ndarray:
        """Oran dizisi (satır kuzeyden güneye)."""
        return self._ratios

    @property
    def west(self) -> float:
        """Izgaranın batı kenarı (derece)."""
        return self._west

    @property
    def north(self) -> float:
        """Izgaranın kuzey kenarı (derece)."""
        return self._north

    @property
    def cell(self) -> float:
        """Hücre boyu (derece)."""
        return self._cell

    def save(self, path: Path) -> None:
        """Izgarayı ``.npz`` olarak kaydeder (önce geçici adla, sonra yerine taşır)."""
        partial = path.with_name(path.name + ".part.npz")
        np.savez_compressed(
            partial, ratios=self._ratios, west=self._west, north=self._north, cell=self._cell
        )
        partial.replace(path)

    @classmethod
    def from_file(cls, path: Path) -> NumpyForestGrid:
        """Kaydedilmiş ızgara."""
        with np.load(path) as stored:
            return cls(
                stored["ratios"],
                float(stored["west"]),
                float(stored["north"]),
                float(stored["cell"]),
            )

    def ratio_around(self, point: Coordinate, radius_m: float) -> float | None:
        """Noktanın ``radius_m`` çevresindeki hücrelerin ortalama orman oranı."""
        row = (self._north - point.lat) / self._cell
        col = (point.lon - self._west) / self._cell
        rows_r = radius_m / (self._cell * _METERS_PER_DEGREE)
        cols_r = rows_r / max(math.cos(math.radians(point.lat)), 0.01)
        r0, r1 = math.floor(row - rows_r), math.ceil(row + rows_r) + 1
        c0, c1 = math.floor(col - cols_r), math.ceil(col + cols_r) + 1
        height, width = self._ratios.shape
        r0, r1, c0, c1 = max(r0, 0), min(r1, height), max(c0, 0), min(c1, width)
        if r0 >= r1 or c0 >= c1:
            return None
        rr, cc = np.mgrid[r0:r1, c0:c1]
        inside = ((rr + 0.5 - row) / rows_r) ** 2 + ((cc + 0.5 - col) / cols_r) ** 2 <= 1
        values = self._ratios[r0:r1, c0:c1][inside]
        values = values[~np.isnan(values)]
        return float(values.mean()) if values.size else None

    def cells_within(self, area_wkt: str) -> list[tuple[float, float]]:
        """Alanla kesişen hücrelerin oranı ve hücrenin alana düşen payı (``NaN`` hariç)."""
        area = wkt.loads(area_wkt)
        if area.is_empty:
            return []
        min_lon, min_lat, max_lon, max_lat = area.bounds
        height, width = self._ratios.shape
        r0 = max(math.floor((self._north - max_lat) / self._cell), 0)
        r1 = min(math.floor((self._north - min_lat) / self._cell) + 1, height)
        c0 = max(math.floor((min_lon - self._west) / self._cell), 0)
        c1 = min(math.floor((max_lon - self._west) / self._cell) + 1, width)
        if r0 >= r1 or c0 >= c1:
            return []
        rows, cols = np.mgrid[r0:r1, c0:c1]
        west = self._west + cols.ravel() * self._cell
        north = self._north - rows.ravel() * self._cell
        cells = shapely.box(west, north - self._cell, west + self._cell, north)
        shapely.prepare(area)
        hit = shapely.intersects(area, cells)
        values = self._ratios[r0:r1, c0:c1].ravel()[hit]
        shares = shapely.area(shapely.intersection(cells[hit], area)) / self._cell**2
        keep = ~np.isnan(values) & (shares > _MIN_SHARE)
        return [(float(v), float(w)) for v, w in zip(values[keep], shares[keep], strict=True)]


class WorldCoverForestGridSource:
    """Izgarayı üretir ya da önbellekten okur."""

    def __init__(self, cache_dir: Path) -> None:
        self._cache_dir = cache_dir

    def load(  # noqa: PLR0913 - ızgarayı belirleyen girdiler
        self,
        tiles: Sequence[Path],
        area: BoundingBox,
        forest_classes: Sequence[int],
        aggregation_pixels: int,
        cache_key: str,
        *,
        land_cover: LandCoverWeights | None = None,
    ) -> NumpyForestGrid:
        """Izgara; aynı girdilerle daha önce üretildiyse diskten okunur."""
        weights = "" if land_cover is None else _weights_key(land_cover)
        key = hashlib.sha256(
            f"{cache_key}|{area.as_csv()}|{sorted(forest_classes)}|{aggregation_pixels}"
            f"{weights}".encode()
        ).hexdigest()[:16]
        path = self._cache_dir / f"forest_{key}.npz"
        if path.exists():
            return NumpyForestGrid.from_file(path)
        grid = _build(tiles, area, np.array(forest_classes), aggregation_pixels)
        if land_cover is not None:
            grid = _weighted(grid, land_cover)
        try:
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            grid.save(path)
        except OSError as error:
            raise OutputWriteError(f"Orman ızgarası kaydedilemedi: {error}") from error
        return grid


def _weights_key(land_cover: LandCoverWeights) -> str:
    """Önbellek anahtarına giren arazi örtüsü bilgisi: karo adları, ağırlıklar, çözünürlük."""
    names = sorted(path.name for path in land_cover.tiles)
    weights = sorted(land_cover.class_weights.items())
    return (
        f"|lc:{names}|{weights}|{land_cover.missing_weight}|{land_cover.pixels_per_degree}"
        f"|{land_cover.tile_degrees}"
    )


def _weighted(grid: NumpyForestGrid, land_cover: LandCoverWeights) -> NumpyForestGrid:
    """Her hücrenin oranını, hücreye düşen arazi örtüsü sınıfının ağırlığıyla çarpar."""
    ppd = land_cover.pixels_per_degree
    if abs(grid.cell * ppd - 1) > _ALIGNMENT_TOLERANCE:
        raise ConfigurationError(
            f"Arazi örtüsü çözünürlüğü (1/{ppd}°) orman ızgarası hücresiyle ({grid.cell:.6f}°) "
            "aynı değil: data_sources.corine.pixels_per_degree ve forest.grid_aggregation_pixels"
        )
    weights = np.full(grid.ratios.shape, land_cover.missing_weight, dtype=np.float32)
    lookup = _lookup(land_cover.class_weights, land_cover.missing_weight)
    row_origin = round((90 - grid.north) * ppd)
    col_origin = round((grid.west + 180) * ppd)
    for tile in land_cover.tiles:
        south, west = _tile_corner(tile)
        top = round((90 - (south + land_cover.tile_degrees)) * ppd) - row_origin
        left = round((west + 180) * ppd) - col_origin
        codes = _read_codes(tile)
        _paste(weights, lookup[codes], top, left)
    return NumpyForestGrid(grid.ratios * weights, grid.west, grid.north, grid.cell)


def _lookup(class_weights: Mapping[int, float], missing: float) -> np.ndarray:
    """Kod → ağırlık tablosu; dizinin son elemanı tablo dışı (boş) değerler içindir."""
    table = np.zeros(_CORINE_CODES + 1, dtype=np.float32)
    for code, weight in class_weights.items():
        table[code] = weight
    table[_CORINE_NO_DATA] = missing
    table[:100] = missing  # 0 ve tanımsız kodlar
    table[_CORINE_CODES] = missing
    return table


def _read_codes(tile: Path) -> np.ndarray:
    """Karonun sınıf kodları; tablo dışındaki değerler (boş değer) son dizine gider."""
    try:
        # Servisin karosunda coğrafi etiket olmayabilir; yer dosya adından okunur.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", NotGeoreferencedWarning)
            with rasterio.open(tile) as dataset:
                codes = dataset.read(1).astype(np.int32)
    except RasterioError as error:
        raise InputDataError(f"Arazi örtüsü karosu okunamadı ({tile.name}): {error}") from error
    return np.where((codes < 0) | (codes >= _CORINE_CODES), _CORINE_CODES, codes)


def _paste(target: np.ndarray, values: np.ndarray, top: int, left: int) -> None:
    """``values`` dizisini ``target``'ın ``(top, left)`` konumuna, taşan kısmı kırparak yazar."""
    height, width = target.shape
    r0, c0 = max(top, 0), max(left, 0)
    r1, c1 = min(top + values.shape[0], height), min(left + values.shape[1], width)
    if r0 >= r1 or c0 >= c1:
        return
    target[r0:r1, c0:c1] = values[r0 - top : r1 - top, c0 - left : c1 - left]


def _tile_corner(tile: Path) -> tuple[int, int]:
    """Dosya adındaki güneybatı köşesi (enlem, boylam), ör. ``CLC2018_N41E040.tif``."""
    match = _TILE_NAME.search(tile.name)
    if match is None:
        raise InputDataError(f"Arazi örtüsü karosunun adında köşe yok: {tile.name}")
    lat_sign, lat, lon_sign, lon = match.groups()
    return (
        int(lat) * (1 if lat_sign == "N" else -1),
        int(lon) * (1 if lon_sign == "E" else -1),
    )


def _build(
    tiles: Sequence[Path], area: BoundingBox, classes: np.ndarray, aggregation: int
) -> NumpyForestGrid:
    if not tiles:
        raise InputDataError("Orman ızgarası için WorldCover karosu yok.")
    resolution = _resolution(tiles[0])
    cell = resolution * aggregation
    col_start = math.floor((area.min_lon + 180) / cell)
    col_end = math.ceil((area.max_lon + 180) / cell)
    row_start = math.floor((90 - area.max_lat) / cell)
    row_end = math.ceil((90 - area.min_lat) / cell)
    ratios = np.full((row_end - row_start, col_end - col_start), np.nan, dtype=np.float32)
    for tile in tiles:
        _fill(
            tile,
            ratios,
            grid_origin=(row_start, col_start),
            resolution=resolution,
            aggregation=aggregation,
            classes=classes,
        )
    return NumpyForestGrid(ratios, col_start * cell - 180, 90 - row_start * cell, cell)


def _resolution(tile: Path) -> float:
    try:
        with rasterio.open(tile) as dataset:
            return float(dataset.res[0])
    except RasterioError as error:
        raise InputDataError(f"WorldCover karosu açılamadı ({tile.name}): {error}") from error


def _fill(  # noqa: PLR0913 - hizalama için gereken değerler
    tile: Path,
    ratios: np.ndarray,
    *,
    grid_origin: tuple[int, int],
    resolution: float,
    aggregation: int,
    classes: np.ndarray,
) -> None:
    """Karonun ızgarayla kesişen hücrelerini doldurur."""
    try:
        with rasterio.open(tile) as dataset:
            # Karonun küresel piksel ağındaki yeri.
            pixel_col = round((dataset.bounds.left + 180) / resolution)
            pixel_row = round((90 - dataset.bounds.top) / resolution)
            tile_cells = (dataset.height // aggregation, dataset.width // aggregation)
            first = (pixel_row // aggregation, pixel_col // aggregation)
            rows = _overlap(first[0], tile_cells[0], grid_origin[0], ratios.shape[0])
            cols = _overlap(first[1], tile_cells[1], grid_origin[1], ratios.shape[1])
            if rows is None or cols is None:
                return
            for row in range(rows[0], rows[1], _ROWS_PER_READ):
                last = min(row + _ROWS_PER_READ, rows[1])
                window = Window(
                    (cols[0] - first[1]) * aggregation,
                    (row - first[0]) * aggregation,
                    (cols[1] - cols[0]) * aggregation,
                    (last - row) * aggregation,
                )
                pixels = dataset.read(1, window=window)
                ratios[
                    row - grid_origin[0] : last - grid_origin[0],
                    cols[0] - grid_origin[1] : cols[1] - grid_origin[1],
                ] = _aggregate(pixels, aggregation, classes)
    except RasterioError as error:
        raise InputDataError(f"WorldCover karosu okunamadı ({tile.name}): {error}") from error


def _overlap(first: int, count: int, grid_first: int, grid_count: int) -> tuple[int, int] | None:
    start, end = max(first, grid_first), min(first + count, grid_first + grid_count)
    return (start, end) if start < end else None


def _aggregate(pixels: np.ndarray, aggregation: int, classes: np.ndarray) -> np.ndarray:
    rows, cols = pixels.shape[0] // aggregation, pixels.shape[1] // aggregation
    blocks = pixels[: rows * aggregation, : cols * aggregation].reshape(
        rows, aggregation, cols, aggregation
    )
    valid = (blocks != _NO_DATA).sum(axis=(1, 3))
    forest = np.isin(blocks, classes).sum(axis=(1, 3))
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(valid > 0, forest / valid, np.nan).astype(np.float32)

"""Arşivdeki girdi dosyalarını bulmak (eşleştirme ve çekirdek motor ortak kullanır).

Her fonksiyon eksik girdide kullanıcıya hangi komutu çalıştıracağını söyler.
"""

from __future__ import annotations

from collections.abc import Sequence

from tayers_analysis.archive.application.catalog import ArchiveCatalog, ArchivedFile
from tayers_analysis.archive.domain.firms import (
    AVAILABILITY_FILE_NAME,
    current_periods,
    parse_period,
)
from tayers_analysis.shared.application.errors import ConfigurationError

_OSM_SUFFIX = ".osm.pbf"


_TUIK_SUFFIX = ".xls"


HOUSEHOLD_SOURCE = "tuik_hanehalki"


_TIFF_SUFFIX = ".tif"


def osm_file(catalog: ArchiveCatalog) -> ArchivedFile:
    """Arşivdeki tek OSM dosyası."""
    found = [f for f in catalog.latest_files("osm") if _has_suffix(f, _OSM_SUFFIX)]
    if len(found) != 1:
        raise ConfigurationError(
            f"Arşivde tek bir OSM dosyası olmalı (bulunan: {len(found)}). Önce: tayers fetch osm"
        )
    return found[0]


def boundary_files(catalog: ArchiveCatalog) -> tuple[ArchivedFile, ArchivedFile]:
    """GeoBoundaries il (ADM1) ve ilçe (ADM2) dosyaları."""
    files = catalog.latest_files("geoboundaries")
    return (
        _single(files, "-ADM1", "tayers fetch geoboundaries"),
        _single(files, "-ADM2", "tayers fetch geoboundaries"),
    )


def tuik_files(catalog: ArchiveCatalog) -> tuple[ArchivedFile, ...]:
    """TÜİK dosyaları, arşivlenme sırasıyla (sonraki öncekini geçersiz kılar)."""
    files = tuple(
        sorted(
            (f for f in catalog.latest_files("tuik") if _has_suffix(f, _TUIK_SUFFIX)),
            key=lambda f: (f.downloaded_at, f.file_path),
        )
    )
    if not files:
        raise ConfigurationError(
            "Arşivde TÜİK dosyası yok. Önce: tayers import tuik <dosya.xls> "
            "(nereden indirileceği: tayers sources)"
        )
    return files


def household_files(catalog: ArchiveCatalog) -> tuple[ArchivedFile, ...]:
    """TÜİK il başına hanehalkı büyüklüğü dosyaları, arşivlenme sırasıyla (D-091)."""
    return tuple(
        sorted(
            (f for f in catalog.latest_files(HOUSEHOLD_SOURCE) if _has_suffix(f, ".xlsx")),
            key=lambda f: (f.downloaded_at, f.file_path),
        )
    )


def worldcover_tiles(catalog: ArchiveCatalog) -> tuple[ArchivedFile, ...]:
    """WorldCover karoları."""
    tiles = tuple(f for f in catalog.latest_files("worldcover") if _has_suffix(f, _TIFF_SUFFIX))
    if not tiles:
        raise ConfigurationError("Arşivde WorldCover karosu yok. Önce: tayers fetch worldcover")
    return tiles


def firms_files(
    catalog: ArchiveCatalog, products: Sequence[str], area_label: str
) -> dict[str, tuple[tuple[str, ArchivedFile], ...]]:
    """Ürün → ``(dönem, dosya)`` listesi (döneme göre). Ad biçimi: ``{ÜRÜN}_{ALAN}_{DÖNEM}.csv``.

    Dönem yıl (``2025``) ya da ay (``2026-08``) olur; süren dönemin adı ``_partial`` ile biter.
    Aynı dönemin tamamlanmış kopyası varsa yarım kopya kullanılmaz (D-083). Başka alan etiketiyle
    indirilmiş eski dosyalar (ör. yalnızca Muğla) dikkate alınmaz.
    """
    archived = catalog.latest_files("firms")
    found: dict[str, tuple[tuple[str, ArchivedFile], ...]] = {}
    for product in products:
        periods = [
            (period, file)
            for file in archived
            if (period := parse_period(file.file_name, product, area_label)) is not None
        ]
        found[product] = tuple(current_periods(periods))
    if not any(found.values()):
        raise ConfigurationError(
            f"Arşivde '{area_label}' alanı için FIRMS dosyası yok. Önce: tayers fetch firms"
        )
    return found


def firms_availability(catalog: ArchiveCatalog) -> ArchivedFile | None:
    """FIRMS veri kapsamı yanıtının son arşivlenen kopyası (yoksa ``None``)."""
    return next(
        (f for f in catalog.latest_files("firms") if f.file_name == AVAILABILITY_FILE_NAME), None
    )


def _has_suffix(archived: ArchivedFile, suffix: str) -> bool:
    return archived.file_name.lower().endswith(suffix)


def _single(files: Sequence[ArchivedFile], marker: str, hint: str) -> ArchivedFile:
    found = [f for f in files if marker in f.file_name]
    if len(found) != 1:
        raise ConfigurationError(
            f"Arşivde '{marker}' içeren tek bir dosya olmalı (bulunan: {len(found)}). Önce: {hint}"
        )
    return found[0]


CORINE_SOURCE = "corine"


def dem_tiles(catalog: ArchiveCatalog, *, prefer_fine: bool = False) -> tuple[ArchivedFile, ...]:
    """Yükseklik (Copernicus DEM) karoları; arşivde yoksa boş.

    Aynı karonun iki çözünürlüğü varsa ``prefer_fine`` ile 30 m'lik, yoksa 90 m'lik olanı alınır.
    Dosya adı: ``Copernicus_DSM_COG_{10|30}_{N36_00_E027_00}_DEM.tif`` (10 = 30 m, 30 = 90 m).
    """
    wanted = "_COG_10_" if prefer_fine else "_COG_30_"
    best: dict[str, ArchivedFile] = {}
    for file in catalog.latest_files("copernicus_dem"):
        if not _has_suffix(file, _TIFF_SUFFIX):
            continue
        name = file.file_name
        tile = name.split("_COG_", 1)[-1][3:]
        if tile not in best or wanted in name:
            best[tile] = file
    return tuple(best[tile] for tile in sorted(best))


def corine_tiles(catalog: ArchiveCatalog) -> tuple[ArchivedFile, ...]:
    """CORINE arazi örtüsü karoları (D-100)."""
    tiles = tuple(f for f in catalog.latest_files(CORINE_SOURCE) if _has_suffix(f, _TIFF_SUFFIX))
    if not tiles:
        raise ConfigurationError(
            "Arşivde arazi örtüsü (CORINE) karosu yok. Önce: tayers fetch corine"
        )
    return tiles

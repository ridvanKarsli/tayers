"""Orman oranı ızgarasının girdileri: çekirdek motor ve yangın modülü aynı ızgarayı kullanır.

Izgara WorldCover'dan üretilir; ayarda yangına yatkınlık ağırlıkları varsa (D-100) CORINE
karolarıyla tartılır. İki modül de aynı dosyaları, aynı anahtarı kullanır: önbellekteki ızgara
paylaşılır ve sonuçların veri sürümü aynı girdilerden çıkar.
"""

from __future__ import annotations

from tayers_analysis.archive.application import inputs as archive_inputs
from tayers_analysis.archive.application.catalog import (
    ArchiveCatalog,
    ArchivedFile,
    files_version,
)
from tayers_analysis.shared.application.config import AnalysisConfig
from tayers_analysis.shared.application.errors import ConfigurationError
from tayers_analysis.shared.application.ports import (
    ForestGrid,
    ForestGridSource,
    LandCoverWeights,
)
from tayers_analysis.shared.domain.geo import BoundingBox


def forest_files(catalog: ArchiveCatalog, config: AnalysisConfig) -> tuple[ArchivedFile, ...]:
    """Izgaraya giren arşiv dosyaları (veri sürümü için)."""
    files = archive_inputs.worldcover_tiles(catalog)
    if config.forest.fire_prone_weights:
        files = (*files, *archive_inputs.corine_tiles(catalog))
    return files


def load_forest_grid(
    source: ForestGridSource,
    catalog: ArchiveCatalog,
    config: AnalysisConfig,
    area: BoundingBox,
) -> ForestGrid:
    """Alanın orman (yangına yatkın örtü) oranı ızgarası."""
    worldcover = archive_inputs.worldcover_tiles(catalog)
    return source.load(
        [catalog.absolute_path(t) for t in worldcover],
        area,
        config.forest.worldcover_forest_classes,
        config.forest.grid_aggregation_pixels,
        files_version(worldcover),
        land_cover=_land_cover(catalog, config),
    )


def _land_cover(catalog: ArchiveCatalog, config: AnalysisConfig) -> LandCoverWeights | None:
    forest = config.forest
    if not forest.fire_prone_weights:
        return None
    corine = config.data_sources.corine
    if corine is None:
        raise ConfigurationError(
            "forest.fire_prone_weights için data_sources.corine ayarı gerekir (D-100)."
        )
    return LandCoverWeights(
        tiles=[catalog.absolute_path(t) for t in archive_inputs.corine_tiles(catalog)],
        class_weights=forest.fire_prone_weights,
        missing_weight=forest.missing_land_cover_weight,
        pixels_per_degree=corine.pixels_per_degree,
        tile_degrees=corine.tile_degrees,
    )

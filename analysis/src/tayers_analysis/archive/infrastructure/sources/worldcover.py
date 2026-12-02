"""ESA WorldCover 2021 (10 m) arazi örtüsü karoları (CC BY 4.0).

Karolar 3°×3°'dir ve güneybatı köşeleriyle adlandırılır (ör. ``N36E027``). Çalışma alanıyla
kesişen karolar indirilir; tamamı deniz olan karo yayımlanmamış olabilir ("eksik" sayılır).
"""

from collections.abc import Sequence

from tayers_analysis.archive.application.ports import FileDownloader
from tayers_analysis.archive.domain.archive import PlannedFile
from tayers_analysis.archive.infrastructure.sources.base import DownloadingSource, tile_label
from tayers_analysis.shared.application.config import WorldCoverConfig
from tayers_analysis.shared.domain.geo import BoundingBox


class WorldCoverSource(DownloadingSource):
    """Orman (10) ve çalı-maki (20) sınıfları buradan okunur (Şartname Bölüm 7.3)."""

    source_id = "worldcover"
    license = "CC BY 4.0"
    description = "ESA WorldCover 2021 arazi örtüsü (10 m)"

    def __init__(
        self, config: WorldCoverConfig, area: BoundingBox, downloader: FileDownloader
    ) -> None:
        super().__init__(downloader)
        self._config = config
        self._area = area

    def plan(self) -> Sequence[PlannedFile]:
        """Çalışma alanıyla kesişen karolar."""
        base = self._config.base_url.rstrip("/")
        planned = []
        for lat, lon in self._area.grid_cells(self._config.tile_degrees):
            name = self._config.file_template.format(
                tile=tile_label(lat, lon, lat_digits=2, lon_digits=3)
            )
            # v200 (2021) yayımlandıktan sonra değişmez; tamamı deniz olan karo yayımlanmaz.
            planned.append(
                PlannedFile(file_name=name, locator=f"{base}/{name}", optional=True, immutable=True)
            )
        return planned

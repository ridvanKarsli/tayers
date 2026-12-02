"""CORINE Land Cover 2018 (100 m) karoları (© Avrupa Birliği, Copernicus Arazi İzleme Hizmeti).

EEA'nın ArcGIS görüntü servisi ham sınıf kodlarını (111–999) verir. Türkiye kutusu derece derece
istenir (``exportImage``, en yakın komşu örnekleme, EPSG:4326); dosya adı karonun güneybatı
köşesidir (ör. ``CLC2018_N41E040.tif``). Karonun yeri addan okunur; dosyanın coğrafi etiketine
güvenilmez. Tamamı deniz ya da kapsam dışı olan karo da iner (değerleri veri yok olur).
"""

from collections.abc import Sequence
from urllib.parse import urlencode

from tayers_analysis.archive.application.ports import FileDownloader
from tayers_analysis.archive.domain.archive import PlannedFile
from tayers_analysis.archive.infrastructure.sources.base import DownloadingSource, tile_label
from tayers_analysis.shared.application.config import CorineConfig

FILE_PREFIX = "CLC2018_"


class CorineSource(DownloadingSource):
    """Bitki örtüsünün türü buradan okunur: yangına yatkın orman ve maki ile bahçe ayrılır."""

    source_id = "corine"
    license = "Copernicus (© Avrupa Birliği, EEA)"
    description = "CORINE Land Cover 2018 arazi örtüsü (100 m)"

    def __init__(self, config: CorineConfig, downloader: FileDownloader) -> None:
        super().__init__(downloader)
        self._config = config

    def plan(self) -> Sequence[PlannedFile]:
        """Kutuyla kesişen karolar."""
        step = self._config.tile_degrees
        size = step * self._config.pixels_per_degree
        base = self._config.image_service_url.rstrip("/")
        planned = []
        for lat, lon in self._config.bbox.to_domain().grid_cells(step):
            query = urlencode(
                {
                    "bbox": f"{lon},{lat},{lon + step},{lat + step}",
                    "bboxSR": 4326,
                    "imageSR": 4326,
                    "size": f"{size},{size}",
                    "format": "tiff",
                    "pixelType": "S16",
                    "interpolation": "RSP_NearestNeighbor",
                    "compression": "LZW",
                    "f": "image",
                }
            )
            name = f"{FILE_PREFIX}{tile_label(lat, lon, lat_digits=2, lon_digits=3)}.tif"
            # 2018 envanteri yayımlandıktan sonra değişmez.
            planned.append(
                PlannedFile(file_name=name, locator=f"{base}/exportImage?{query}", immutable=True)
            )
        return planned

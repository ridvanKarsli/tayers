"""Copernicus DEM yükseklik karoları (1°×1°).

Şartname Bölüm 5: bazı GLO-30 karoları kamuya açık değildir; eksikse GLO-90 kullanılır.
Hangi çözünürlüğün kullanıldığı dosya adından okunur (``COG_10`` = 30 m, ``COG_30`` = 90 m).
Hiçbiri yoksa (tamamı deniz) karo "eksik" olarak raporlanır.
"""

from collections.abc import Sequence

from tayers_analysis.archive.application.ports import FileDownloader, RemoteProbe
from tayers_analysis.archive.domain.archive import PlannedFile
from tayers_analysis.archive.infrastructure.sources.base import DownloadingSource, tile_label
from tayers_analysis.shared.application.config import CopernicusDemConfig
from tayers_analysis.shared.domain.geo import BoundingBox

_GLO30_CODE = "10"  # Ark-saniye cinsinden örnekleme: 1" ≈ 30 m


_GLO90_CODE = "30"  # 3" ≈ 90 m


class CopernicusDemSource(DownloadingSource):
    """Eğim ve yükseklik için sayısal yükseklik modeli."""

    source_id = "copernicus_dem"
    license = "Copernicus DEM lisansı"
    description = "Copernicus DEM yükseklik (GLO-30, eksikse GLO-90)"

    def __init__(
        self,
        config: CopernicusDemConfig,
        area: BoundingBox,
        probe: RemoteProbe,
        downloader: FileDownloader,
    ) -> None:
        super().__init__(downloader)
        self._config = config
        self._area = area
        self._probe = probe

    def plan(self) -> Sequence[PlannedFile]:
        """Her karo için tercih edilen çözünürlük (varsayılan GLO-30), yoksa öteki seçilir."""
        planned = []
        for lat, lon in self._area.grid_cells(1):
            tile = tile_label(lat, lon, lat_digits=2, lon_digits=3, suffix="_00")
            glo30 = _tile_url(self._config.glo30_base_url, _GLO30_CODE, tile)
            glo90 = _tile_url(self._config.glo90_base_url, _GLO90_CODE, tile)
            # İkisi de yoksa tercih edilen planlanır; isteğe bağlı olduğundan "eksik" raporlanır.
            first, second = (glo90, glo30) if self._config.prefer_glo90 else (glo30, glo90)
            chosen = (
                second if not self._probe.exists(first) and self._probe.exists(second) else first
            )
            planned.append(
                PlannedFile(
                    file_name=chosen.rsplit("/", 1)[-1],
                    locator=chosen,
                    optional=True,
                    immutable=True,  # Yayımlanmış DEM karoları değişmez.
                )
            )
        return planned


def _tile_url(base_url: str, resolution_code: str, tile: str) -> str:
    name = f"Copernicus_DSM_COG_{resolution_code}_{tile}_DEM"
    return f"{base_url.rstrip('/')}/{name}/{name}.tif"

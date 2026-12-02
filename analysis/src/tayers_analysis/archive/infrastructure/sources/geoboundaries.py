"""İl ve ilçe sınırları (geoBoundaries gbOpen, CC BY 4.0).

Her seviye için API'nin meta verisi okunur; GeoJSON adresi ``gjDownloadURL`` alanından alınır.
"""

from collections.abc import Mapping, Sequence

from tayers_analysis.archive.application.ports import FileDownloader, RemoteReader
from tayers_analysis.archive.domain.archive import PlannedFile
from tayers_analysis.archive.infrastructure.sources.base import DownloadingSource
from tayers_analysis.shared.application.config import GeoBoundariesConfig
from tayers_analysis.shared.application.errors import DownloadError


class GeoBoundariesSource(DownloadingSource):
    """ADM1 (il) ve ADM2 (ilçe) sınırları, GeoJSON."""

    source_id = "geoboundaries"
    license = "CC BY 4.0"
    description = "geoBoundaries il ve ilçe sınırları"

    def __init__(
        self, config: GeoBoundariesConfig, reader: RemoteReader, downloader: FileDownloader
    ) -> None:
        super().__init__(downloader)
        self._config = config
        self._reader = reader

    def plan(self) -> Sequence[PlannedFile]:
        """Her seviye için güncel GeoJSON adresini API'den alır."""
        return [
            PlannedFile(
                file_name=f"geoBoundaries-{self._config.iso3}-{level}.geojson",
                locator=self._geojson_url(level),
            )
            for level in self._config.levels
        ]

    def _geojson_url(self, level: str) -> str:
        api = self._config.api_url.rstrip("/")
        metadata = self._reader.get_json(f"{api}/{self._config.iso3}/{level}/")
        record = metadata[0] if isinstance(metadata, list) and metadata else metadata
        url = record.get("gjDownloadURL") if isinstance(record, Mapping) else None
        if not isinstance(url, str) or not url.startswith("https://"):
            raise DownloadError(
                f"geoBoundaries {self._config.iso3}/{level} için GeoJSON adresi yok."
            )
        return url

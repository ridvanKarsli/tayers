"""OpenStreetMap Türkiye dosyası (Geofabrik).

İndirme adresi kodda sabit değildir: Geofabrik'in resmî kataloğundan (``index-v1.json``)
bölge kimliğiyle çözülür. Dosya, Geofabrik'in yayımladığı MD5 özetiyle hedef adına
taşınmadan ÖNCE doğrulanır; bozuk ya da yarım dosya asla arşive girmez.
"""

import hashlib
from collections.abc import Mapping, Sequence
from pathlib import Path

from tayers_analysis.archive.application.ports import FileDownloader, FileVerifier, RemoteReader
from tayers_analysis.archive.domain.archive import PlannedFile
from tayers_analysis.archive.infrastructure.sources.base import DownloadingSource
from tayers_analysis.shared.application.config import OsmSourceConfig
from tayers_analysis.shared.application.errors import DownloadError, IntegrityError


class GeofabrikOsmSource(DownloadingSource):
    """Yollar, yerleşim noktaları, binalar ve tesisler (tek ``.osm.pbf`` dosyası)."""

    source_id = "osm"
    license = "ODbL 1.0"
    description = "OpenStreetMap Türkiye (Geofabrik): yollar, yerleşimler, binalar"

    def __init__(
        self, config: OsmSourceConfig, reader: RemoteReader, downloader: FileDownloader
    ) -> None:
        super().__init__(downloader)
        self._config = config
        self._reader = reader

    def plan(self) -> Sequence[PlannedFile]:
        """Katalogdan güncel ``.osm.pbf`` adresini bulur (dosya her gün güncellenir)."""
        url = find_pbf_url(self._reader.get_json(self._config.index_url), self._config.region_id)
        return [PlannedFile(file_name=url.rsplit("/", 1)[-1], locator=url)]

    def _verifier(self, planned: PlannedFile) -> FileVerifier:
        expected = self._reader.get_text(f"{planned.locator}.md5").split()[0].lower()

        def verify(downloaded: Path) -> None:
            actual = _md5(downloaded)
            if actual != expected:
                raise IntegrityError(
                    f"{planned.file_name} bozuk indi (MD5 {actual} ≠ {expected}); yeniden deneyin."
                )

        return verify


def find_pbf_url(index: object, region_id: str) -> str:
    """Geofabrik kataloğunda (GeoJSON) bölgenin ``.osm.pbf`` adresini bulur."""
    features = index.get("features") if isinstance(index, Mapping) else None
    if not isinstance(features, list):
        raise DownloadError("Geofabrik kataloğu beklenen biçimde değil (features yok).")
    for feature in features:
        properties = feature.get("properties", {}) if isinstance(feature, Mapping) else {}
        if properties.get("id") == region_id:
            urls = properties.get("urls", {})
            pbf = urls.get("pbf") if isinstance(urls, Mapping) else None
            if isinstance(pbf, str) and pbf.startswith("https://"):
                return pbf
            raise DownloadError(f"Geofabrik kataloğunda '{region_id}' için pbf adresi yok.")
    raise DownloadError(f"Geofabrik kataloğunda '{region_id}' bölgesi bulunamadı.")


def _md5(path: Path) -> str:
    digest = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()

"""``ArchiveCatalog`` portu: arşiv kayıtlarını (veritabanı) diskteki dosyalarla birleştirir."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from tayers_analysis.archive.application.catalog import ArchivedFile
from tayers_analysis.shared.application.errors import ConfigurationError


class _LatestFiles(Protocol):
    def latest_files(self, source: str) -> Sequence[ArchivedFile]: ...


class LocalArchiveCatalog:
    """Kayıtları ``data_versions`` tablosundan, dosyaları veri klasöründen okur."""

    def __init__(self, registry: _LatestFiles, data_dir: Path) -> None:
        self._registry = registry
        self._data_dir = data_dir.resolve()

    def latest_files(self, source: str) -> Sequence[ArchivedFile]:
        """Kaynağın her dosya adı için son sürüm."""
        return self._registry.latest_files(source)

    def absolute_path(self, archived: ArchivedFile) -> Path:
        """Dosyanın diskteki yolu; kayıt var ama dosya yoksa açıklayıcı hata."""
        path = (self._data_dir / archived.file_path).resolve()
        if not path.is_relative_to(self._data_dir):
            raise ConfigurationError(f"Arşiv yolu veri klasörünün dışında: {archived.file_path}")
        if not path.is_file():
            raise ConfigurationError(
                f"Arşivde kayıtlı dosya diskte yok: {archived.file_path}. "
                f"Yeniden indirin: tayers fetch {archived.source}"
            )
        return path

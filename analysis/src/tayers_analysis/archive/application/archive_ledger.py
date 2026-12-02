"""Arşive giren dosyaların defteri: özet hesaplama, kopya ayıklama ve kayıt.

İndirilen ve elle içe aktarılan dosyalar aynı kurallarla kaydedilir; kural tek yerde durur.
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from tayers_analysis.archive.application.ports import ArchiveRegistry, ArchiveStorage
from tayers_analysis.archive.domain.archive import ArchiveEntry


@dataclass(frozen=True, slots=True)
class Registration:
    """Kayıt sonucu: ya yeni bir kayıt ya da içeriği zaten arşivde olan dosyanın yolu."""

    entry: ArchiveEntry | None = None
    duplicate_of: str | None = None


class ArchiveLedger:
    """Arşivdeki bir dosyayı kaydeder; aynı içerik başka yerde varsa yeni kopyayı siler."""

    def __init__(self, storage: ArchiveStorage, registry: ArchiveRegistry) -> None:
        self._storage = storage
        self._registry = registry

    def previously_archived(self, source_id: str, file_name: str) -> str | None:
        """Bu adla daha önce arşivlenmiş dosyanın yolu (değişmeyen dosyaları atlamak için)."""
        return self._registry.find_latest_path_by_name(source_id, file_name)

    def register(self, source_id: str, license: str, path: Path, at: datetime) -> Registration:
        """Dosyayı ``data_versions`` defterine işler."""
        checksum = self._storage.checksum(path)
        relative = self._storage.relative(path)
        existing = self._registry.find_path_by_checksum(source_id, checksum)
        if existing is None:
            entry = ArchiveEntry(
                source=source_id,
                file_path=relative,
                downloaded_at=at,
                checksum=checksum,
                license=license,
            )
            if self._registry.record(entry):
                return Registration(entry=entry)
            # Eşzamanlı başka bir çalıştırma aynı içeriği bizden önce kaydetti.
            existing = self._registry.find_path_by_checksum(source_id, checksum)

        if existing is not None and existing != str(relative):
            self._storage.discard(path)
        return Registration(duplicate_of=existing or str(relative))

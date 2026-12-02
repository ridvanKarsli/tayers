"""Kullanım senaryosu: bir veri kaynağını yerel arşive al (Şartname Bölüm 11).

Kurallar:

1. Her dosya ``data/raw/{kaynak}/{gün}/`` altına değiştirilmeden yazılır.
2. Aynı gün yeniden çalıştırılırsa tamamlanmış dosya yeniden indirilmez (kaldığı yerden devam).
3. İçeriği değişmeyen (``immutable``) bir dosya daha önce arşivlendiyse hiç indirilmez.
4. İçeriği zaten arşivde olan dosya ikinci kez saklanmaz (bkz. :class:`ArchiveLedger`).
5. Her yeni dosya ``data_versions`` tablosuna kaynak, yol, zaman, SHA-256 ve lisansla kaydedilir.
6. Bir dosya alınamazsa kaynağın diğer dosyalarıyla devam edilir; hata raporda yer alır.
   Sunucuda olmayan isteğe bağlı dosya (ör. tamamı deniz olan DEM karosu) "eksik" sayılır.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from tayers_analysis.archive.application.archive_ledger import ArchiveLedger
from tayers_analysis.archive.application.ports import ArchiveStorage, DataSource
from tayers_analysis.archive.domain.archive import ArchiveEntry, ArchiveReport, PlannedFile
from tayers_analysis.shared.application.errors import DownloadError, RemoteFileNotFoundError
from tayers_analysis.shared.application.ports import Clock


@dataclass
class _ReportBuilder:
    source: str
    archived: list[ArchiveEntry] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)

    def build(self) -> ArchiveReport:
        return ArchiveReport(
            source=self.source,
            archived=tuple(self.archived),
            duplicates=tuple(self.duplicates),
            missing=tuple(self.missing),
            failures=tuple(self.failures),
        )


class ArchiveDataSource:
    """Bir :class:`DataSource` kaynağının planladığı tüm dosyaları arşive alır."""

    def __init__(
        self,
        storage: ArchiveStorage,
        ledger: ArchiveLedger,
        clock: Clock,
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        self._storage = storage
        self._ledger = ledger
        self._clock = clock
        self._progress = progress

    def execute(self, source: DataSource) -> ArchiveReport:
        """Kaynağı arşivler ve ne olduğunu raporlar."""
        started_at = self._clock.now()
        self._storage.remove_stale_partials(source.source_id, started_at.date())
        report = _ReportBuilder(source.source_id)
        for planned in source.plan():
            self._archive_one(source, planned, started_at, report)
        return report.build()

    def _archive_one(
        self, source: DataSource, planned: PlannedFile, at: datetime, report: _ReportBuilder
    ) -> None:
        if planned.immutable:
            previous = self._ledger.previously_archived(source.source_id, planned.file_name)
            if previous is not None:
                report.duplicates.append(previous)
                return

        path = self._storage.destination(source.source_id, at.date(), planned.file_name)
        if not self._storage.exists(path):
            self._progress(f"{planned.file_name} indiriliyor")
        try:
            self._fetch_if_needed(source, planned, path)
        except RemoteFileNotFoundError as error:
            if planned.optional:
                report.missing.append(planned.file_name)
            else:
                report.failures.append(f"{planned.file_name}: {error}")
            return
        except DownloadError as error:
            report.failures.append(f"{planned.file_name}: {error}")
            return

        registration = self._ledger.register(source.source_id, source.license, path, at)
        if registration.entry is not None:
            report.archived.append(registration.entry)
        elif registration.duplicate_of is not None:
            report.duplicates.append(registration.duplicate_of)

    def _fetch_if_needed(self, source: DataSource, planned: PlannedFile, path: Path) -> None:
        if not self._storage.exists(path):
            source.fetch(planned, path)

"""Kullanım senaryosu: arşivdeki ham dosyaları kaynak tablolarına yüklemek (D-080).

Her kaynak tablosu, hangi dosyalardan yüklendiğini SHA-256 özetleriyle ``source_loads``'a yazar.
Arşivdeki en son dosyalar zaten yüklüyse kaynak atlanır; değiştiyse (yeni TÜİK yılı, yeniden
indirilmiş sınırlar) tablo tek işlemde yenilenir. Eşleştirme ve hesap komutları başlamadan
``ensure_current`` ile bunu kendiliğinden yapar; elle adım unutulamaz.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from tayers_analysis.archive.application import inputs as archive_inputs
from tayers_analysis.archive.application.catalog import ArchiveCatalog, ArchivedFile
from tayers_analysis.shared.application.errors import ConfigurationError
from tayers_analysis.shared.application.ports import JobLog
from tayers_analysis.sources.application.ports import (
    BoundaryFileReader,
    HouseholdFileReader,
    LoadOutcome,
    LoadReport,
    SourceLoad,
    SourceTable,
    SourceTables,
    TuikFileReader,
)
from tayers_analysis.sources.domain.households import HouseholdSize
from tayers_analysis.sources.domain.naming import BoundaryNaming
from tayers_analysis.sources.domain.tuik import RegisteredSettlement

JOB_NAME = "load-sources"


class LoadSources:
    """Sınır ve TÜİK kaynak tablolarını arşivle eşitler."""

    def __init__(  # noqa: PLR0913 - her biri ayrı bir port
        self,
        *,
        catalog: ArchiveCatalog,
        boundaries: BoundaryFileReader,
        tuik: TuikFileReader,
        households: HouseholdFileReader,
        tables: SourceTables,
        job_log: JobLog,
        naming: BoundaryNaming,
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        self._catalog = catalog
        self._boundaries = boundaries
        self._tuik = tuik
        self._households = households
        self._tables = tables
        self._job_log = job_log
        self._naming = naming
        self._progress = progress

    def execute(self, *, force: bool = False) -> LoadReport:
        """Bütün kaynakları eşitler; ``force`` güncel olanları da yeniden yükler."""
        job_id = self._job_log.start(JOB_NAME)
        try:
            households = self._load_households(force)
            loads = (
                self._load_boundaries(force),
                self._load_tuik(force),
                *((households,) if households.files else ()),
            )
            unmatched = tuple(self._tables.unmatched_districts())
        except Exception as error:  # İş kaydı her durumda kapanır; hata aynen yükselir.
            self._job_log.fail(job_id, str(error) or type(error).__name__)
            raise
        self._job_log.succeed(job_id, sum(load.rows or 0 for load in loads))
        return LoadReport(loads, unmatched)

    def ensure_current(self) -> None:
        """Arşivde yüklenmemiş dosya varsa yükler (``SourceGuard`` portu)."""
        report = self.execute()
        for load in report.loads:
            if load.outcome is LoadOutcome.LOADED:
                self._progress(f"Kaynak tablosu yenilendi: {_LABELS[load.source]} ({load.rows})")
        if report.unmatched_districts:
            self._progress(unmatched_message(report.unmatched_districts))

    def _load_boundaries(self, force: bool) -> SourceLoad:
        adm1, adm2 = archive_inputs.boundary_files(self._catalog)
        checksums = tuple(sorted((*_checksums((adm1, adm2)), self._naming.fingerprint())))
        if not force and self._tables.loaded_checksums(SourceTable.BOUNDARIES) == checksums:
            return SourceLoad(SourceTable.BOUNDARIES, LoadOutcome.CURRENT, None, 2)
        self._progress("İl ve ilçe sınırları veritabanına yükleniyor")
        try:
            records = self._naming.canonical(
                self._boundaries.read_all(
                    self._catalog.absolute_path(adm1), self._catalog.absolute_path(adm2)
                )
            )
        except ValueError as error:
            raise ConfigurationError(str(error)) from error
        rows = self._tables.replace_boundaries(records, checksums)
        return SourceLoad(SourceTable.BOUNDARIES, LoadOutcome.LOADED, rows, 2)

    def _load_tuik(self, force: bool) -> SourceLoad:
        files = archive_inputs.tuik_files(self._catalog)
        checksums = _checksums(files)
        if not force and self._tables.loaded_checksums(SourceTable.TUIK) == checksums:
            return SourceLoad(SourceTable.TUIK, LoadOutcome.CURRENT, None, len(files))
        self._progress(f"TÜİK kayıtları veritabanına yükleniyor ({len(files)} dosya)")
        records = self._merged(files)
        if not records:
            raise ConfigurationError("TÜİK dosyalarında okunabilir kayıt yok.")
        rows = self._tables.replace_tuik(records, checksums)
        return SourceLoad(SourceTable.TUIK, LoadOutcome.LOADED, rows, len(files))

    def _load_households(self, force: bool) -> SourceLoad:
        """Hanehalkı tablosu isteğe bağlıdır: hiç dosya yoksa atlanır (D-091)."""
        files = archive_inputs.household_files(self._catalog)
        checksums = _checksums(files)
        if not files or (
            not force and self._tables.loaded_checksums(SourceTable.HOUSEHOLDS) == checksums
        ):
            return SourceLoad(SourceTable.HOUSEHOLDS, LoadOutcome.CURRENT, None, len(files))
        self._progress(f"Hanehalkı büyüklükleri veritabanına yükleniyor ({len(files)} dosya)")
        merged: dict[tuple[int, str], HouseholdSize] = {}
        for archived in files:  # Arşivlenme sırasıyla: sonraki dosya öncekini geçersiz kılar.
            for size in self._households.read(self._catalog.absolute_path(archived)):
                merged[(size.year, size.province)] = size
        rows = self._tables.replace_households(
            sorted(merged.values(), key=lambda s: (s.year, s.province)), checksums
        )
        return SourceLoad(SourceTable.HOUSEHOLDS, LoadOutcome.LOADED, rows, len(files))

    def _merged(self, files: Sequence[ArchivedFile]) -> list[RegisteredSettlement]:
        """Bütün dosyaların kayıtları birleştirilir.

        Aynı yıl, tür ve kod birden çok dosyada varsa en son arşivlenen geçerlidir (aynı gün
        düzeltilip yeniden içe aktarılan ``ad-2.xls`` gibi). Köy ve mahalle kodları ayrı
        numaralandığından tür anahtara dahildir (D-082).
        """
        merged: dict[tuple[int, str], RegisteredSettlement] = {}
        for archived in files:  # Arşivlenme sırasıyla.
            for record in self._tuik.read(self._catalog.absolute_path(archived)):
                merged[(record.year, record.key)] = record  # Tür + kod (D-082).
        return sorted(merged.values(), key=lambda r: (r.year, r.kind.value, r.tuik_code))


_LABELS = {
    SourceTable.BOUNDARIES: "il ve ilçe sınırları",
    SourceTable.TUIK: "TÜİK kayıtları",
    SourceTable.HOUSEHOLDS: "hanehalkı büyüklükleri",
}


_SHOWN_UNMATCHED = 10


def unmatched_message(unmatched: tuple[tuple[str, str], ...]) -> str:
    """Kalan ad uyumsuzlukları için uyarı (bu illerin eşleştirmesi ilçe hatası verir)."""
    shown = ", ".join(f"{p}/{d}" for p, d in unmatched[:_SHOWN_UNMATCHED])
    more = (
        f" ve {len(unmatched) - _SHOWN_UNMATCHED} tane daha"
        if len(unmatched) > _SHOWN_UNMATCHED
        else ""
    )
    return (
        f"UYARI: {len(unmatched)} TÜİK ilçesi sınır tablosunda yok: {shown}{more}. "
        "config.yaml → data_sources.geoboundaries.district_aliases'a ekleyin."
    )


def _checksums(files: Sequence[ArchivedFile]) -> tuple[str, ...]:
    return tuple(sorted(f.checksum for f in files))

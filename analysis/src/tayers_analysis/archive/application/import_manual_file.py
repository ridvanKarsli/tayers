"""Kullanım senaryosu: elle indirilen bir dosyayı arşive al.

Bazı kaynaklar programla indirilemez (Şartname Bölüm 5): TÜİK ADNKS sonuçları web
sorgusundan, EFFIS tarihsel yanmış alan sınırları talep formuyla alınır. Geliştirici dosyayı
indirir; bu senaryo onu diğer kaynaklarla aynı kurallarla arşive koyar ve kaydeder.
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from tayers_analysis.archive.application.archive_ledger import ArchiveLedger
from tayers_analysis.archive.application.ports import ArchiveStorage
from tayers_analysis.archive.domain.archive import ArchiveReport
from tayers_analysis.shared.application.errors import ConfigurationError, UnknownDataSourceError
from tayers_analysis.shared.application.ports import Clock


@dataclass(frozen=True, slots=True)
class ManualSource:
    """Elle indirilen bir kaynağın tanımı."""

    source_id: str
    license: str
    description: str
    allowed_suffixes: frozenset[str]
    instructions: str


MANUAL_SOURCES: tuple[ManualSource, ...] = (
    ManualSource(
        source_id="tuik",
        license="TÜİK kamu verisi",
        description="TÜİK ADNKS köy ve mahalle nüfusları",
        # Eşleştirme MEDAS'ın .xls çıktısını okur (DECISIONS D-033).
        allowed_suffixes=frozenset({".xls"}),
        instructions=(
            "biruni.tuik.gov.tr/medas → Konu: Adrese Dayalı Nüfus Kayıt Sistemi Sonuçları → "
            "Ölçüm: Belediye, köy ve mahalle nüfusları (kırılım: Cinsiyet) → Zaman: en son yıl → "
            "Düzey: önce Köy, sonra Mahalle (tümü) → Rapor: Excel. İki .xls dosyasını da "
            "içe aktarın."
        ),
    ),
    ManualSource(
        source_id="tuik_hanehalki",
        license="TÜİK kamu verisi",
        description="TÜİK il başına ortalama hanehalkı büyüklüğü",
        allowed_suffixes=frozenset({".xlsx"}),
        instructions=(
            "veriportali.tuik.gov.tr → arama: 'İllere Göre Ortalama Hanehalkı Büyüklüğü' "
            "(DF_ADNKS_T25) → bütün yıllar ve iller → Excel. Dosyayı "
            "analysis/data/inbox/hanehalki/ klasörüne bırakın (D-091)."
        ),
    ),
    ManualSource(
        source_id="effis",
        license="CC BY 4.0",
        description="EFFIS yanmış alan sınırları",
        allowed_suffixes=frozenset({".zip", ".gpkg", ".geojson", ".shp"}),
        instructions=(
            "EFFIS veri indirme sayfasından 'Burnt areas' katmanını indirin; ham tarihsel "
            "sınırlar için EFFIS talep formunu kullanın."
        ),
    ),
)


def find_manual_source(source_id: str) -> ManualSource:
    """Kimliğe göre elle içe aktarılan kaynağı bulur."""
    for manual in MANUAL_SOURCES:
        if manual.source_id == source_id:
            return manual
    known = ", ".join(manual.source_id for manual in MANUAL_SOURCES)
    raise UnknownDataSourceError(
        f"Elle içe aktarılan kaynak '{source_id}' yok. Bilinenler: {known}"
    )


class ImportManualFile:
    """Yerel bir dosyayı doğrulayıp arşive kopyalar ve kaydeder."""

    def __init__(self, storage: ArchiveStorage, ledger: ArchiveLedger, clock: Clock) -> None:
        self._storage = storage
        self._ledger = ledger
        self._clock = clock

    def execute(self, manual: ManualSource, file: Path) -> ArchiveReport:
        """Dosyayı içe aktarır. Aynı içerik zaten arşivdeyse yeniden saklamaz."""
        _require_valid_file(manual, file)
        started_at = self._clock.now()
        path = self._free_destination(manual.source_id, started_at, file)
        if not self._storage.exists(path):
            self._storage.copy_into(file, path)

        registration = self._ledger.register(manual.source_id, manual.license, path, started_at)
        if registration.entry is not None:
            return ArchiveReport(source=manual.source_id, archived=(registration.entry,))
        duplicates = (registration.duplicate_of,) if registration.duplicate_of else ()
        return ArchiveReport(source=manual.source_id, duplicates=duplicates)

    def _free_destination(self, source_id: str, at: datetime, file: Path) -> Path:
        """Aynı gün aynı adla FARKLI içerik içe aktarılırsa ``ad-2.uzantı`` gibi yeni ad seçer.

        Aynı içerik zaten o adla duruyorsa o yol döner (kopya olarak raporlanır).
        """
        upload_checksum = self._storage.checksum(file)
        for attempt in range(1, _MAX_SAME_DAY_VERSIONS + 1):
            name = file.name if attempt == 1 else f"{file.stem}-{attempt}{file.suffix}"
            path = self._storage.destination(source_id, at.date(), name)
            if not self._storage.exists(path) or self._storage.checksum(path) == upload_checksum:
                return path
        raise ConfigurationError(
            f"{file.name}: aynı gün {_MAX_SAME_DAY_VERSIONS} farklı sürüm içe aktarıldı; "
            "yarın yeniden deneyin ya da dosya adını değiştirin."
        )


_MAX_SAME_DAY_VERSIONS = 99


def _require_valid_file(manual: ManualSource, file: Path) -> None:
    if not file.is_file():
        raise ConfigurationError(f"Dosya bulunamadı: {file}")
    if file.suffix.lower() not in manual.allowed_suffixes:
        allowed = ", ".join(sorted(manual.allowed_suffixes))
        raise ConfigurationError(
            f"{manual.description} için desteklenen biçimler: {allowed} (verilen: {file.name})"
        )

"""Kullanım senaryosu: arşivdeki FIRMS dosyalarını ``historical_fires`` tablosuna yüklemek.

Kurallar (D-050, D-083):

1. Standart (SP) ürünlerden yalnızca bitki örtüsü yangınları (``type = 0``) yazılır; bitki örtüsü
   dışı sınıflanan noktalar (sanayi, volkan, deniz) sabit kaynak maskesine alınır.
2. Hızlı (NRT) üründen yalnızca eşi olan SP ürününün bittiği günden SONRAKİ tespitler yazılır: aynı
   gün iki üründen sayılmaz. SP ilerledikçe NRT'nin payı kendiliğinden küçülür.
3. NRT'de sanayi ayrımı yoktur; sabit kaynak maskesine yakın NRT tespitleri yazılmaz.
4. Tablo hangi arşiv dosyalarından ve ayarlardan yüklendiğini kaydeder; değişiklik yoksa yeniden
   yüklenmez. Her ürün tek işlemde yenilenir.
5. Kalite kapısı açıksa (otomatik güncelleme) bir SP ürününün tespit sayısı belirlenen paydan
   fazla düşerse o ürün yazılmaz, eski kayıtlar kalır (eksik indirmeye karşı).
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date

from tayers_analysis.archive.application import inputs as archive_inputs
from tayers_analysis.archive.application.catalog import ArchiveCatalog, ArchivedFile, files_version
from tayers_analysis.archive.domain.firms import FirmsAvailability
from tayers_analysis.fire.application.ports import (
    FireDetection,
    FireHistoryStore,
    FireImportSummary,
    FirmsFileReader,
)
from tayers_analysis.fire.domain.static_sources import StaticSourceMask
from tayers_analysis.shared.application.config import FireHistory, FirmsConfig, PublishGate
from tayers_analysis.shared.application.errors import ConfigurationError, PublishHeldError
from tayers_analysis.shared.application.ports import JobLog

JOB_NAME = "import-fires"


@dataclass(frozen=True, slots=True)
class _Plan:
    files: dict[str, tuple[tuple[str, ArchivedFile], ...]]
    availability: FirmsAvailability | None
    version: str


class ImportFireHistory:
    """FIRMS arşivini veritabanına yükler."""

    def __init__(  # noqa: PLR0913 - her biri ayrı bir port ya da ayar
        self,
        *,
        catalog: ArchiveCatalog,
        reader: FirmsFileReader,
        store: FireHistoryStore,
        job_log: JobLog,
        firms: FirmsConfig,
        history: FireHistory,
        gate: PublishGate,
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        self._catalog = catalog
        self._reader = reader
        self._store = store
        self._job_log = job_log
        self._firms = firms
        self._history = history
        self._gate = gate
        self._progress = progress

    def is_current(self) -> bool:
        """Tablo arşivdeki dosyalarla ve ayarlarla aynı mı."""
        return self._store.loaded_version() == self._plan().version

    def data_end(self) -> date | None:
        """Sayıma giren verinin FIRMS'te bulunan son günü (bayatlık kontrolü için).

        Her sayılan SP ürünü için eşi NRT varsa onun, yoksa SP'nin son günü; en eskisi döner.
        Veri kapsamı dosyası yoksa ``None``.
        """
        availability = self._plan().availability
        if availability is None:
            return None
        ends = []
        for product in self._active(availability):
            nrt = self._firms.near_real_time_of(product)
            covered = availability.of(nrt) if nrt else None
            covered = covered or availability.of(product)
            if covered is not None:
                ends.append(covered.last)
        return min(ends) if ends else None

    def coverage_gaps(self) -> list[str]:
        """SP'nin bittiği gün ile NRT'nin başladığı gün arasındaki, hiçbir üründe olmayan günler.

        FIRMS NRT'yi yalnızca ~2 ay tutar; SP bundan fazla gecikirse aradaki günler sayılamaz.
        """
        availability = self._plan().availability
        if availability is None:
            return []
        gaps = []
        for product in self._active(availability):
            nrt = self._firms.near_real_time_of(product)
            standard = availability.of(product)
            fast = availability.of(nrt) if nrt else None
            if standard is None or fast is None:
                continue
            missing = (fast.first - standard.last).days - 1
            if missing > 0:
                gaps.append(
                    f"{product} {standard.last.isoformat()} gününde bitiyor, {nrt} "
                    f"{fast.first.isoformat()} gününde başlıyor: {missing} gün sayılamıyor"
                )
        return gaps

    def _active(self, availability: FirmsAvailability) -> list[str]:
        """Serinin bugünü sayan ürünü (FIRMS'in listelediği son ürün).

        Eski uydu durunca bayatlık uyarısı vermez (D-088).
        """
        listed = [p for p in self._history.firms_products if availability.of(p) is not None]
        return listed[-1:]

    def execute(self, *, force: bool = False, gated: bool = False) -> FireImportSummary:
        """Değişiklik varsa (ya da ``force``) yükler; hata olursa iş kaydı ``failed`` kapanır."""
        plan = self._plan()
        if not force and self._store.loaded_version() == plan.version:
            return FireImportSummary(False, {}, {}, {}, {})
        job_id = self._job_log.start(JOB_NAME)
        try:
            summary = self._load(plan, gated)
        except PublishHeldError as held:
            self._job_log.hold(job_id, str(held))
            raise
        except Exception as error:
            self._job_log.fail(job_id, str(error) or type(error).__name__)
            raise
        self._job_log.succeed(job_id, sum(summary.detections.values()))
        return summary

    def _plan(self) -> _Plan:
        products = [p.id for p in self._firms.products]
        products += [p.near_real_time for p in self._firms.products if p.near_real_time]
        files = archive_inputs.firms_files(self._catalog, products, self._firms.area.label)
        availability_file = archive_inputs.firms_availability(self._catalog)
        availability = (
            None
            if availability_file is None
            else self._reader.availability(self._catalog.absolute_path(availability_file))
        )
        used = [archived for periods in files.values() for _, archived in periods]
        if availability_file is not None:
            used.append(availability_file)
        settings = (
            f"tur:{self._history.firms_vegetation_type}",
            f"sabit:{self._history.static_source_radius_m}/{self._history.static_source_min_detections}",
        )
        return _Plan(files, availability, files_version(used, *settings))

    def _load(self, plan: _Plan, gated: bool) -> FireImportSummary:
        mask = StaticSourceMask(
            self._history.static_source_radius_m, self._history.static_source_min_detections
        )
        detections: dict[str, int] = {}
        periods: dict[str, tuple[str, str]] = {}
        excluded: dict[str, int] = {}
        standard_end: dict[str, date] = {}
        # SP ürünleri önce: NRT'nin maskesi onların bitki örtüsü dışı noktalarından kurulur.
        for product in self._firms.products:
            files = plan.files.get(product.id, ())
            if not files:
                continue
            self._progress(f"{product.id}: {files[0][0]} – {files[-1][0]} ({len(files)} dosya)")
            minimum = self._minimum(product.id) if gated else 0
            detections[product.id] = self._store.replace_firms(
                product.id, self._standard(files, mask), minimum
            )
            periods[product.id] = (files[0][0], files[-1][0])
        for product in self._firms.products:
            nrt = product.near_real_time
            files = plan.files.get(nrt, ()) if nrt else ()
            if not nrt or not files:
                continue
            after = self._standard_last(product.id, plan.availability)
            if after is not None:
                standard_end[product.id] = after
            dropped: Counter[str] = Counter()
            self._progress(
                f"{nrt}: {files[0][0]} – {files[-1][0]} ({len(files)} dosya; "
                f"{'SP bitişi ' + after.isoformat() + ' sonrası' if after else 'tamamı'})"
            )
            detections[nrt] = self._store.replace_firms(
                nrt, self._near_real_time(files, mask, after, dropped)
            )
            periods[nrt] = (files[0][0], files[-1][0])
            excluded[nrt] = dropped["static"]
        self._store.record_version(plan.version, sum(detections.values()))
        return FireImportSummary(True, detections, periods, excluded, standard_end)

    def _minimum(self, product: str) -> int:
        previous = self._store.count(product)
        return math.ceil(previous * (1 - self._gate.max_detection_drop_ratio))

    def _standard_last(self, product: str, availability: FirmsAvailability | None) -> date | None:
        if availability is None:
            raise ConfigurationError(
                "Arşivde FIRMS veri kapsamı dosyası yok; hızlı ürün standart arşivle "
                "birleştirilemez. Önce: tayers fetch firms"
            )
        standard = availability.of(product)
        return standard.last if standard else None

    def _standard(
        self, files: Sequence[tuple[str, ArchivedFile]], mask: StaticSourceMask
    ) -> Iterator[FireDetection]:
        vegetation = self._history.firms_vegetation_type
        for _, archived in files:
            for reading in self._reader.read(self._catalog.absolute_path(archived)):
                if reading.kind is None:
                    raise ConfigurationError(
                        f"{archived.file_name}: standart üründe 'type' sütunu yok; dosya "
                        "hızlı ürün olabilir. Önce: tayers fetch firms"
                    )
                if reading.kind == vegetation:
                    yield FireDetection(reading.day, reading.point)
                else:
                    mask.add(reading.point)

    def _near_real_time(
        self,
        files: Sequence[tuple[str, ArchivedFile]],
        mask: StaticSourceMask,
        after: date | None,
        dropped: Counter[str],
    ) -> Iterator[FireDetection]:
        vegetation = self._history.firms_vegetation_type
        for _, archived in files:
            for reading in self._reader.read(self._catalog.absolute_path(archived)):
                if after is not None and reading.day <= after:
                    continue
                not_vegetation = reading.kind is not None and reading.kind != vegetation
                if not_vegetation or mask.covers(reading.point):
                    dropped["static"] += 1
                    continue
                yield FireDetection(reading.day, reading.point)

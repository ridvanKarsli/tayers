"""Zamanlanmış iş: yangın verisini güncelle (D-083).

Durum karşılaştırmasıyla çalışır (olay beklemez): her çalışmada

1. FIRMS'ten yeni dönemler indirilir (tamamlanmış dönemler bir daha indirilmez);
2. yangın tablosu arşivle aynı değilse yeniden yüklenir;
3. sonucu bugünkü girdilerle aynı olmayan her il yeniden hesaplanır.

Bir adım yarıda kalırsa bir sonraki çalışma kaldığı yeri kendiliğinden bulur: tablo ya da il
"güncel değil" görünmeye devam eder. Otomatik yayında kalite kapısı açıktır; kapıyı geçemeyen il
yazılmaz, yayımlanmış sonucu yerinde kalır ve iş "bekletildi" olarak kaydedilir.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta

from tayers_analysis.archive.domain.archive import ArchiveReport
from tayers_analysis.automation.application.ports import (
    FireComputation,
    FireHistoryImport,
    Outcome,
    OutcomeKind,
    ProvinceCatalog,
)
from tayers_analysis.automation.application.province_stages import (
    NamedStage,
    ProvinceFailuresError,
    outcome,
    run_stages,
    stage_lines,
)
from tayers_analysis.shared.application.errors import DownloadError, PublishHeldError
from tayers_analysis.shared.domain.errors import TayersError

JOB_NAME = "fire-update"


_SHOWN_FAILURES = 3


class FireUpdate:
    """FIRMS → yangın tablosu → değişen illerin yangın riski."""

    def __init__(  # noqa: PLR0913 - her biri ayrı bir port ya da ayar
        self,
        *,
        fetch: Callable[[], ArchiveReport],
        history: FireHistoryImport,
        fire: FireComputation,
        provinces: ProvinceCatalog,
        today: Callable[[], date],
        max_data_age_days: int,
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        self._today = today
        self._max_age = timedelta(days=max_data_age_days)
        self._fetch = fetch
        self._history = history
        self._fire = fire
        self._provinces = provinces
        self._progress = progress

    def run(self, *, approve: bool) -> Outcome:
        """Bir çalışma. Hatalı il diğerlerini durdurmaz; sonunda hepsi birlikte bildirilir."""
        self._progress("FIRMS yeni veri için kontrol ediliyor")
        report = self._fetch()
        if report.failures:
            shown = "; ".join(report.failures[:_SHOWN_FAILURES])
            raise DownloadError(f"FIRMS indirilemedi ({len(report.failures)} dosya): {shown}")
        lines = [f"FIRMS: {len(report.archived)} yeni dosya arşivlendi"]

        try:
            summary = self._history.execute(gated=not approve)
        except PublishHeldError as held:
            return Outcome(OutcomeKind.HELD, 0, (*lines, f"Yangın tablosu yüklenmedi: {held}"))
        if summary.loaded:
            total = sum(summary.detections.values())
            lines.append(f"Yangın tablosu yenilendi ({total} tespit)")

        run = run_stages(
            self._provinces.computed_provinces(),
            [NamedStage("yangın riski", self._fire)],
            approve=approve,
            progress=self._progress,
        )
        lines += stage_lines(run)
        if run.failures:
            raise ProvinceFailuresError(lines)
        self._require_fresh(lines)

        items = len(report.archived) + (1 if summary.loaded else 0) + len(run.computed)
        return outcome(items, lines, held=bool(run.held))

    def _require_fresh(self, lines: list[str]) -> None:
        """Kaynak hata vermeden yeni gün eklemeyi bırakırsa (ör. uydu kapandı) sessiz kalınmaz.

        Sonuçlar yine yayımlanmıştır; iş hatalı kapanır ki ``tayers jobs`` bunu göstersin.
        """
        if gaps := self._history.coverage_gaps():
            raise StaleDataError(
                f"Yangın verisinde boşluk: {'; '.join(gaps)}. Bu çalışmada: {' | '.join(lines)}"
            )
        end = self._history.data_end()
        if end is None:
            return
        age = self._today() - end
        if age > self._max_age:
            raise StaleDataError(
                f"Yangın verisi bayat: sayılan ürünün son günü {end.isoformat()} "
                f"({age.days} gün önce; sınır {self._max_age.days}). Uydu ya da ürün durmuş "
                "olabilir; config.yaml → fire_history.firms_products gözden geçirilmeli. "
                f"Bu çalışmada: {' | '.join(lines)}"
            )


class StaleDataError(TayersError):
    """Kaynak çalışıyor ama yeni veri gelmiyor."""

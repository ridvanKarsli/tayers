"""Zamanlanmış iş: değişmeyen büyük kaynakların eksik dosyalarını indirmek (D-090).

İndirmeden sonra haritanın karoları (D-104) girdileri değiştiyse yeniden üretilir.

Orman haritası (ESA WorldCover 2021) bir kez yayımlanmış, değişmeyen bir üründür. Alan genişleyince
(ör. Türkiye geneline geçiş) eksik karolar bu işle kendiliğinden iner; zaten arşivde olanlar
yeniden indirilmez. Yeni karolar orman ızgarasını değiştirir; yangın riski bir sonraki turda
güncelliğini yitirmiş görünür ve yenilenir.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from tayers_analysis.archive.domain.archive import ArchiveReport
from tayers_analysis.automation.application.ports import Outcome, OutcomeKind
from tayers_analysis.shared.application.errors import DownloadError

JOB_NAME = "worldcover-update"


class TileRefresh(Protocol):
    """Haritanın karo kümelerini güncel tutar."""

    def is_current(self) -> bool:
        """Kümeler bugünkü girdilerle mi üretilmiş."""
        ...

    def execute(self, *, force: bool = False) -> object:
        """Güncel olmayan kümeleri üretir."""
        ...


class ArchiveRefresh:
    """Bir kaynağı arşivle eşitler (yalnızca indirme)."""

    def __init__(
        self,
        label: str,
        *,
        fetch: Callable[[], ArchiveReport],
        tiles: TileRefresh | None = None,
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        self._label = label
        self._fetch = fetch
        self._tiles = tiles
        self._progress = progress

    def run(self, *, approve: bool) -> Outcome:
        """Bir çalışma."""
        self._progress(f"{self._label}: eksik dosyalar kontrol ediliyor")
        report = self._fetch()
        if report.failures:
            shown = "; ".join(report.failures[:3])
            raise DownloadError(f"{self._label} indirilemedi ({len(report.failures)}): {shown}")
        count = len(report.archived)
        lines = [f"{self._label}: {count} yeni dosya arşivlendi"]
        if self._tiles is not None and not self._tiles.is_current():
            self._progress("Harita karoları yeniden üretiliyor")
            self._tiles.execute()
            lines.append("Harita karoları yeniden üretildi")
            count += 1
        kind = OutcomeKind.UPDATED if count else OutcomeKind.UNCHANGED
        return Outcome(kind, count, tuple(lines))

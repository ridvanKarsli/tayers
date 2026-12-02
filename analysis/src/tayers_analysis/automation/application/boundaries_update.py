"""Zamanlanmış iş: il ve ilçe sınırlarını güncelle (D-084).

geoBoundaries sınırları nadiren değişir. İş yeni sürümü indirir ve kaynak tablosunu yükler; ad
uyumu bozulursa (TÜİK'te olup sınırda olmayan ilçe) hatalı kapanır, çünkü bu ancak
``config.yaml`` → ``district_aliases`` ile çözülür. Yeni sınırlar eşleştirmeyi güncelliğini
yitirmiş kılar; ``osm-update`` illeri yeniden eşleştirir.
"""

from __future__ import annotations

from collections.abc import Callable

from tayers_analysis.archive.domain.archive import ArchiveReport
from tayers_analysis.automation.application.ports import Outcome, OutcomeKind
from tayers_analysis.shared.application.errors import DownloadError
from tayers_analysis.shared.domain.errors import TayersError
from tayers_analysis.sources.application.load_sources import unmatched_message
from tayers_analysis.sources.application.ports import LoadOutcome, LoadReport

JOB_NAME = "boundaries-update"


class BoundariesUpdate:
    """geoBoundaries → kaynak tablosu."""

    def __init__(
        self,
        *,
        fetch: Callable[[], ArchiveReport],
        load: Callable[[], LoadReport],
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        self._fetch = fetch
        self._load = load
        self._progress = progress

    def run(self, *, approve: bool) -> Outcome:
        """Bir çalışma (kapı yok: ad uyumu bozulursa hata verir)."""
        self._progress("Sınırlar yeni sürüm için kontrol ediliyor")
        report = self._fetch()
        if report.failures:
            raise DownloadError(f"Sınırlar indirilemedi: {'; '.join(report.failures)}")
        loads = self._load()
        if loads.unmatched_districts:
            raise TayersError(unmatched_message(loads.unmatched_districts))
        loaded = [load for load in loads.loads if load.outcome is LoadOutcome.LOADED]
        lines = [f"Sınırlar: {len(report.archived)} yeni dosya arşivlendi"]
        lines += [f"{load.source.value}: {load.rows} satır yüklendi" for load in loaded]
        items = len(report.archived) + len(loaded)
        return Outcome(OutcomeKind.UPDATED if items else OutcomeKind.UNCHANGED, items, tuple(lines))

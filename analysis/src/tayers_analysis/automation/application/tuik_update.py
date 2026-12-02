"""Zamanlanmış iş: TÜİK köy ve mahalle nüfusları (D-087).

TÜİK bu tabloları yalnızca MEDAS'ın etkileşimli sorgu ekranından verir; belgelenmiş bir indirme
adresi ya da API yoktur. Bu yüzden iş indirmez, iki şeyi kendisi yapar:

1. **Gelen kutusu:** ``data/inbox/tuik/`` (köy/mahalle nüfusları, ``.xls``) ve
   ``data/inbox/hanehalki/`` (il başına hanehalkı büyüklüğü, ``.xlsx``; D-091) klasörlerine
   bırakılan dosyalar arşive alınır,
   kaynak tablosu yüklenir ve dosya ``islendi/`` alt klasörüne taşınır. Ardından ``osm-update``
   illeri yeni nüfuslarla yeniden eşleştirir: elle yapılacak tek iş dosyayı bırakmaktır.
2. **Hatırlatma:** ADNKS sonuçları her yıl şubat başında bir önceki yıl için yayımlanır. Yayın
   tarihinden sonra veritabanındaki en son yıl hâlâ eskiyse iş hatalı kapanır ve ``tayers jobs``
   hangi dosyanın nereden indirileceğini söyler.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date
from pathlib import Path

from tayers_analysis.archive.domain.archive import ArchiveReport
from tayers_analysis.automation.application.ports import Outcome, OutcomeKind
from tayers_analysis.shared.domain.errors import TayersError
from tayers_analysis.sources.application.load_sources import unmatched_message
from tayers_analysis.sources.application.ports import LoadOutcome, LoadReport

JOB_NAME = "tuik-update"


class TuikUpdate:
    """Gelen kutusundaki TÜİK dosyalarını işler ve yeni yılın yayımlandığını hatırlatır."""

    def __init__(  # noqa: PLR0913 - her biri ayrı bir port ya da ayar
        self,
        *,
        inbox: Callable[[], Sequence[Path]],
        archive: Callable[[Path], ArchiveReport],
        processed: Callable[[Path], None],
        load: Callable[[], LoadReport],
        latest_year: Callable[[], int | None],
        today: Callable[[], date],
        release_day: tuple[int, int],
        instructions: str,
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        self._inbox = inbox
        self._archive = archive
        self._processed = processed
        self._load = load
        self._latest_year = latest_year
        self._today = today
        self._release_day = release_day
        self._instructions = instructions
        self._progress = progress

    def run(self, *, approve: bool) -> Outcome:
        """Bir çalışma."""
        lines: list[str] = []
        files = list(self._inbox())
        for file in files:
            self._progress(f"TÜİK dosyası arşive alınıyor: {file.name}")
            report = self._archive(file)
            if report.failures:
                raise TayersError(f"{file.name} arşive alınamadı: {'; '.join(report.failures)}")
            self._processed(file)
            lines.append(f"{file.name} arşive alındı")
        loaded = 0
        if files:
            loads = self._load()
            if loads.unmatched_districts:
                raise TayersError(unmatched_message(loads.unmatched_districts))
            for load in loads.loads:
                if load.outcome is LoadOutcome.LOADED:
                    loaded += 1
                    lines.append(f"{load.source.value}: {load.rows} satır yüklendi")
        self._require_recent(lines)
        items = len(files) + loaded
        if not lines:
            lines.append("Gelen kutusu boş; TÜİK verisi güncel")
        return Outcome(OutcomeKind.UPDATED if items else OutcomeKind.UNCHANGED, items, tuple(lines))

    def _require_recent(self, lines: list[str]) -> None:
        today = self._today()
        month, day = self._release_day
        # Bu yıl yayımlanmış (ya da yayımlanacak) en son sonuç yılı.
        expected = today.year - 1 if today >= date(today.year, month, day) else today.year - 2
        latest = self._latest_year()
        if latest is not None and latest >= expected:
            return
        have = "yok" if latest is None else str(latest)
        raise StaleTuikError(
            f"TÜİK {expected} sonuçları yayımlandı (her yıl şubat başı), veritabanında en son "
            f"yıl: {have}. Dosyaları indirip analysis/data/inbox/ altındaki klasörlere "
            f"bırakın; gerisi kendiliğinden yapılır. {self._instructions}"
            + (f" | Bu çalışmada: {' | '.join(lines)}" if lines else "")
        )


class StaleTuikError(TayersError):
    """Yeni yılın TÜİK sonuçları yayımlandı ama sisteme girmedi."""

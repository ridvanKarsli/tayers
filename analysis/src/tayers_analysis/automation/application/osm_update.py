"""Zamanlanmış iş: yolları ve yerleşimleri güncelle (D-084).

Her çalışmada:

1. OSM Türkiye dosyası indirilir (Geofabrik günde bir yayımlar; aynı gün ikinci kez inmez);
2. eski kopyalar saklama kuralıyla silinir;
3. her ilde eşleştirme güncel değilse yeniden yapılır, ardından çekirdek motor güncel değilse
   yeniden hesaplanır. Yangın riskini ``fire-update`` en geç bir saatte yeniler.

Eşleştirme OSM dosyası, sınırlar, TÜİK dosyaları ve ayarlar değişince güncelliğini yitirir; bu iş
elle içe aktarılan yeni bir TÜİK dosyasını da kendiliğinden işler. Yeni yol → çekirdek motor
sonucu → yangın riski zinciri insan eli değmeden döner.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from tayers_analysis.archive.domain.archive import ArchiveReport
from tayers_analysis.automation.application.ports import Outcome, ProvinceStage
from tayers_analysis.automation.application.province_stages import (
    NamedStage,
    ProvinceFailuresError,
    outcome,
    run_stages,
    stage_lines,
)
from tayers_analysis.shared.application.errors import DownloadError

JOB_NAME = "osm-update"


_SHOWN_SKIPPED = 5


class OsmUpdate:
    """OSM → eşleştirme → çekirdek motor."""

    def __init__(  # noqa: PLR0913 - her biri ayrı bir port
        self,
        *,
        fetch: Callable[[], ArchiveReport],
        prune: Callable[[], int],
        settlements: ProvinceStage,
        access: ProvinceStage,
        provinces: Callable[[], Sequence[str]],
        skipped: Callable[[], Sequence[str]] = list,
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        self._skipped = skipped
        self._fetch = fetch
        self._prune = prune
        self._stages = [NamedStage("eşleştirme", settlements), NamedStage("çekirdek motor", access)]
        self._provinces = provinces
        self._progress = progress

    def run(self, *, approve: bool) -> Outcome:
        """Bir çalışma."""
        self._progress("OSM yeni sürüm için kontrol ediliyor")
        report = self._fetch()
        if report.failures:
            raise DownloadError(f"OSM indirilemedi: {'; '.join(report.failures)}")
        lines = [f"OSM: {len(report.archived)} yeni dosya arşivlendi"]
        if removed := self._prune():
            lines.append(f"Eski OSM kopyası silindi: {removed}")
        run = run_stages(self._provinces(), self._stages, approve=approve, progress=self._progress)
        lines += stage_lines(run)
        if skipped := self._skipped():
            shown = ", ".join(skipped[:_SHOWN_SKIPPED])
            more = (
                f" ve {len(skipped) - _SHOWN_SKIPPED} il daha"
                if len(skipped) > _SHOWN_SKIPPED
                else ""
            )
            lines.append(
                f"Hane büyüklüğü tanımsız olduğu için atlanan il: {len(skipped)} ({shown}{more}); "
                "config.yaml → households"
            )
        if run.failures:
            raise ProvinceFailuresError(lines)
        return outcome(len(report.archived) + len(run.computed), lines, held=bool(run.held))

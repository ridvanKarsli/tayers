"""İl başına aşamaları sırayla güncel tutmak (yangın, yol ve sınır işlerinin ortak çarkı).

Her il için aşamalar sırayla denetlenir; güncel olmayan aşama kalite kapısıyla yeniden hesaplanır.
Bir aşama bekletilirse ya da hata verirse o ilin sonraki aşamaları bu turda atlanır (eski ama
tutarlı sonuç kalır); diğer iller sürer. Hatalar tur sonunda birlikte bildirilir.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from tayers_analysis.automation.application.ports import Outcome, OutcomeKind, ProvinceStage
from tayers_analysis.shared.application.errors import PublishHeldError
from tayers_analysis.shared.domain.errors import TayersError


@dataclass(frozen=True, slots=True)
class NamedStage:
    """Aşama ve kullanıcıya görünen adı."""

    label: str
    stage: ProvinceStage


@dataclass
class StageRun:
    """Bir turun sonucu."""

    computed: list[str] = field(default_factory=list)  # "Muğla: eşleştirme" gibi
    held: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)


def run_stages(
    provinces: Sequence[str],
    stages: Sequence[NamedStage],
    *,
    approve: bool,
    progress: Callable[[str], None],
) -> StageRun:
    """İlleri ve aşamaları sırayla günceller."""
    run = StageRun()
    for province in provinces:
        for named in stages:
            try:
                if named.stage.is_current(province):
                    continue
                progress(f"{province}: {named.label} yeniden hesaplanıyor")
                named.stage.execute(province, gated=not approve)
            except PublishHeldError as held:
                run.held.append(f"{province} {named.label} yayımlanmadı: {held}")
                break
            except TayersError as error:
                run.failures.append(f"{province} {named.label}: {error}")
                break
            run.computed.append(f"{province}: {named.label}")
    return run


def stage_lines(run: StageRun) -> list[str]:
    """Turun kullanıcıya görünen satırları."""
    lines = [f"Yeniden hesaplanan: {', '.join(run.computed)}"] if run.computed else []
    return [*lines, *run.held, *run.failures]


def outcome(items: int, lines: Sequence[str], *, held: bool) -> Outcome:
    """İşin sonucu: bekletilen varsa ``HELD``, iş yapıldıysa ``UPDATED``."""
    if held:
        return Outcome(OutcomeKind.HELD, items, tuple(lines))
    return Outcome(OutcomeKind.UPDATED if items else OutcomeKind.UNCHANGED, items, tuple(lines))


class ProvinceFailuresError(TayersError):
    """Bir ya da daha çok il hesaplanamadı (diğerleri yayımlandı)."""

    def __init__(self, lines: Sequence[str]) -> None:
        super().__init__(" | ".join(lines))

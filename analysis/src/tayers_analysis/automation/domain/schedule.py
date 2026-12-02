"""Zamanlanmış işlerin vakti (D-083).

Bir işin ne zaman çalışacağı kendi geçmişinden hesaplanır (``job_runs``): son başarılı çalışma
ve sonrasındaki son hatalı/bekletilen deneme. Zamanlayıcı yeniden başlatılsa da, bir çalışma
yarıda kesilse de vakit aynı hesaplanır; ayrı bir "son çalışma" durumu tutulmaz.

* Hiç başarılı çalışmamış iş hemen vaktindedir.
* Başarılı çalışmadan ``interval`` sonra yeniden vaktindedir.
* Sonrasında hata ya da bekletme olduysa ``retry_after`` dolmadan yeniden denenmez (hatalı
  kaynağı her dakika zorlamamak için).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class RunStatus(StrEnum):
    """``job_runs.status`` değerleri."""

    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    HELD = "held"


@dataclass(frozen=True, slots=True)
class RunRecord:
    """Bir çalışmanın kaydı."""

    started_at: datetime
    finished_at: datetime | None
    status: RunStatus
    items: int = 0
    message: str | None = None


@dataclass(frozen=True, slots=True)
class JobRecords:
    """Bir işin vakti için gereken geçmişi: son başarılı ve son biten çalışma."""

    last_success: RunRecord | None
    last_finished: RunRecord | None
    running: RunRecord | None = None  # Şu an süren çalışma (varsa).


@dataclass(frozen=True, slots=True)
class Schedule:
    """Bir işin aralığı ve hatadan sonra bekleme süresi."""

    interval: timedelta
    retry_after: timedelta

    def __post_init__(self) -> None:
        if self.interval <= timedelta(0) or self.retry_after <= timedelta(0):
            raise ValueError("Aralık ve bekleme pozitif olmalı.")

    def next_due(self, records: JobRecords) -> datetime | None:
        """İşin bir sonraki vakti; ``None``: hemen (hiç denenmemiş)."""
        due: datetime | None = None
        success = records.last_success
        if success is not None:
            due = (success.finished_at or success.started_at) + self.interval
        last = records.last_finished
        if last is not None and last.status in (RunStatus.FAILED, RunStatus.HELD):
            last_at = last.finished_at or last.started_at
            if success is None or last_at > (success.finished_at or success.started_at):
                retry = last_at + self.retry_after
                due = retry if due is None else max(due, retry)
        return due

    def is_due(self, records: JobRecords, now: datetime) -> bool:
        """Şu an çalışmalı mı."""
        due = self.next_due(records)
        return due is None or due <= now

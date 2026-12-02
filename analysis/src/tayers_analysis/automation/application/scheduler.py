"""Zamanlayıcı: vakti gelen işleri sırayla çalıştırır ve sonucu ``job_runs``'a yazar (D-083).

* Vakit her işin kendi geçmişinden hesaplanır (bkz. ``automation.domain.schedule``).
* Her iş veritabanı kilidiyle çalışır: aynı iş iki zamanlayıcıda (ya da zamanlayıcı ile elle
  ``run-job``) aynı anda yürümez. Kilidi alamayan atlar, sonraki turda yeniden bakar.
* Disklerden birinde boş yer eşiğin altındaysa o turda iş başlatılmaz (D-093): yarım yazılan
  veritabanı çöker; yer açılınca iş kaldığı yerden sürer.
* Bir işin hatası zamanlayıcıyı durdurmaz; hata kaydedilir, iş bekleme süresinden sonra yeniden
  denenir. Veritabanına ulaşılamaması da bir turluk hatadır.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from tayers_analysis.automation.application.ports import (
    DiskMonitor,
    JobHistory,
    JobLock,
    Outcome,
    OutcomeKind,
    Pipeline,
)
from tayers_analysis.automation.domain.disk import DiskUsage, low_disks
from tayers_analysis.automation.domain.schedule import JobRecords, Schedule
from tayers_analysis.shared.application.errors import ConfigurationError
from tayers_analysis.shared.application.ports import Clock, JobLog
from tayers_analysis.shared.domain.errors import TayersError


@dataclass(frozen=True, slots=True)
class ScheduledPipeline:
    """Zamanlanmış iş: adı (``job_runs.job_name``), vakti ve kendisi."""

    name: str
    schedule: Schedule
    pipeline: Pipeline


@dataclass(frozen=True, slots=True)
class JobStatus:
    """``tayers jobs`` çıktısının bir satırı."""

    name: str
    records: JobRecords
    next_due: datetime | None  # None: hemen
    abandoned: bool = False  # "running" kaydı var ama kilidi tutan süreç yok (süreç durmuş).


@dataclass(frozen=True, slots=True)
class RunResult:
    """Bir çalıştırmanın sonucu. ``outcome`` ve ``error`` ikisi de boşsa kilit alınamamıştır."""

    name: str
    outcome: Outcome | None = None
    error: str | None = None

    @property
    def skipped(self) -> bool:
        """Başka bir yerde çalıştığı için atlandı."""
        return self.outcome is None and self.error is None


class LowDiskError(TayersError):
    """Boş yer eşiğin altında; iş başlatılmadı."""


@dataclass(frozen=True, slots=True)
class DiskGuard:
    """İzlenen diskler ve iş başlatmak için gereken en az boş yer."""

    monitor: DiskMonitor
    min_free_gb: float

    def usage(self) -> list[DiskUsage]:
        """Ölçümler."""
        return list(self.monitor.usage())

    def problem(self) -> str | None:
        """Eşiğin altında kalan disk varsa açıklaması."""
        low = low_disks(self.usage(), self.min_free_gb)
        if not low:
            return None
        return (
            f"Disk dolmak üzere ({'; '.join(u.describe() for u in low)}; en az "
            f"{self.min_free_gb:g} GB gerekli). İş başlatılmadı; yer açılınca sürer. "
            "Eski Docker imajları için: docker image prune -f"
        )


class Scheduler:
    """İşleri vakti geldikçe çalıştırır."""

    def __init__(  # noqa: PLR0913 - her biri ayrı bir port
        self,
        jobs: Sequence[ScheduledPipeline],
        *,
        history: JobHistory,
        lock: JobLock,
        job_log: JobLog,
        clock: Clock,
        disk: DiskGuard | None = None,
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        self._jobs = {job.name: job for job in jobs}
        self._history = history
        self._lock = lock
        self._job_log = job_log
        self._clock = clock
        self._disk = disk
        self._progress = progress

    @property
    def job_names(self) -> tuple[str, ...]:
        """Tanımlı işler."""
        return tuple(self._jobs)

    def disk_usage(self) -> list[DiskUsage]:
        """İzlenen disklerin ölçümü (izlenmiyorsa boş)."""
        return [] if self._disk is None else self._disk.usage()

    def status(self) -> list[JobStatus]:
        """Her işin geçmişi ve bir sonraki vakti."""
        statuses = []
        for job in self._jobs.values():
            records = self._history.records(job.name)
            abandoned = False
            if records.running is not None:
                # Kilit alınabiliyorsa işi yürüten süreç yoktur: kayıt yarım kalmıştır.
                with self._lock.hold(job.name) as free:
                    abandoned = free
            statuses.append(JobStatus(job.name, records, job.schedule.next_due(records), abandoned))
        return statuses

    def run_due(self) -> list[RunResult]:
        """Vakti gelen her işi bir kez çalıştırır."""
        now = self._clock.now()
        due = [
            job
            for job in self._jobs.values()
            if job.schedule.is_due(self._history.records(job.name), now)
        ]
        if due and self._disk is not None and (problem := self._disk.problem()):
            self._progress(f"Tur atlandı: {problem}")
            return []
        return [self._run(job, approve=False) for job in due]

    def run(self, name: str, *, approve: bool = False) -> RunResult:
        """İşi vaktine bakmadan çalıştırır (``tayers run-job``)."""
        job = self._jobs.get(name)
        if job is None:
            raise ConfigurationError(
                f"Böyle bir iş yok: {name}. Tanımlı işler: {', '.join(self._jobs)}"
            )
        if self._disk is not None and (problem := self._disk.problem()):
            raise LowDiskError(problem)
        return self._run(job, approve=approve)

    def serve(
        self, tick_s: float, stop: Callable[[], bool], sleep: Callable[[float], None]
    ) -> None:
        """``stop`` doğru olana kadar her ``tick_s`` saniyede vakti gelen işleri çalıştırır."""
        while not stop():
            try:
                self.run_due()
            except TayersError as error:  # ör. veritabanı geçici olarak kapalı
                self._progress(f"Tur atlandı: {error}")
            waited = 0.0
            while waited < tick_s and not stop():
                step = min(1.0, tick_s - waited)
                sleep(step)
                waited += step

    def _run(self, job: ScheduledPipeline, *, approve: bool) -> RunResult:
        with self._lock.hold(job.name) as acquired:
            if not acquired:
                self._progress(f"{job.name}: başka bir yerde çalışıyor, atlandı")
                return RunResult(job.name)
            if abandoned := self._history.abandon_running(job.name):
                self._progress(f"{job.name}: yarım kalmış {abandoned} kayıt kapatıldı")
            self._progress(f"{job.name}: başladı{' (onaylı)' if approve else ''}")
            job_id = self._job_log.start(job.name)
            try:
                outcome = job.pipeline.run(approve=approve)
            except Exception as error:  # Zamanlayıcı ayakta kalmalı; hata kayda geçer.
                message = str(error) or type(error).__name__
                self._job_log.fail(job_id, message)
                self._progress(f"{job.name}: HATA — {message}")
                return RunResult(job.name, error=message)
            summary = " | ".join(outcome.lines)
            if outcome.kind is OutcomeKind.HELD:
                self._job_log.hold(job_id, summary)
            else:
                self._job_log.succeed(job_id, outcome.items)
            self._progress(f"{job.name}: {outcome.kind} — {summary}")
            return RunResult(job.name, outcome)

"""Zamanlayıcı ve yangın güncellemesi; portlar sahte."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest

from tayers_analysis.automation.application.ports import Outcome, OutcomeKind
from tayers_analysis.automation.application.scheduler import (
    DiskGuard,
    LowDiskError,
    ScheduledPipeline,
    Scheduler,
)
from tayers_analysis.automation.domain.disk import DiskUsage
from tayers_analysis.automation.domain.schedule import JobRecords, RunRecord, RunStatus, Schedule
from tayers_analysis.shared.application.errors import (
    ConfigurationError,
    DataStoreUnavailableError,
    DownloadError,
)
from tests.fakes import FixedClock

NOW = datetime(2026, 10, 31, 3, 0, tzinfo=UTC)


@dataclass
class Log:
    """``JobLog`` ve ``JobHistory`` birlikte: yazılan kayıtlar geçmiş olarak okunur."""

    clock: FixedClock
    runs: list[tuple[str, RunRecord]] = field(default_factory=list)
    abandoned: int = 0

    def start(self, job_name: str) -> int:
        self.runs.append((job_name, RunRecord(self.clock.now(), None, RunStatus.RUNNING)))
        return len(self.runs) - 1

    def succeed(self, job_id: int, items: int) -> None:
        self._finish(job_id, RunStatus.SUCCEEDED, items, None)

    def fail(self, job_id: int, error: str) -> None:
        self._finish(job_id, RunStatus.FAILED, 0, error)

    def hold(self, job_id: int, reason: str) -> None:
        self._finish(job_id, RunStatus.HELD, 0, reason)

    def _finish(self, job_id: int, status: RunStatus, items: int, message: str | None) -> None:
        name, record = self.runs[job_id]
        self.runs[job_id] = (
            name,
            RunRecord(record.started_at, self.clock.now(), status, items, message),
        )

    def records(self, job_name: str) -> JobRecords:
        mine = [r for n, r in self.runs if n == job_name]
        success = [r for r in mine if r.status is RunStatus.SUCCEEDED]
        finished = [r for r in mine if r.status is not RunStatus.RUNNING]
        running = [r for r in mine if r.status is RunStatus.RUNNING]
        return JobRecords(
            success[-1] if success else None,
            finished[-1] if finished else None,
            running[-1] if running else None,
        )

    def abandon_running(self, job_name: str) -> int:
        return self.abandoned

    def statuses(self) -> list[RunStatus]:
        return [r.status for _, r in self.runs]


@dataclass
class Lock:
    busy: set[str] = field(default_factory=set)

    @contextmanager
    def hold(self, job_name: str) -> Iterator[bool]:
        if job_name in self.busy:
            yield False
            return
        self.busy.add(job_name)
        try:
            yield True
        finally:
            self.busy.discard(job_name)


@dataclass
class Pipeline:
    outcomes: list[Outcome | Exception] = field(default_factory=list)
    approvals: list[bool] = field(default_factory=list)

    def run(self, *, approve: bool) -> Outcome:
        self.approvals.append(approve)
        result = self.outcomes.pop(0) if self.outcomes else Outcome(OutcomeKind.UNCHANGED, 0)
        if isinstance(result, Exception):
            raise result
        return result


def scheduler(
    pipeline: Pipeline, clock: FixedClock, log: Log | None = None, lock: Lock | None = None
) -> tuple[Scheduler, Log, list[str]]:
    log = log or Log(clock)
    messages: list[str] = []
    job = ScheduledPipeline(
        "fire-update", Schedule(timedelta(hours=24), timedelta(hours=2)), pipeline
    )
    return (
        Scheduler(
            [job],
            history=log,
            lock=lock or Lock(),
            job_log=log,
            clock=clock,
            progress=messages.append,
        ),
        log,
        messages,
    )


def test_runs_due_job_once_and_waits_for_the_interval() -> None:
    clock = FixedClock(NOW)
    pipeline = Pipeline([Outcome(OutcomeKind.UPDATED, 3, ("FIRMS: 2 yeni dosya",))])
    sched, log, messages = scheduler(pipeline, clock)

    (result,) = sched.run_due()
    assert sched.run_due() == []  # aynı gün yeniden çalışmaz
    clock.advance(1)
    assert len(sched.run_due()) == 1

    assert result.outcome is not None
    assert result.outcome.items == 3
    assert log.statuses() == [RunStatus.SUCCEEDED, RunStatus.SUCCEEDED]
    assert pipeline.approvals == [False, False]
    assert "fire-update: güncellendi — FIRMS: 2 yeni dosya" in messages


def test_failure_is_recorded_and_retried_after_the_backoff() -> None:
    clock = FixedClock(NOW)
    sched, log, messages = scheduler(Pipeline([DownloadError("ağ yok")]), clock)

    (result,) = sched.run_due()
    assert sched.run_due() == []
    clock.at += timedelta(hours=2)
    assert len(sched.run_due()) == 1

    assert result.error == "ağ yok"
    assert log.statuses() == [RunStatus.FAILED, RunStatus.SUCCEEDED]
    assert any("HATA — ağ yok" in m for m in messages)


def test_held_outcome_is_recorded_as_held_with_reason() -> None:
    clock = FixedClock(NOW)
    held = Outcome(OutcomeKind.HELD, 1, ("Muğla yayımlanmadı: çok değişti",))
    sched, log, _ = scheduler(Pipeline([held]), clock)

    sched.run_due()

    ((_, record),) = log.runs
    assert (record.status, record.message) == (RunStatus.HELD, "Muğla yayımlanmadı: çok değişti")


def test_job_running_elsewhere_is_skipped() -> None:
    clock = FixedClock(NOW)
    pipeline = Pipeline()
    sched, log, _ = scheduler(pipeline, clock, lock=Lock({"fire-update"}))

    (result,) = sched.run_due()

    assert result.skipped
    assert pipeline.approvals == []
    assert log.runs == []


def test_manual_run_ignores_the_schedule_and_passes_approval() -> None:
    clock = FixedClock(NOW)
    pipeline = Pipeline()
    sched, log, messages = scheduler(pipeline, clock)
    sched.run_due()

    sched.run("fire-update", approve=True)

    assert pipeline.approvals == [False, True]
    assert "fire-update: başladı (onaylı)" in messages
    with pytest.raises(ConfigurationError, match="Tanımlı işler: fire-update"):
        sched.run("osm-update")


def test_abandoned_runs_are_closed_before_starting() -> None:
    clock = FixedClock(NOW)
    log = Log(clock, abandoned=2)
    _, _, messages = scheduler(Pipeline(), clock, log=log)
    sched, _, messages = scheduler(Pipeline(), clock, log=log)

    sched.run_due()

    assert "fire-update: yarım kalmış 2 kayıt kapatıldı" in messages


def test_status_reports_next_due() -> None:
    clock = FixedClock(NOW)
    sched, _, _ = scheduler(Pipeline(), clock)
    assert sched.status()[0].next_due is None

    sched.run_due()

    (status,) = sched.status()
    assert status.next_due == NOW + timedelta(hours=24)
    assert sched.job_names == ("fire-update",)


def test_serve_survives_an_unreachable_database_and_stops_on_request() -> None:
    clock = FixedClock(NOW)

    class Down(Log):
        def records(self, job_name: str) -> JobRecords:
            raise DataStoreUnavailableError("db kapalı")

    sched, _, messages = scheduler(Pipeline(), clock, log=Down(clock))
    ticks: list[float] = []

    def stop() -> bool:
        return len(ticks) >= 3

    sched.serve(2, stop, ticks.append)

    assert ticks == [1.0, 1.0, 1.0]
    assert messages[0] == "Tur atlandı: db kapalı"


def test_status_marks_a_running_record_without_a_live_process_as_abandoned() -> None:
    clock = FixedClock(NOW)
    log = Log(clock)
    log.start("fire-update")  # süreç öldü, kayıt "running" kaldı
    lock = Lock()

    (free,) = scheduler(Pipeline(), clock, log=log, lock=lock)[0].status()
    lock.busy.add("fire-update")  # başka süreç gerçekten çalışıyor
    (busy,) = scheduler(Pipeline(), clock, log=log, lock=lock)[0].status()

    assert free.abandoned
    assert not busy.abandoned


@dataclass
class Disks:
    free_gb: float

    def usage(self) -> list[DiskUsage]:
        return [DiskUsage("Docker diski", int(self.free_gb * 1024**3), 40 * 1024**3)]


def _guarded(disks: Disks, clock: FixedClock) -> tuple[Scheduler, Log, list[str], Pipeline]:
    pipeline = Pipeline()
    log = Log(clock)
    messages: list[str] = []
    job = ScheduledPipeline(
        "fire-update", Schedule(timedelta(hours=24), timedelta(hours=2)), pipeline
    )
    sched = Scheduler(
        [job],
        history=log,
        lock=Lock(),
        job_log=log,
        clock=clock,
        disk=DiskGuard(disks, 5.0),
        progress=messages.append,
    )
    return sched, log, messages, pipeline


def test_low_disk_skips_the_round_and_resumes_when_space_is_freed() -> None:
    clock = FixedClock(NOW)
    disks = Disks(free_gb=0.4)
    sched, log, messages, pipeline = _guarded(disks, clock)

    assert sched.run_due() == []
    assert log.runs == []  # iş kaydı da açılmadı
    assert any("Disk dolmak üzere (Docker diski: 0,4 / 40,0 GB boş" in m for m in messages)

    disks.free_gb = 20
    assert len(sched.run_due()) == 1
    assert pipeline.approvals == [False]


def test_manual_run_is_refused_while_the_disk_is_low() -> None:
    sched, log, _, _ = _guarded(Disks(free_gb=1), FixedClock(NOW))

    with pytest.raises(LowDiskError, match="docker image prune -f"):
        sched.run("fire-update")
    assert log.runs == []
    assert [u.label for u in sched.disk_usage()] == ["Docker diski"]

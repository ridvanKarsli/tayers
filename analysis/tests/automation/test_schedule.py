"""İşlerin vakti (D-083): geçmişten hesaplanır, hata sonrası bekleme süresi uygulanır."""

from datetime import UTC, datetime, timedelta

import pytest

from tayers_analysis.automation.domain.schedule import JobRecords, RunRecord, RunStatus, Schedule
from tayers_analysis.fire.domain.gate import ChangeGate

T0 = datetime(2026, 10, 31, 3, 0, tzinfo=UTC)
DAILY = Schedule(timedelta(hours=24), timedelta(hours=2))


def run(status: RunStatus, at: datetime) -> RunRecord:
    return RunRecord(at - timedelta(minutes=5), at, status)


def test_never_run_job_is_due_immediately() -> None:
    assert DAILY.next_due(JobRecords(None, None)) is None
    assert DAILY.is_due(JobRecords(None, None), T0)


def test_success_waits_for_the_interval() -> None:
    success = run(RunStatus.SUCCEEDED, T0)
    records = JobRecords(success, success)

    assert DAILY.next_due(records) == T0 + timedelta(hours=24)
    assert not DAILY.is_due(records, T0 + timedelta(hours=23))
    assert DAILY.is_due(records, T0 + timedelta(hours=24))


@pytest.mark.parametrize("status", [RunStatus.FAILED, RunStatus.HELD])
def test_failure_after_the_interval_is_retried_after_the_backoff(status: RunStatus) -> None:
    success = run(RunStatus.SUCCEEDED, T0)
    failed = run(status, T0 + timedelta(hours=24))

    assert DAILY.next_due(JobRecords(success, failed)) == T0 + timedelta(hours=26)


def test_first_ever_run_failing_waits_only_the_backoff() -> None:
    failed = run(RunStatus.FAILED, T0)

    assert DAILY.next_due(JobRecords(None, failed)) == T0 + timedelta(hours=2)


def test_failure_older_than_the_last_success_is_ignored() -> None:
    failed = run(RunStatus.FAILED, T0)
    success = run(RunStatus.SUCCEEDED, T0 + timedelta(hours=1))

    assert DAILY.next_due(JobRecords(success, failed)) == T0 + timedelta(hours=25)


def test_early_manual_failure_does_not_bring_the_next_run_forward() -> None:
    success = run(RunStatus.SUCCEEDED, T0)
    failed = run(RunStatus.FAILED, T0 + timedelta(hours=1))

    assert DAILY.next_due(JobRecords(success, failed)) == T0 + timedelta(hours=24)


def test_schedule_needs_positive_durations() -> None:
    with pytest.raises(ValueError, match="pozitif"):
        Schedule(timedelta(0), timedelta(hours=1))


GATE = ChangeGate(max_class_change_ratio=0.10, max_scored_drop_ratio=0.05)


def test_gate_is_open_on_first_publication() -> None:
    assert GATE.reasons({}, {1: "Yüksek"}) == []


def test_gate_allows_a_few_class_changes() -> None:
    previous = dict.fromkeys(range(20), "Orta")
    current = {**previous, 0: "Yüksek", 1: "Yüksek"}  # %10

    assert GATE.reasons(previous, current) == []


def test_gate_holds_when_many_classes_change() -> None:
    previous = dict.fromkeys(range(20), "Orta")
    current = {**previous, 0: "Yüksek", 1: "Yüksek", 2: "Düşük"}  # %15

    (reason,) = GATE.reasons(previous, current)
    assert "%15.0" in reason
    assert "3/20" in reason


def test_gate_holds_when_scored_settlements_disappear() -> None:
    previous = dict.fromkeys(range(20), "Orta")
    current = dict.fromkeys(range(18), "Orta")  # %10 düşüş

    (reason,) = GATE.reasons(previous, current)
    assert "20 → 18" in reason

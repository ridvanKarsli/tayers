"""Zamanlayıcının iş geçmişi ve kilidi: GERÇEK şemayla (V10)."""

import time
from datetime import timedelta

import psycopg
import pytest

from tayers_analysis.automation.domain.schedule import RunStatus
from tayers_analysis.automation.infrastructure.postgres_jobs import (
    PostgresJobHistory,
    PostgresJobLock,
)
from tayers_analysis.shared.infrastructure.persistence.job_log import PostgresJobLog
from tests.integration.conftest import TEST_DSN

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(TEST_DSN is None, reason="TAYERS_TEST_DB_DSN tanımlı değil"),
]


def test_records_return_last_success_and_last_finished_run(schema_dsn: str) -> None:
    log, history = PostgresJobLog(schema_dsn), PostgresJobHistory(schema_dsn)
    empty = history.records("fire-update")
    assert (empty.last_success, empty.last_finished) == (None, None)

    log.succeed(log.start("fire-update"), 4)
    log.hold(log.start("fire-update"), "Muğla yayımlanmadı")
    log.start("fire-update")  # sürüyor: "biten" sayılmaz
    log.fail(log.start("compute-fire"), "başka iş")

    records = history.records("fire-update")
    assert records.last_success is not None
    assert (records.last_success.status, records.last_success.items) == (RunStatus.SUCCEEDED, 4)
    assert records.last_finished is not None
    assert (records.last_finished.status, records.last_finished.message) == (
        RunStatus.HELD,
        "Muğla yayımlanmadı",
    )
    assert records.last_finished.finished_at is not None
    assert records.last_finished.finished_at - records.last_finished.started_at < timedelta(1)
    assert records.running is not None
    assert records.running.status is RunStatus.RUNNING


def test_abandoned_running_rows_are_closed_as_failed(schema_dsn: str) -> None:
    log, history = PostgresJobLog(schema_dsn), PostgresJobHistory(schema_dsn)
    log.start("fire-update")
    log.start("compute-fire")

    assert history.abandon_running("fire-update") == 1
    finished = history.records("fire-update").last_finished
    assert finished is not None
    assert finished.status is RunStatus.FAILED
    assert "Yarım kaldı" in (finished.message or "")
    with psycopg.connect(schema_dsn) as connection:
        row = connection.execute(
            "SELECT status FROM job_runs WHERE job_name = 'compute-fire'"
        ).fetchone()
    assert row == ("running",)


def test_held_status_is_allowed_by_the_schema_but_unknown_ones_are_not(schema_dsn: str) -> None:
    with (
        psycopg.connect(schema_dsn) as connection,
        pytest.raises(psycopg.errors.CheckViolation, match="ck_job_runs_status"),
    ):
        connection.execute(
            "INSERT INTO job_runs (job_name, started_at, status) VALUES ('x', now(), 'paused')"
        )


def test_lock_is_exclusive_per_job_and_released_after_the_block(schema_dsn: str) -> None:
    first, second = PostgresJobLock(schema_dsn), PostgresJobLock(schema_dsn)

    with first.hold("fire-update") as acquired:
        assert acquired
        with second.hold("fire-update") as again, second.hold("osm-update") as other:
            assert not again
            assert other
    with second.hold("fire-update") as after:
        assert after


def test_lock_survives_a_dropped_connection_by_reacquiring_it(schema_dsn: str) -> None:
    lock = PostgresJobLock(schema_dsn, keepalive_s=0.1)
    other = PostgresJobLock(schema_dsn)

    with lock.hold("osm-update") as acquired:
        assert acquired
        # Veritabanı yeniden başlamış gibi: kilidi tutan oturum sonlandırılır.
        with psycopg.connect(schema_dsn, autocommit=True) as admin:
            admin.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_locks "
                "WHERE locktype = 'advisory' AND pid <> pg_backend_pid()"
            )
        deadline = time.monotonic() + 5
        taken = True
        while time.monotonic() < deadline:
            with other.hold("osm-update") as free:
                taken = not free
            if taken:
                break
            time.sleep(0.05)
        assert taken  # kilit yeniden alındı: başka çalıştırma araya giremez
    with other.hold("osm-update") as after:
        assert after

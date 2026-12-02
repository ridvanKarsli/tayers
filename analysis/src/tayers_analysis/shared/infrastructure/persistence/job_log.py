"""``JobLog`` portunun PostgreSQL uygulaması (``job_runs`` tablosu)."""

from __future__ import annotations

from typing import Final

from tayers_analysis.shared.application.errors import DataStoreError
from tayers_analysis.shared.infrastructure.persistence.connection import transaction

_ERROR_MAX: Final = 2000


class PostgresJobLog:
    """``job_runs`` tablosu."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def start(self, job_name: str) -> int:
        """İşi ``running`` olarak açar."""
        with transaction(self._dsn, "İş kaydı açılamadı") as connection:
            row = connection.execute(
                "INSERT INTO job_runs (job_name, started_at, status) "
                "VALUES (%s, clock_timestamp(), 'running') RETURNING id",
                (job_name,),
            ).fetchone()
        if row is None:  # pragma: no cover
            raise DataStoreError("İş kaydı açılamadı.")
        return int(row[0])

    def succeed(self, job_id: int, items: int) -> None:
        """İşi başarılı kapatır."""
        self._finish(job_id, "succeeded", items, None)

    def fail(self, job_id: int, error: str) -> None:
        """İşi hatalı kapatır."""
        self._finish(job_id, "failed", 0, error[:_ERROR_MAX])

    def hold(self, job_id: int, reason: str) -> None:
        """İşi bekletildi olarak kapatır (kalite kapısı)."""
        self._finish(job_id, "held", 0, reason[:_ERROR_MAX])

    def _finish(self, job_id: int, status: str, items: int, error: str | None) -> None:
        with transaction(self._dsn, "İş kaydı kapatılamadı") as connection:
            connection.execute(
                "UPDATE job_runs SET finished_at = clock_timestamp(), status = %s, items = %s, "
                "error = %s WHERE id = %s",
                (status, items, error, job_id),
            )

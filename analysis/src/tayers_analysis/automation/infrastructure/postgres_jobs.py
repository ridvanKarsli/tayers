"""``JobHistory`` ve ``JobLock`` portlarının PostgreSQL uygulamaları (``job_runs``, danışma kilidi).

Kilit oturum düzeyindeki danışma kilididir (``pg_try_advisory_lock``): iş boyunca bağlantı açık
kalır; süreç çökerse bağlantıyla birlikte kilit de kendiliğinden düşer, elle temizlik gerekmez.

İş sürerken veritabanı yeniden başlarsa bağlantıyla kilit de düşer, iş ise sürer (indirme,
hesap veritabanına bağlı değildir). O zaman ``jobs`` işi yanlışlıkla "yarım kaldı" gösterir ve
ikinci bir çalıştırma kilidi alabilir. Bunu önlemek için kilidi tutan bağlantı arka planda
düzenli yoklanır; koptuysa yeniden bağlanılıp kilit yeniden alınır (D-093).
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from datetime import datetime
from typing import Final

import psycopg

from tayers_analysis.automation.domain.schedule import JobRecords, RunRecord, RunStatus
from tayers_analysis.shared.application.errors import DataStoreError, DataStoreUnavailableError
from tayers_analysis.shared.infrastructure.persistence.connection import transaction

_COLUMNS: Final = "started_at, finished_at, status, items, error"


_LAST_SUCCESS_SQL: Final = f"""
    SELECT {_COLUMNS} FROM job_runs
     WHERE job_name = %s AND status = 'succeeded'
     ORDER BY started_at DESC LIMIT 1
"""


_LAST_FINISHED_SQL: Final = f"""
    SELECT {_COLUMNS} FROM job_runs
     WHERE job_name = %s AND status <> 'running'
     ORDER BY started_at DESC LIMIT 1
"""


_RUNNING_SQL: Final = f"""
    SELECT {_COLUMNS} FROM job_runs
     WHERE job_name = %s AND status = 'running'
     ORDER BY started_at DESC LIMIT 1
"""


_ABANDON_SQL: Final = """
    UPDATE job_runs
       SET status = 'failed', finished_at = greatest(started_at, clock_timestamp()),
           error = 'Yarım kaldı: süreç iş bitmeden durdu.'
     WHERE job_name = %s AND status = 'running'
"""


_LOCK_NAMESPACE: Final = "tayers.job:"


class PostgresJobHistory:
    """``job_runs`` okuyucusu."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def records(self, job_name: str) -> JobRecords:
        """Son başarılı ve son biten çalışma."""
        with transaction(self._dsn, "İş geçmişi okunamadı") as connection:
            success = connection.execute(_LAST_SUCCESS_SQL, (job_name,)).fetchone()
            finished = connection.execute(_LAST_FINISHED_SQL, (job_name,)).fetchone()
            running = connection.execute(_RUNNING_SQL, (job_name,)).fetchone()
        return JobRecords(_record(success), _record(finished), _record(running))

    def abandon_running(self, job_name: str) -> int:
        """Kilit sahibi çağırır: aynı adla ``running`` kalan kayıt ancak yarım kalmış olabilir."""
        with transaction(self._dsn, "Yarım kalan iş kayıtları kapatılamadı") as connection:
            return connection.execute(_ABANDON_SQL, (job_name,)).rowcount


class PostgresJobLock:
    """İş adına göre danışma kilidi."""

    def __init__(self, dsn: str, connect_timeout_s: int = 5, keepalive_s: float = 30.0) -> None:
        self._dsn = dsn
        self._timeout = connect_timeout_s
        self._keepalive_s = keepalive_s

    @contextmanager
    def hold(self, job_name: str) -> Iterator[bool]:
        """Kilidi almayı dener; blok bitince bırakır. Tutulduğu sürece bağlantı korunur."""
        key = _LOCK_NAMESPACE + job_name
        connection = self._connect()
        acquired = _try_lock(connection, key)
        if not acquired:
            connection.close()
            yield False
            return
        keeper = _LockKeeper(self, key, connection, self._keepalive_s)
        keeper.start()
        try:
            yield True
        finally:
            keeper.stop()
            keeper.release()

    def _connect(self) -> psycopg.Connection[tuple[object, ...]]:
        try:
            return psycopg.connect(self._dsn, connect_timeout=self._timeout, autocommit=True)
        except psycopg.OperationalError as error:
            raise DataStoreUnavailableError(
                f"Veritabanına bağlanılamadı ya da bağlantı koptu: {error}"
            ) from error


class _LockKeeper:
    """Kilidin bağlantısını yoklar; koparsa yeniden bağlanıp kilidi yeniden alır."""

    def __init__(
        self,
        owner: PostgresJobLock,
        key: str,
        connection: psycopg.Connection[tuple[object, ...]],
        interval_s: float,
    ) -> None:
        self._owner = owner
        self._key = key
        self._connection = connection
        self._interval_s = interval_s
        self._stopped = threading.Event()
        self._guard = threading.Lock()
        self._thread = threading.Thread(target=self._loop, name=f"lock:{key}", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stopped.set()
        self._thread.join(timeout=self._interval_s + 5)

    def release(self) -> None:
        with self._guard, suppress(psycopg.Error):
            if not self._connection.closed:
                self._connection.execute("SELECT pg_advisory_unlock(hashtext(%s))", (self._key,))
            self._connection.close()

    def _loop(self) -> None:
        while not self._stopped.wait(self._interval_s):
            with self._guard:
                if self._alive():
                    continue
                with suppress(psycopg.Error):
                    self._connection.close()
                # Veritabanı yeniden başladıysa kilit kimsede değildir; yeniden alınır. Alınamazsa
                # (bu arada başka biri aldıysa) bir sonraki yoklamada yeniden denenir.
                with suppress(DataStoreUnavailableError, psycopg.Error):
                    connection = self._owner._connect()  # noqa: SLF001 - aynı modül
                    if _try_lock(connection, self._key):
                        self._connection = connection
                    else:
                        connection.close()

    def _alive(self) -> bool:
        if self._connection.closed:
            return False
        try:
            self._connection.execute("SELECT 1")
        except psycopg.Error:
            return False
        return True


def _try_lock(connection: psycopg.Connection[tuple[object, ...]], key: str) -> bool:
    row = connection.execute("SELECT pg_try_advisory_lock(hashtext(%s))", (key,)).fetchone()
    return bool(row and row[0])


def _record(row: tuple[object, ...] | None) -> RunRecord | None:
    if row is None:
        return None
    started, finished, status, items, message = row
    if not isinstance(started, datetime) or not isinstance(finished, datetime | None):
        raise DataStoreError("job_runs zaman sütunları beklenen türde değil.")
    return RunRecord(
        started_at=started,
        finished_at=finished,
        status=RunStatus(str(status)),
        items=int(str(items)),
        message=None if message is None else str(message),
    )

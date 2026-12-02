"""PostgreSQL bağlantısı ve hata çevirisi (tüm depolar için ortak)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg

from tayers_analysis.shared.application.errors import DataStoreError, DataStoreUnavailableError


@contextmanager
def transaction(dsn: str, action: str, connect_timeout_s: int = 5) -> Iterator[psycopg.Connection]:
    """Tek işlemlik bağlantı; hata olursa işlem geri alınır ve uygulama hatasına çevrilir.

    ``action`` hata mesajında kullanılır ("yerleşimler kaydedilemedi" gibi).
    """
    try:
        with (
            psycopg.connect(dsn, connect_timeout=connect_timeout_s) as connection,
            connection.transaction(),
        ):
            yield connection
    except psycopg.OperationalError as error:
        raise DataStoreUnavailableError(
            f"Veritabanına bağlanılamadı ya da bağlantı koptu: {error}"
        ) from error
    except psycopg.Error as error:
        raise DataStoreError(f"{action}: {error}") from error

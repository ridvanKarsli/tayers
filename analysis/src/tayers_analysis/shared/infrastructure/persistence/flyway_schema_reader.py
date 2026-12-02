"""Flyway geçmiş tablosundan şema sürümünü okuyan PostgreSQL adaptörü.

:class:`~tayers_analysis.application.ports.SchemaVersionReader` portunu uygular.
psycopg hatalarını application katmanının hatalarına çevirir; üst katmanlar
sürücüye bağımlı olmaz.
"""

from typing import Final

import psycopg
from psycopg import errors as pg_errors

from tayers_analysis.shared.application.errors import (
    DataStoreError,
    DataStoreUnavailableError,
    SchemaNotInitializedError,
)
from tayers_analysis.shared.domain.schema import SchemaVersion

# Başarısız ve "repeatable" (sürümsüz) migration'lar hariç, en son uygulanan sürüm.
_LATEST_VERSION_SQL: Final = """
    SELECT version
      FROM flyway_schema_history
     WHERE success AND version IS NOT NULL
     ORDER BY installed_rank DESC
     LIMIT 1
"""


_NOT_INITIALIZED_MESSAGE: Final = (
    "Veritabanında şema bulunamadı. Şemanın sahibi backend'dir: "
    "önce `docker compose up backend` ile backend'i bir kez başlatın."
)


class PostgresFlywaySchemaReader:
    """``flyway_schema_history`` tablosunu okur."""

    def __init__(self, dsn: str, connect_timeout_s: int = 5) -> None:
        self._dsn = dsn
        self._connect_timeout_s = connect_timeout_s

    def read_current_version(self) -> SchemaVersion:
        """En son başarılı migration'ın sürümünü döndürür."""
        try:
            with (
                psycopg.connect(self._dsn, connect_timeout=self._connect_timeout_s) as connection,
                connection.cursor() as cursor,
            ):
                cursor.execute(_LATEST_VERSION_SQL)
                row = cursor.fetchone()
        except pg_errors.UndefinedTable as error:
            raise SchemaNotInitializedError(_NOT_INITIALIZED_MESSAGE) from error
        except psycopg.OperationalError as error:
            raise DataStoreUnavailableError(
                f"Veritabanına bağlanılamadı ({_redact(self._dsn)}): {error}"
            ) from error
        except psycopg.Error as error:  # Yetki vb. diğer sürücü hataları
            raise DataStoreError(f"Şema sürümü okunamadı: {error}") from error

        if row is None:
            raise SchemaNotInitializedError(_NOT_INITIALIZED_MESSAGE)
        return SchemaVersion.parse(str(row[0]))


def _redact(dsn: str) -> str:
    """Hata mesajlarında parolayı gizler: user:secret@host -> user:***@host."""
    scheme, separator, rest = dsn.partition("://")
    if not separator or "@" not in rest:
        return dsn
    credentials, host = rest.rsplit("@", 1)
    user = credentials.split(":", 1)[0]
    return f"{scheme}://{user}:***@{host}"

"""``ArchiveRegistry`` portunun PostgreSQL uygulaması (``data_versions`` tablosu).

Tablo backend'deki Flyway migration'ı ile oluşturulur; burada yalnızca veri yazılır.
"""

from datetime import datetime
from typing import Final

import psycopg

from tayers_analysis.archive.application.catalog import ArchivedFile
from tayers_analysis.archive.application.prune_archive import StoredCopy
from tayers_analysis.archive.domain.archive import ArchiveEntry
from tayers_analysis.shared.application.errors import DataStoreError, DataStoreUnavailableError

_FIND_BY_CHECKSUM_SQL: Final = """
    SELECT file_path FROM data_versions
     WHERE source = %s AND checksum = %s AND removed_at IS NULL
     ORDER BY downloaded_at
     LIMIT 1
"""


# Yolun son parçası (dosya adı) eşleşir; LIKE kullanılmaz çünkü adlarda "_" joker karakterdir.
_FIND_LATEST_BY_NAME_SQL: Final = """
    SELECT file_path FROM data_versions
     WHERE source = %s AND regexp_replace(file_path, '^.*/', '') = %s AND removed_at IS NULL
     ORDER BY downloaded_at DESC
     LIMIT 1
"""


# Her dosya adının en son arşivlenen sürümü.
_LATEST_FILES_SQL: Final = """
    SELECT DISTINCT ON (regexp_replace(file_path, '^.*/', ''))
           file_path, checksum, downloaded_at
      FROM data_versions
     WHERE source = %s AND removed_at IS NULL
     ORDER BY regexp_replace(file_path, '^.*/', ''), downloaded_at DESC, id DESC
"""


# (source, checksum) benzersizdir. Eşzamanlı ikinci kayıt eklenmez; RETURNING boş döner.
# Aynı içerik daha önce saklama kuralıyla silindiyse kayıt yeni dosyayla yeniden canlanır.
_INSERT_SQL: Final = """
    INSERT INTO data_versions (source, file_path, downloaded_at, checksum, license)
    VALUES (%s, %s, %s, %s, %s)
    ON CONFLICT (source, checksum) DO UPDATE
       SET file_path = EXCLUDED.file_path, downloaded_at = EXCLUDED.downloaded_at,
           removed_at = NULL
     WHERE data_versions.removed_at IS NOT NULL
    RETURNING id
"""


_COPIES_SQL: Final = """
    SELECT file_path, checksum, downloaded_at FROM data_versions
     WHERE source = %s AND removed_at IS NULL
     ORDER BY downloaded_at DESC, id DESC
"""


_MARK_REMOVED_SQL: Final = """
    UPDATE data_versions SET removed_at = greatest(%s, downloaded_at)
     WHERE source = %s AND checksum = %s AND removed_at IS NULL
    RETURNING id
"""


class PostgresArchiveRegistry:
    """Arşiv kayıtlarını ``data_versions`` tablosunda tutar."""

    def __init__(self, dsn: str, connect_timeout_s: int = 5) -> None:
        self._dsn = dsn
        self._connect_timeout_s = connect_timeout_s

    def find_path_by_checksum(self, source: str, checksum: str) -> str | None:
        """Aynı içeriğin ilk kaydının yolu."""
        row = self._fetch_one(_FIND_BY_CHECKSUM_SQL, (source, checksum))
        return None if row is None else str(row[0])

    def find_latest_path_by_name(self, source: str, file_name: str) -> str | None:
        """Bu adla arşivlenmiş en son dosyanın yolu."""
        row = self._fetch_one(_FIND_LATEST_BY_NAME_SQL, (source, file_name))
        return None if row is None else str(row[0])

    def latest_files(self, source: str) -> list[ArchivedFile]:
        """Kaynağın her dosya adı için en son arşivlenen sürüm."""
        try:
            with (
                psycopg.connect(self._dsn, connect_timeout=self._connect_timeout_s) as connection,
                connection.cursor() as cursor,
            ):
                cursor.execute(_LATEST_FILES_SQL, (source,))
                rows = cursor.fetchall()
        except psycopg.OperationalError as error:
            raise DataStoreUnavailableError(f"Veritabanına bağlanılamadı: {error}") from error
        except psycopg.Error as error:
            raise DataStoreError(f"Arşiv kaydı okunamadı: {error}") from error
        return [ArchivedFile(source, str(path), str(checksum), at) for path, checksum, at in rows]

    def record(self, entry: ArchiveEntry) -> bool:
        """Kaydı ekler; aynı içerik zaten kayıtlıysa ``False``."""
        row = self._fetch_one(
            _INSERT_SQL,
            (
                entry.source,
                str(entry.file_path),
                entry.downloaded_at,
                entry.checksum,
                entry.license,
            ),
        )
        return row is not None

    def copies(self, source: str) -> list[StoredCopy]:
        """Diskte duran (kaldırılmamış) kopyalar, en yeni önce."""
        try:
            with (
                psycopg.connect(self._dsn, connect_timeout=self._connect_timeout_s) as connection,
                connection.cursor() as cursor,
            ):
                cursor.execute(_COPIES_SQL, (source,))
                rows = cursor.fetchall()
        except psycopg.OperationalError as error:
            raise DataStoreUnavailableError(f"Veritabanına bağlanılamadı: {error}") from error
        except psycopg.Error as error:
            raise DataStoreError(f"Arşiv kaydı okunamadı: {error}") from error
        return [StoredCopy(source, str(path), str(checksum), at) for path, checksum, at in rows]

    def mark_removed(self, source: str, checksum: str, at: datetime) -> None:
        """Kopyayı kaldırıldı olarak işaretler."""
        self._fetch_one(_MARK_REMOVED_SQL, (at, source, checksum))

    def _fetch_one(self, sql: str, params: tuple[object, ...]) -> tuple[object, ...] | None:
        try:
            with (
                psycopg.connect(self._dsn, connect_timeout=self._connect_timeout_s) as connection,
                connection.cursor() as cursor,
            ):
                cursor.execute(sql, params)
                return cursor.fetchone()
        except psycopg.OperationalError as error:
            raise DataStoreUnavailableError(f"Veritabanına bağlanılamadı: {error}") from error
        except psycopg.Error as error:
            raise DataStoreError(f"Arşiv kaydı işlenemedi: {error}") from error

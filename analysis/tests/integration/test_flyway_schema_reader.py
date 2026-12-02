"""PostgresFlywaySchemaReader'ın gerçek PostgreSQL ile testi.

``TAYERS_TEST_DB_DSN`` ortam değişkeni tanımlı değilse atlanır. Her test kendi
geçici şemasında (schema) çalışır ve sonunda onu siler; veritabanını kirletmez.
"""

import os
import uuid
from collections.abc import Iterator

import psycopg
import pytest

from tayers_analysis.shared.application.errors import (
    DataStoreError,
    DataStoreUnavailableError,
    SchemaNotInitializedError,
)
from tayers_analysis.shared.infrastructure.persistence.flyway_schema_reader import (
    PostgresFlywaySchemaReader,
    _redact,
)

TEST_DSN = os.environ.get("TAYERS_TEST_DB_DSN")

pytestmark = pytest.mark.integration

requires_db = pytest.mark.skipif(TEST_DSN is None, reason="TAYERS_TEST_DB_DSN tanımlı değil")

_CREATE_HISTORY = """
    CREATE TABLE flyway_schema_history (
        installed_rank INT PRIMARY KEY,
        version        VARCHAR(50),
        description    VARCHAR(200) NOT NULL,
        success        BOOLEAN NOT NULL
    )
"""


@pytest.fixture
def isolated_dsn() -> Iterator[str]:
    """Yalnızca bu teste ait boş bir PostgreSQL şemasını işaret eden DSN."""
    assert TEST_DSN is not None
    schema = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(TEST_DSN, autocommit=True) as connection:
        connection.execute(f'CREATE SCHEMA "{schema}"')
    try:
        yield f"{TEST_DSN}{'&' if '?' in TEST_DSN else '?'}options=-csearch_path%3D{schema}"
    finally:
        with psycopg.connect(TEST_DSN, autocommit=True) as connection:
            connection.execute(f'DROP SCHEMA "{schema}" CASCADE')


def _seed(dsn: str, rows: list[tuple[int, str | None, bool]]) -> None:
    with psycopg.connect(dsn, autocommit=True) as connection:
        connection.execute(_CREATE_HISTORY)
        with connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO flyway_schema_history VALUES (%s, %s, 'test', %s)", rows
            )


@requires_db
def test_reads_latest_successful_version(isolated_dsn: str) -> None:
    _seed(isolated_dsn, [(1, "1", True), (2, "1.1", True), (3, "2", False), (4, None, True)])

    version = PostgresFlywaySchemaReader(isolated_dsn).read_current_version()

    assert str(version) == "1.1"


@requires_db
def test_missing_history_table_means_not_initialized(isolated_dsn: str) -> None:
    with pytest.raises(SchemaNotInitializedError, match="backend"):
        PostgresFlywaySchemaReader(isolated_dsn).read_current_version()


@requires_db
def test_empty_history_means_not_initialized(isolated_dsn: str) -> None:
    _seed(isolated_dsn, [])

    with pytest.raises(SchemaNotInitializedError):
        PostgresFlywaySchemaReader(isolated_dsn).read_current_version()


@requires_db
def test_query_failure_is_translated_to_data_store_error(isolated_dsn: str) -> None:
    # Bozuk tablo: `success` metin olduğu için sorgu (WHERE success) her kullanıcıda hata verir.
    # Yetki kaldırmak kullanılmaz: CI'daki test kullanıcısı süper kullanıcıdır, yetki denetlenmez.
    with psycopg.connect(isolated_dsn, autocommit=True) as connection:
        connection.execute(
            "CREATE TABLE flyway_schema_history "
            "(installed_rank INT, version VARCHAR(50), success TEXT)"
        )
        connection.execute("INSERT INTO flyway_schema_history VALUES (1, '1', 'evet')")

    with pytest.raises(DataStoreError, match="okunamadı"):
        PostgresFlywaySchemaReader(isolated_dsn).read_current_version()


def test_unreachable_database_raises_and_hides_password() -> None:
    reader = PostgresFlywaySchemaReader(
        "postgresql://tayers:gizli@127.0.0.1:1/tayers", connect_timeout_s=1
    )

    with pytest.raises(DataStoreUnavailableError) as error:
        reader.read_current_version()

    assert "gizli" not in str(error.value)
    assert "tayers:***@127.0.0.1:1/tayers" in str(error.value)


@pytest.mark.parametrize(
    ("dsn", "expected"),
    [
        ("postgresql://u:p@h:5432/d", "postgresql://u:***@h:5432/d"),
        ("postgresql://u@h/d", "postgresql://u:***@h/d"),
        ("postgresql://h/d", "postgresql://h/d"),
        ("host=h dbname=d", "host=h dbname=d"),
    ],
)
def test_redact(dsn: str, expected: str) -> None:
    assert _redact(dsn) == expected

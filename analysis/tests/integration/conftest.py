"""Entegrasyon testlerinin ortak düzeneği: güncel şemanın kurulu olduğu geçici PostgreSQL şeması.

Backend'in migration dosyaları (V1, V2, ...) sürüm sırasıyla, her teste özel geçici bir şemada
çalıştırılır; böylece analiz
motorunun yazdığı satırlar Flyway'in kurduğu tabloların kısıtlarına birebir uyar mı, sınanır.
``TAYERS_TEST_DB_DSN`` tanımlı değilse bu testler atlanır.
"""

import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

from tests.conftest import REPO_ROOT

TEST_DSN = os.environ.get("TAYERS_TEST_DB_DSN")
MIGRATIONS_DIR = REPO_ROOT / "backend/src/main/resources/db/migration"


def _migrations() -> list[Path]:
    """Flyway sırası: ``V{n}__`` önekindeki sayıya göre."""
    return sorted(
        MIGRATIONS_DIR.glob("V*__*.sql"), key=lambda path: int(path.name[1:].split("__")[0])
    )


@pytest.fixture
def schema_dsn() -> Iterator[str]:
    """Güncel şemanın kurulu olduğu, yalnızca bu teste ait PostgreSQL şeması."""
    assert TEST_DSN is not None
    schema = f"test_{uuid.uuid4().hex[:12]}"
    # PostGIS eklentisi public'te kalır; tablolar test şemasında oluşur.
    dsn = f"{TEST_DSN}{'&' if '?' in TEST_DSN else '?'}options=-csearch_path%3D{schema},public"
    with psycopg.connect(TEST_DSN, autocommit=True) as connection:
        connection.execute(f'CREATE SCHEMA "{schema}"')
    try:
        with psycopg.connect(dsn, autocommit=True) as connection:
            for migration in _migrations():
                connection.execute(migration.read_text(encoding="utf-8"))
        yield dsn
    finally:
        with psycopg.connect(TEST_DSN, autocommit=True) as connection:
            connection.execute(f'DROP SCHEMA "{schema}" CASCADE')

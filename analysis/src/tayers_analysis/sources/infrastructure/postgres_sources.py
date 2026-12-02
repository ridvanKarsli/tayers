"""PostgreSQL kaynak tabloları (D-080).

* ``PostgresSourceTables``: ``source_boundaries`` ve ``source_tuik_settlements`` tablolarını tek
  işlemde yeniler ve ``source_loads``'a hangi dosyalardan yüklendiklerini yazar.
* ``PostgresBoundarySource``: ``BoundarySource`` portu; bir ilin sınırlarını okur.
* ``PostgresRegisteredSettlementSource``: bir ilin en son yıla ait TÜİK kayıtlarını okur.

Tablolar boşsa okuyucular hangi komutun çalıştırılacağını söyler.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from shapely import wkb

from tayers_analysis.shared.application.errors import ConfigurationError
from tayers_analysis.shared.application.ports import AdminBoundaries, Boundary
from tayers_analysis.shared.infrastructure.geo.boundaries import ShapelyBoundary
from tayers_analysis.shared.infrastructure.persistence.connection import transaction
from tayers_analysis.sources.application.ports import SourceTable
from tayers_analysis.sources.domain.boundaries import BoundaryRecord
from tayers_analysis.sources.domain.households import HouseholdSize
from tayers_analysis.sources.domain.tuik import RegisteredSettlement, SettlementKind

_RUN_LOAD: Final = "Önce: tayers load-sources"


_RECORD_LOAD_SQL: Final = """
    INSERT INTO source_loads (source, checksums, row_count, loaded_at)
    VALUES (%s, %s, %s, now())
    ON CONFLICT (source) DO UPDATE
       SET checksums = EXCLUDED.checksums, row_count = EXCLUDED.row_count,
           loaded_at = EXCLUDED.loaded_at
"""


class PostgresSourceTables:
    """Kaynak tablolarına yazar."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def province_names(self) -> list[str]:
        """Sınır tablosundaki iller (ada göre)."""
        with transaction(self._dsn, "İller okunamadı") as connection:
            rows = connection.execute(
                "SELECT name FROM source_boundaries WHERE level = 'province' ORDER BY name"
            ).fetchall()
        return [str(row[0]) for row in rows]

    def latest_tuik_year(self) -> int | None:
        """Kaynak tablosundaki en son TÜİK yılı."""
        with transaction(self._dsn, "TÜİK yılı okunamadı") as connection:
            row = connection.execute("SELECT max(year) FROM source_tuik_settlements").fetchone()
        return None if row is None or row[0] is None else int(row[0])

    def loaded_checksums(self, source: SourceTable) -> tuple[str, ...] | None:
        """Son yüklemenin dosya özetleri (sıralı)."""
        with transaction(self._dsn, "Kaynak tablosu durumu okunamadı") as connection:
            row = connection.execute(
                "SELECT checksums FROM source_loads WHERE source = %s", (source.value,)
            ).fetchone()
        return None if row is None else tuple(sorted(row[0]))

    def replace_boundaries(
        self, records: Sequence[BoundaryRecord], checksums: tuple[str, ...]
    ) -> int:
        """``source_boundaries`` tablosunu yeniler."""
        with transaction(self._dsn, "Sınırlar kaynak tablosuna yazılamadı") as connection:
            connection.execute("DELETE FROM source_boundaries")
            with connection.cursor().copy(
                "COPY source_boundaries (level, province, name, geom) FROM STDIN"
            ) as copy:
                for r in records:
                    copy.write_row((r.level.value, r.province, r.name, f"SRID=4326;{r.wkt}"))
            connection.execute(
                _RECORD_LOAD_SQL, (SourceTable.BOUNDARIES.value, list(checksums), len(records))
            )
        return len(records)

    def replace_tuik(
        self, records: Sequence[RegisteredSettlement], checksums: tuple[str, ...]
    ) -> int:
        """``source_tuik_settlements`` tablosunu yeniler."""
        with transaction(self._dsn, "TÜİK kayıtları kaynak tablosuna yazılamadı") as connection:
            connection.execute("DELETE FROM source_tuik_settlements")
            with connection.cursor().copy(
                "COPY source_tuik_settlements "
                "(year, tuik_code, province, district, name, kind, population) FROM STDIN"
            ) as copy:
                for r in records:
                    copy.write_row(
                        (
                            r.year,
                            r.tuik_code,
                            r.province,
                            r.district,
                            r.name,
                            r.kind.value,
                            r.population,
                        )
                    )
            connection.execute(
                _RECORD_LOAD_SQL, (SourceTable.TUIK.value, list(checksums), len(records))
            )
        return len(records)

    def replace_households(self, sizes: Sequence[HouseholdSize], checksums: tuple[str, ...]) -> int:
        """``source_household_sizes`` tablosunu yeniler (D-091)."""
        with transaction(self._dsn, "Hanehalkı büyüklükleri yazılamadı") as connection:
            connection.execute("DELETE FROM source_household_sizes")
            with connection.cursor().copy(
                "COPY source_household_sizes (year, province, average_size) FROM STDIN"
            ) as copy:
                for size in sizes:
                    copy.write_row((size.year, size.province, size.average_size))
            connection.execute(
                _RECORD_LOAD_SQL, (SourceTable.HOUSEHOLDS.value, list(checksums), len(sizes))
            )
        return len(sizes)

    def latest_household_year(self) -> int | None:
        """Hanehalkı tablosundaki en son yıl."""
        with transaction(self._dsn, "Hanehalkı yılı okunamadı") as connection:
            row = connection.execute("SELECT max(year) FROM source_household_sizes").fetchone()
        return None if row is None or row[0] is None else int(row[0])

    def unmatched_districts(self) -> list[tuple[str, str]]:
        """TÜİK'in en son yılında olup sınır tablosunda bulunmayan (il, ilçe) çiftleri."""
        with transaction(self._dsn, "Kaynak tabloları karşılaştırılamadı") as connection:
            rows = connection.execute(
                """
                SELECT DISTINCT t.province, t.district
                  FROM source_tuik_settlements t
                 WHERE t.year = (SELECT max(year) FROM source_tuik_settlements)
                   AND NOT EXISTS (
                       SELECT 1 FROM source_boundaries b
                        WHERE b.level = 'district' AND b.province = t.province
                          AND b.name = t.district)
                 ORDER BY 1, 2
                """
            ).fetchall()
        return [(province, district) for province, district in rows]


class PostgresBoundarySource:
    """``BoundarySource`` portu: bir ilin sınırları kaynak tablosundan."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def read_province(self, province: str, search_buffer_m: float) -> AdminBoundaries:
        """İlin sınırı ve ilçeleri."""
        with transaction(self._dsn, "Sınırlar okunamadı") as connection:
            rows = connection.execute(
                "SELECT level, name, ST_AsBinary(geom) FROM source_boundaries "
                "WHERE province = %s ORDER BY level, name",
                (province,),
            ).fetchall()
        province_boundary: Boundary | None = None
        districts: dict[str, Boundary] = {}
        for level, name, geometry in rows:
            boundary = ShapelyBoundary(wkb.loads(bytes(geometry)), search_buffer_m)
            if level == "province":
                province_boundary = boundary
            else:
                districts[name] = boundary
        if province_boundary is None:
            raise ConfigurationError(
                f"'{province}' ilinin sınırı kaynak tablosunda yok (il adı yanlış ya da sınırlar "
                f"yüklenmedi). {_RUN_LOAD}"
            )
        if not districts:
            raise ConfigurationError(f"'{province}' ilinin ilçe sınırı kaynak tablosunda yok.")
        return AdminBoundaries(province, province_boundary, districts)


class PostgresRegisteredSettlementSource:
    """Bir ilin en son yıla ait TÜİK kayıtları (``RegisteredSettlementSource`` portu)."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def registered(self, province: str) -> list[RegisteredSettlement]:
        """İlin kayıtları, TÜİK koduna göre sıralı; il yoksa boş liste."""
        with transaction(self._dsn, "TÜİK kayıtları okunamadı") as connection:
            rows = connection.execute(
                """
                SELECT tuik_code, year, province, district, name, kind, population
                  FROM source_tuik_settlements
                 WHERE province = %s
                   AND year = (SELECT max(year) FROM source_tuik_settlements)
                 ORDER BY kind, tuik_code
                """,
                (province,),
            ).fetchall()
        return [
            RegisteredSettlement(code, year, prov, district, name, SettlementKind(kind), pop)
            for code, year, prov, district, name, kind, pop in rows
        ]


class PostgresHouseholdSizes:
    """``HouseholdSizes`` portu: ilin en son yıldaki ortalama hanehalkı büyüklüğü (D-091)."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._cache: dict[str, float] | None = None

    def average_size(self, province: str) -> float | None:
        """İlin en son yıldaki değeri; tabloda yoksa ``None``."""
        if self._cache is None:
            with transaction(self._dsn, "Hanehalkı büyüklükleri okunamadı") as connection:
                rows = connection.execute(
                    "SELECT DISTINCT ON (province) province, average_size "
                    "FROM source_household_sizes ORDER BY province, year DESC"
                ).fetchall()
            self._cache = {str(p): float(v) for p, v in rows}
        return self._cache.get(province)

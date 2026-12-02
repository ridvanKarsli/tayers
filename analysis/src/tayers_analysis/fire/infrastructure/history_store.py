"""``FireHistoryStore`` portunun PostgreSQL/PostGIS uygulaması (``historical_fires``).

Mesafe sorguları önce geometri dizinini (GiST) kullanan kaba bir derece süzgecinden, sonra
``geography`` ile metre cinsinden kesin kontrolden geçer; Türkiye'nin milyonlarca tespiti
arasında il başına sorgu saniyeler sürer.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from typing import Final

from tayers_analysis.fire.application.ports import FireDetection
from tayers_analysis.fire.domain.history import HistoryWindow
from tayers_analysis.fire.domain.series import ProductSpan
from tayers_analysis.shared.application.errors import PublishHeldError
from tayers_analysis.shared.infrastructure.persistence.connection import transaction

_LOAD_NAME: Final = "historical_fires"  # source_loads satırı (D-080 ile aynı kayıt).

# Derece süzgeci: metre → enlemdeki boylam derecesi (yukarı yuvarlanmış, kesin kontrol ayrıca).
_DEGREES: Final = "%(radius)s / (111320.0 * greatest(cos(radians(ST_Y(s.point))), 0.01)) * 1.05"


_PROVINCE_SETTLEMENTS: Final = """
    FROM settlements s
    JOIN admin_areas p ON p.id = s.province_id AND p.level = 'province'
"""


_DETECTIONS_SQL: Final = f"""
    SELECT s.id, count(f.id)
    {_PROVINCE_SETTLEMENTS}
    LEFT JOIN historical_fires f
           ON f.source = 'firms'
          AND f.date >= %(start)s AND f.date < %(end)s
          AND EXISTS (
              SELECT 1 FROM unnest(%(products)s::text[], %(froms)s::date[], %(tos)s::date[])
                         AS span(product, since, until)
               WHERE f.product = span.product AND f.date >= span.since AND f.date < span.until
          )
          AND ST_DWithin(f.geom, s.footprint, {_DEGREES})
          AND ST_DWithin(f.geom::geography, s.footprint::geography, %(radius)s)
     WHERE p.name = %(province)s
     GROUP BY s.id
"""


_BURNED_SQL: Final = f"""
    SELECT s.id, coalesce(sum(f.area_ha), 0)
    {_PROVINCE_SETTLEMENTS}
    LEFT JOIN historical_fires f
           ON f.source = 'effis'
          AND f.date >= %(start)s AND f.date < %(end)s
          AND ST_DWithin(f.geom, s.footprint, {_DEGREES})
          AND ST_DWithin(f.geom::geography, s.footprint::geography, %(radius)s)
     WHERE p.name = %(province)s
     GROUP BY s.id
"""


class PostgresFireHistoryStore:
    """Geçmiş yangınları yazar ve yerleşim çevresinde sayar."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def replace_firms(
        self, product: str, detections: Iterable[FireDetection], minimum: int = 0
    ) -> int:
        """Ürünün kayıtlarını tek işlemde siler ve ``COPY`` ile yeniden yazar.

        ``minimum``'dan az satır yazılırsa işlem geri alınır (kalite kapısı).
        """
        written = 0
        with transaction(self._dsn, "Geçmiş yangınlar kaydedilemedi") as connection:
            connection.execute(
                "DELETE FROM historical_fires WHERE source = 'firms' AND product = %s", (product,)
            )
            with (
                connection.cursor() as cursor,
                cursor.copy(
                    "COPY historical_fires (source, product, date, geom) FROM STDIN"
                ) as copy,
            ):
                for detection in detections:
                    point = detection.point
                    copy.write_row(
                        (
                            "firms",
                            product,
                            detection.day,
                            f"SRID=4326;POINT({point.lon} {point.lat})",
                        )
                    )
                    written += 1
            if written < minimum:
                raise PublishHeldError(
                    [
                        f"{product} tespit sayısı {minimum} altına düştü ({written}); "
                        "eksik indirme olabilir, eski kayıtlar korundu"
                    ]
                )
        # Yeni yüklenen milyonlarca satırın istatistiği olmadan planlayıcı dizini kullanmaz
        # (mesafe sorgusu saniyeler yerine dakikalar sürer).
        with transaction(self._dsn, "Geçmiş yangın istatistikleri güncellenemedi") as connection:
            connection.execute("ANALYZE historical_fires")
        return written

    def count(self, product: str) -> int:
        """Ürünün yüklü tespit sayısı."""
        with transaction(self._dsn, "Geçmiş yangınlar okunamadı") as connection:
            row = connection.execute(
                "SELECT count(*) FROM historical_fires WHERE source = 'firms' AND product = %s",
                (product,),
            ).fetchone()
        return int(row[0]) if row else 0

    def loaded_version(self) -> str | None:
        """``source_loads``'taki FIRMS yükleme sürümü."""
        with transaction(self._dsn, "Yükleme kaydı okunamadı") as connection:
            row = connection.execute(
                "SELECT checksums[1] FROM source_loads WHERE source = %s", (_LOAD_NAME,)
            ).fetchone()
        return None if row is None else str(row[0])

    def record_version(self, version: str, rows: int) -> None:
        """Yükleme sürümünü ``source_loads``'a yazar (kaynak tablolarıyla aynı kayıt)."""
        with transaction(self._dsn, "Yükleme kaydı yazılamadı") as connection:
            connection.execute(
                "INSERT INTO source_loads (source, checksums, row_count, loaded_at) "
                "VALUES (%s, ARRAY[%s], %s, clock_timestamp()) "
                "ON CONFLICT (source) DO UPDATE SET checksums = EXCLUDED.checksums, "
                "row_count = EXCLUDED.row_count, loaded_at = EXCLUDED.loaded_at",
                (_LOAD_NAME, version, rows),
            )

    def loaded_range(self, products: Sequence[str]) -> tuple[date, date] | None:
        """Ürünlerin yüklenmiş tespitlerinin ilk ve son günü."""
        with transaction(self._dsn, "Geçmiş yangınlar okunamadı") as connection:
            row = connection.execute(
                "SELECT min(date), max(date) FROM historical_fires "
                "WHERE source = 'firms' AND product = ANY(%s)",
                (list(products),),
            ).fetchone()
        if row is None or row[0] is None:
            return None
        return row[0], row[1]

    def detections_near(
        self, province: str, radius_m: float, window: HistoryWindow, spans: Sequence[ProductSpan]
    ) -> dict[int, int]:
        """Yerleşim kimliği → pencere içinde, her ürünün kendi aralığındaki tespit sayısı."""
        parameters = _parameters(province, radius_m, window) | {
            "products": [span.product for span in spans],
            "froms": [span.start or date.min for span in spans],
            "tos": [span.end or date.max for span in spans],
        }
        with transaction(self._dsn, "Geçmiş yangınlar okunamadı") as connection:
            rows = connection.execute(_DETECTIONS_SQL, parameters).fetchall()
        return {int(settlement): int(count) for settlement, count in rows}

    def burned_area_near(
        self, province: str, radius_m: float, window: HistoryWindow
    ) -> Mapping[int, float] | None:
        """EFFIS yanmış alanlarının toplamı; hiç EFFIS kaydı yoksa ``None``."""
        with transaction(self._dsn, "Yanmış alanlar okunamadı") as connection:
            available = connection.execute(
                "SELECT EXISTS (SELECT 1 FROM historical_fires WHERE source = 'effis')"
            ).fetchone()
            if not available or not available[0]:
                return None
            rows = connection.execute(
                _BURNED_SQL, _parameters(province, radius_m, window)
            ).fetchall()
        return {int(settlement): float(area) for settlement, area in rows}


def _parameters(province: str, radius_m: float, window: HistoryWindow) -> dict[str, object]:
    return {"province": province, "radius": radius_m, "start": window.start, "end": window.end}

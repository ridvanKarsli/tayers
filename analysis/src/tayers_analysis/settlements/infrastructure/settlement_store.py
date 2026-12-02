"""``SettlementStore`` portunun PostgreSQL/PostGIS uygulaması.

Bir ilin yerleşimleri tek işlemde değiştirilir: ya hepsi yazılır ya hiçbiri (D-084).

* **Kimlik kararlıdır:** yerleşim TÜİK kimliğiyle (tür + kod), TÜİK'te olmayan mezra OSM
  kimliğiyle eşlenir; yeniden eşleştirmede aynı yerleşim aynı satırda (aynı ``id``) güncellenir.
  Sayfa adresleri değişmez.
* **Sonuçlar silinmez:** kalan yerleşimlerin çekirdek motor ve yangın sonuçları yerinde kalır;
  sonraki hesap onları yeni girdilerle değiştirene kadar (dakikalar) eski sonuç görünür. Yalnızca
  artık var olmayan yerleşimler sonuçlarıyla birlikte silinir.
* İlin hangi girdilerden eşleştirildiği ``province_results``'a aynı işlemde yazılır.
* **İl sınırındaki OSM yerleri (D-095):** il, sınırının biraz dışındaki yerleri de arar; aynı OSM
  yeri iki ilde birden kaydedilmek istenebilir. TÜİK kaydı mezradan üstündür:
  - Bu ilin mezrası başka ilde kayıtlı bir yerse mezra yazılmaz (yer zaten temsil ediliyor).
  - Bu ilin TÜİK yerleşimi başka ilde mezra olarak kayıtlı bir yere eşleştiyse o mezra
    (sonuçlarıyla) silinir; yer TÜİK yerleşimi olarak bu ile geçer.
  - İki ilin TÜİK yerleşimi aynı yere eşleştiyse (D-097) adı birebir tutan, bulanık eşleşene
    üstündür; ikisi de aynıysa yer hangi ilin sınırı içindeyse o ilindir. Kaybeden yerleşim
    yazılmaz ya da (öteki ildeyse) sonuçlarıyla silinir; o il için "eşleşmeyen" olur.
  Sonuç hangi ilin önce hesaplandığına bağlı değildir.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

import psycopg

from tayers_analysis.settlements.application.ports import SettlementRecord
from tayers_analysis.settlements.domain.settlement import MatchStatus
from tayers_analysis.shared.application.errors import DataStoreError
from tayers_analysis.shared.application.ports import AdminBoundaries
from tayers_analysis.shared.infrastructure.persistence.connection import transaction

_UPSERT_AREA_SQL: Final = """
    INSERT INTO admin_areas (level, name, parent_id, geom)
    VALUES (%s, %s, %s, ST_Multi(ST_GeomFromText(%s, 4326)))
    ON CONFLICT ON CONSTRAINT uq_admin_areas_name DO UPDATE SET geom = EXCLUDED.geom
    RETURNING id
"""


_EXISTING_SQL: Final = """
    SELECT id, tuik_kind, tuik_code, osm_id FROM settlements WHERE province_id = %s
"""


# Artık var olmayan yerleşimler: önce onlardan hesaplanmış sonuçlar silinir.
_DELETE_GONE_SQL: Final = (
    "DELETE FROM settlement_access WHERE settlement_id = ANY(%s)",
    "DELETE FROM fire_exposure WHERE settlement_id = ANY(%s)",
    "DELETE FROM settlements WHERE id = ANY(%s)",
)


# OSM kimliği yerleşimler arasında yer değiştirebilir (benzersizlik kısıtı satır satır denetlenir).
_CLEAR_OSM_SQL: Final = "UPDATE settlements SET osm_id = NULL WHERE id = ANY(%s)"


_UPDATE_SETTLEMENT_SQL: Final = """
    UPDATE settlements SET
        name = %s, province_id = %s, district_id = %s, osm_id = %s, tuik_code = %s,
        tuik_kind = %s, match_status = %s, is_rural = %s,
        point = ST_SetSRID(ST_MakePoint(%s, %s), 4326),
        footprint = ST_Multi(ST_GeomFromText(%s, 4326)),
        pop_registered = %s, households_est = %s, buildings_count = %s
     WHERE id = %s
"""


_INSERT_SETTLEMENT_SQL: Final = """
    INSERT INTO settlements (
        name, province_id, district_id, osm_id, tuik_code, tuik_kind, match_status, is_rural,
        point, footprint, pop_registered, households_est, buildings_count
    ) VALUES (
        %s, %s, %s, %s, %s, %s, %s, %s,
        ST_SetSRID(ST_MakePoint(%s, %s), 4326), ST_Multi(ST_GeomFromText(%s, 4326)),
        %s, %s, %s
    )
"""


_VERSION_SQL: Final = """
    INSERT INTO province_results (stage, province, version, row_count, updated_at)
    VALUES ('settlements', %s, %s, %s, now())
    ON CONFLICT (stage, province) DO UPDATE
       SET version = EXCLUDED.version, row_count = EXCLUDED.row_count,
           updated_at = EXCLUDED.updated_at
"""


# Başka illerde aynı OSM yerini kullanan yerleşimler.
_CLAIMS_SQL: Final = """
    SELECT s.id, s.osm_id, s.tuik_code IS NULL, s.match_status
      FROM settlements s JOIN admin_areas p ON p.id = s.province_id
     WHERE s.osm_id = ANY(%s) AND s.province_id <> %s
"""


_Identity = tuple[str, str]


class PostgresSettlementStore:
    """İl sınırlarını ve yerleşimleri saklar."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def version(self, province: str) -> str | None:
        """İlin son eşleştirmesinin girdi sürümü."""
        with transaction(self._dsn, "Eşleştirme sürümü okunamadı") as connection:
            row = connection.execute(
                "SELECT version FROM province_results WHERE stage = 'settlements' "
                "AND province = %s",
                (province,),
            ).fetchone()
        return None if row is None else str(row[0])

    def count(self, province: str) -> int:
        """İlin kayıtlı yerleşim sayısı."""
        with transaction(self._dsn, "Yerleşimler okunamadı") as connection:
            row = connection.execute(
                "SELECT count(*) FROM settlements s JOIN admin_areas p "
                "ON p.id = s.province_id AND p.level = 'province' WHERE p.name = %s",
                (province,),
            ).fetchone()
        return int(row[0]) if row else 0

    def replace_province(
        self,
        boundaries: AdminBoundaries,
        settlements: Sequence[SettlementRecord],
        version: str = "",
    ) -> int:
        """Sınırları günceller, ilin yerleşimlerini kimliklerini koruyarak tek işlemde yeniler."""
        unknown = {s.district for s in settlements} - set(boundaries.districts)
        if unknown:
            raise DataStoreError(f"Sınırı olmayan ilçeye yerleşim yazılamaz: {sorted(unknown)}")
        try:
            with transaction(self._dsn, "Yerleşimler kaydedilemedi") as connection:
                province_id = _upsert(
                    connection,
                    "province",
                    boundaries.province,
                    None,
                    boundaries.province_boundary.wkt,
                )
                district_ids = {
                    name: _upsert(connection, "district", name, province_id, boundary.wkt)
                    for name, boundary in sorted(boundaries.districts.items())
                }
                settlements = _resolve_border_claims(
                    connection, settlements, province_id, boundaries
                )
                existing = connection.execute(_EXISTING_SQL, (province_id,)).fetchall()
                assigned = _assign_ids(settlements, existing)
                kept = [i for i in assigned if i is not None]
                gone = [int(row[0]) for row in existing if int(row[0]) not in set(kept)]
                for statement in _DELETE_GONE_SQL:
                    connection.execute(statement, (gone,))
                connection.execute(_CLEAR_OSM_SQL, (kept,))
                with connection.cursor() as cursor:
                    cursor.executemany(
                        _UPDATE_SETTLEMENT_SQL,
                        [
                            (*_row(s, province_id, district_ids[s.district]), settlement_id)
                            for s, settlement_id in zip(settlements, assigned, strict=True)
                            if settlement_id is not None
                        ],
                    )
                    cursor.executemany(
                        _INSERT_SETTLEMENT_SQL,
                        [
                            _row(s, province_id, district_ids[s.district])
                            for s, settlement_id in zip(settlements, assigned, strict=True)
                            if settlement_id is None
                        ],
                    )
                written = len(settlements)
                connection.execute(_VERSION_SQL, (boundaries.province, version, written))
        except DataStoreError as error:
            cause = error.__cause__
            if isinstance(cause, psycopg.errors.UniqueViolation):
                raise DataStoreError(
                    f"{boundaries.province}: bir OSM yeri ya da TÜİK kodu başka bir ilde zaten "
                    f"kayıtlı (il sınırına yakın köy). Ayrıntı: {cause.diag.message_detail}"
                ) from error
            raise
        return written


def _resolve_border_claims(
    connection: psycopg.Connection[tuple[object, ...]],
    settlements: Sequence[SettlementRecord],
    province_id: int,
    boundaries: AdminBoundaries,
) -> list[SettlementRecord]:
    """Başka ilde kayıtlı OSM yerlerini D-095/D-097 kuralıyla çözer; yazılacakları döndürür."""
    claims = connection.execute(
        _CLAIMS_SQL, ([s.osm_id for s in settlements], province_id)
    ).fetchall()
    if not claims:
        return list(settlements)
    theirs = {int(str(row[1])): row for row in claims}
    kept: list[SettlementRecord] = []
    removed: list[int] = []
    for settlement in settlements:
        claim = theirs.get(settlement.osm_id)
        if claim is None:
            kept.append(settlement)
            continue
        their_id, _, their_is_hamlet, their_status = claim
        if settlement.tuik_code is None:
            continue  # Mezra: yer başka ilde zaten temsil ediliyor.
        if their_is_hamlet or _wins(settlement, MatchStatus(str(their_status)), boundaries):
            removed.append(int(str(their_id)))
            kept.append(settlement)
    for statement in _DELETE_GONE_SQL:
        connection.execute(statement, (removed,))
    return kept


def _wins(ours: SettlementRecord, their_status: MatchStatus, boundaries: AdminBoundaries) -> bool:
    """İki ilin TÜİK yerleşimi aynı yerde: birebir ad bulanıktan, sonra sınırın içi üstündür."""
    if ours.match_status is not their_status:
        return ours.match_status is MatchStatus.EXACT
    return boundaries.province_boundary.contains(ours.point)


def _assign_ids(
    settlements: Sequence[SettlementRecord], existing: Sequence[tuple[object, ...]]
) -> list[int | None]:
    """Her yeni kayda mevcut satırın kimliği (yoksa ``None``).

    TÜİK kaydı TÜİK kimliğiyle, TÜİK karşılığı olmayan mezra (yalnızca TÜİK'siz satırlar
    arasında) OSM kimliğiyle eşlenir. Bir satır en fazla bir kayda verilir.
    """
    by_tuik: dict[_Identity, int] = {}
    by_osm: dict[int, int] = {}
    for settlement_id, kind, code, osm_id in existing:
        if code is not None:
            by_tuik[(str(kind), str(code))] = int(str(settlement_id))
        elif osm_id is not None:
            by_osm[int(str(osm_id))] = int(str(settlement_id))
    used: set[int] = set()
    assigned: list[int | None] = []
    for record in settlements:
        if record.tuik_code is not None and record.tuik_kind is not None:
            found = by_tuik.get((record.tuik_kind.value, record.tuik_code))
        else:
            found = by_osm.get(record.osm_id)
        if found is not None and found in used:
            found = None
        if found is not None:
            used.add(found)
        assigned.append(found)
    return assigned


def _upsert(
    connection: psycopg.Connection, level: str, name: str, parent_id: int | None, wkt: str
) -> int:
    row = connection.execute(_UPSERT_AREA_SQL, (level, name, parent_id, wkt)).fetchone()
    if row is None:  # pragma: no cover - RETURNING her zaman satır döndürür.
        raise DataStoreError(f"{name} sınırı kaydedilemedi.")
    return int(row[0])


def _row(record: SettlementRecord, province_id: int, district_id: int) -> tuple[object, ...]:
    return (
        record.name,
        province_id,
        district_id,
        record.osm_id,
        record.tuik_code,
        record.tuik_kind.value if record.tuik_kind is not None else None,
        record.match_status.value,
        record.is_rural,
        record.point.lon,
        record.point.lat,
        record.footprint.wkt,
        record.pop_registered,
        record.households_est,
        record.footprint.buildings_count,
    )

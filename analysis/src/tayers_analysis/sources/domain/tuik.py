"""TÜİK ADNKS kaydı: nüfusu kayıtlı köy ya da mahalle (kaynak verisi, D-080).

TÜİK köyleri ve mahalleleri ayrı numaralandırır: 675 numaralı köy ile 675 numaralı mahalle farklı
yerlerdir (Türkiye genelinde 2.731 kod iki türde de geçer, 187'si aynı ilde). Bu yüzden kaydın
kimliği tür + koddur (``key``, D-082); yalnızca koda göre tekilleştirmek kayıt kaybettirir.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class SettlementKind(StrEnum):
    """TÜİK'teki idari birim türü."""

    VILLAGE = "köy"
    NEIGHBOURHOOD = "mahalle"


@dataclass(frozen=True, slots=True)
class RegisteredSettlement:
    """TÜİK ADNKS'de nüfusu kayıtlı bir köy ya da mahalle."""

    tuik_code: str
    year: int
    province: str
    district: str
    name: str
    kind: SettlementKind
    population: int

    @property
    def key(self) -> str:
        """Türkiye genelinde tekil kimlik: ``köy:675``, ``mahalle:197797``."""
        return tuik_key(self.kind, self.tuik_code)

    def __post_init__(self) -> None:
        if not self.tuik_code.isdigit():
            raise ValueError(f"TÜİK kodu yalnızca rakamdan oluşmalı: {self.tuik_code!r}")
        if self.population < 0:
            raise ValueError(f"Nüfus negatif olamaz: {self.tuik_code}")
        if not (self.province and self.district and self.name):
            raise ValueError(f"İl, ilçe ve ad boş olamaz: {self.tuik_code}")


def tuik_key(kind: SettlementKind, code: str) -> str:
    """TÜİK kaydının tür + kod kimliği."""
    return f"{kind.value}:{code}"

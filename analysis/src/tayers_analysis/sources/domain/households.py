"""İl başına ortalama hanehalkı büyüklüğü (TÜİK ADNKS; D-091).

Köy ve mahalle bazında hane sayısı yayımlanmaz; hane tahmini kayıtlı nüfusun ilin ortalama
hanehalkı büyüklüğüne bölünmesidir (D-035). TÜİK bu ortalamayı il il ve yıl yıl verir.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class HouseholdSize:
    """Bir ilin bir yıldaki ortalama hanehalkı büyüklüğü (kişi/hane)."""

    year: int
    province: str
    average_size: float

    def __post_init__(self) -> None:
        if self.average_size <= 0:
            raise ValueError(f"{self.province} {self.year}: hanehalkı büyüklüğü pozitif olmalı.")

"""İl ve ilçe sınırı kaydı (geoBoundaries ADM1/ADM2, D-080)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class BoundaryLevel(StrEnum):
    """İdari düzey."""

    PROVINCE = "province"
    DISTRICT = "district"


@dataclass(frozen=True, slots=True)
class BoundaryRecord:
    """Bir il ya da ilçenin sınırı. İl kaydında ``province`` adın kendisidir."""

    level: BoundaryLevel
    province: str
    name: str
    wkt: str  # MULTIPOLYGON, WGS84

    def __post_init__(self) -> None:
        if not (self.province.strip() and self.name.strip()):
            raise ValueError("Sınır kaydının il ve adı boş olamaz.")
        if self.level is BoundaryLevel.PROVINCE and self.province != self.name:
            raise ValueError(f"İl kaydında il ve ad aynı olmalı: {self.province} / {self.name}")

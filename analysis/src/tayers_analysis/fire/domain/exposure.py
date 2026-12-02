"""Ormanla temas ve çıkış yollarının ormandan geçmesi (Şartname Bölüm 7.3/1-2).

Ölçümler (orman oranı, koridor) altyapıda yapılır; burada yalnızca karar kuralları vardır.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ContactRule:
    """Yerleşim "ormanla temaslı" mı?

    ``min_ratio``: yerleşim alanının çevresindeki (1 km) orman oranı eşiği. Sınıra yakın orman
    (200 m) tek başına yeter.
    """

    min_ratio: float

    def __post_init__(self) -> None:
        if not 0 <= self.min_ratio <= 1:
            raise ValueError("min_ratio 0 ile 1 arasında olmalı.")

    def is_contact(self, surrounding_ratio: float | None, forest_near_edge: bool | None) -> bool:
        """Oran eşiği aşılıyorsa ya da sınıra yakın orman varsa temaslıdır.

        Orman verisi olmayan (``None``) ölçüt temas kanıtı sayılmaz.
        """
        by_ratio = surrounding_ratio is not None and surrounding_ratio >= self.min_ratio
        return by_ratio or forest_near_edge is True


@dataclass(frozen=True, slots=True)
class ExitForest:
    """Bir yerleşimin çıkışlarının ormandan geçme durumu.

    ``best_ratio``: en az ormanlı çıkışın koridor orman oranı (Bölüm 7.3/2: yerleşim için en iyi
    yol kullanılır). ``forest_exits + non_forest_exits`` çıkış sayısına eşittir.
    """

    best_ratio: float | None
    forest_exits: int
    non_forest_exits: int

    @property
    def single_forested_exit(self) -> bool:
        """Tek çıkışı var ve o çıkış ormandan geçiyor (en az "Yüksek" sınıf kuralı)."""
        return self.forest_exits == 1 and self.non_forest_exits == 0


def classify_exits(
    corridor_ratios: Sequence[float | None], forested_min_ratio: float
) -> ExitForest:
    """Her çıkışın koridor oranından ormanlı/ormansız sayısı.

    Orman verisi olmayan koridor ormanlı sayılmaz (kanıt yok); en iyi oran bilinenlerden seçilir.
    """
    if not 0 <= forested_min_ratio <= 1:
        raise ValueError("forested_min_ratio 0 ile 1 arasında olmalı.")
    known = [ratio for ratio in corridor_ratios if ratio is not None]
    forested = sum(1 for ratio in known if ratio >= forested_min_ratio)
    return ExitForest(
        best_ratio=min(known) if known else None,
        forest_exits=forested,
        non_forest_exits=len(corridor_ratios) - forested,
    )

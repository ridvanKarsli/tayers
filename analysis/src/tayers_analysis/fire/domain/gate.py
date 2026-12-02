"""Yangın sonuçlarının kalite kapısı (D-083).

Otomatik güncelleme yeni sonucu yayımlamadan önce ilin yayımlanmış sonucuyla karşılaştırır. Yeni
veri gerçekçi bir günde birkaç yerleşimin sınıfını değiştirir; ilin büyük bölümünün birden
değişmesi ya da puanlanan yerleşimlerin azalması bozuk veya eksik bir girdiye işarettir. O zaman
yeni sonuç yazılmaz, eskisi yerinde kalır.

İlk hesapta (önceki sonuç yok) ve ayar sürümü değiştiğinde karşılaştırılacak sonuç olmadığından
kapı açıktır: o değişiklik zaten bilinçli bir karardır.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ChangeGate:
    """Risk sınıfı değişimi ve puanlanan yerleşim düşüşü eşikleri (0-1 arası paylar)."""

    max_class_change_ratio: float
    max_scored_drop_ratio: float

    def reasons(self, previous: Mapping[int, str], current: Mapping[int, str]) -> list[str]:
        """Kapıyı geçemeyen gerekçeler; boşsa sonuç yayımlanabilir."""
        if not previous:
            return []
        reasons = []
        changed = sum(
            1 for key, risk in previous.items() if key in current and current[key] != risk
        )
        change_ratio = changed / len(previous)
        if change_ratio > self.max_class_change_ratio:
            reasons.append(
                f"risk sınıfı değişen yerleşim payı %{change_ratio * 100:.1f} "
                f"(sınır %{self.max_class_change_ratio * 100:.0f}; {changed}/{len(previous)})"
            )
        drop_ratio = max(0, len(previous) - len(current)) / len(previous)
        if drop_ratio > self.max_scored_drop_ratio:
            reasons.append(
                f"puanlanan yerleşim {len(previous)} → {len(current)} "
                f"(düşüş sınırı %{self.max_scored_drop_ratio * 100:.0f})"
            )
        return reasons

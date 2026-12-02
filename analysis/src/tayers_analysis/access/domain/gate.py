"""Çekirdek motor sonuçlarının kalite kapısı (D-084).

Yeni OSM verisi gerçekçi bir günde birkaç yerleşimin bağımsız çıkış sayısını değiştirir (yeni yol,
kapanan yol). İlin büyük bölümünün birden değişmesi ya da değerlendirilen yerleşimlerin azalması
bozuk ya da eksik bir girdiye (ör. OSM'de toplu silme, yarım indirme) işarettir; o zaman yeni sonuç
yazılmaz, yayımlanmış sonuç yerinde kalır. Önceki sonuç yoksa kapı açıktır.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ExitChangeGate:
    """Bağımsız çıkış sayısı değişimi ve değerlendirilen yerleşim düşüşü eşikleri (0-1)."""

    max_exit_change_ratio: float
    max_evaluated_drop_ratio: float

    def reasons(
        self, previous: Mapping[int, int | None], current: Mapping[int, int | None]
    ) -> list[str]:
        """Kapıyı geçemeyen gerekçeler; boşsa sonuç yayımlanabilir."""
        evaluated = {key: exits for key, exits in previous.items() if exits is not None}
        if not evaluated:
            return []
        reasons = []
        changed = sum(
            1 for key, exits in evaluated.items() if key in current and current[key] != exits
        )
        ratio = changed / len(evaluated)
        if ratio > self.max_exit_change_ratio:
            reasons.append(
                f"bağımsız çıkış sayısı değişen yerleşim payı %{ratio * 100:.1f} "
                f"(sınır %{self.max_exit_change_ratio * 100:.0f}; {changed}/{len(evaluated)})"
            )
        now = sum(1 for exits in current.values() if exits is not None)
        drop = max(0, len(evaluated) - now) / len(evaluated)
        if drop > self.max_evaluated_drop_ratio:
            reasons.append(
                f"değerlendirilen yerleşim {len(evaluated)} → {now} "
                f"(düşüş sınırı %{self.max_evaluated_drop_ratio * 100:.0f})"
            )
        return reasons

"""Disk payı (D-093).

Disk dolarsa veritabanı yazamaz ve çöker (2026-10-31: Colima diski doldu, veritabanı gece boyu
açılıp kapandı). Zamanlayıcı her turdan önce diskleri ölçer; boş yer eşiğin altındaysa o turda
iş başlatmaz ve nedenini yazar. Yer açılınca kendiliğinden devam eder.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

_GB = 1024**3


@dataclass(frozen=True, slots=True)
class DiskUsage:
    """Bir diskin ölçümü."""

    label: str  # Kullanıcıya gösterilen ad (ör. "Docker diski").
    free_bytes: int
    total_bytes: int

    @property
    def free_gb(self) -> float:
        """Boş yer (GB)."""
        return self.free_bytes / _GB

    def describe(self) -> str:
        """``Docker diski: 24,8 / 39,1 GB boş`` biçiminde satır."""
        return f"{self.label}: {_gb(self.free_bytes)} / {_gb(self.total_bytes)} GB boş"


def low_disks(usages: Sequence[DiskUsage], min_free_gb: float) -> list[DiskUsage]:
    """Boş yeri eşiğin altında kalan diskler."""
    return [usage for usage in usages if usage.free_gb < min_free_gb]


def _gb(value: int) -> str:
    return f"{value / _GB:.1f}".replace(".", ",")

"""Rapor dosyaları için ortak yardımcılar."""

from __future__ import annotations

from typing import Final

_ASCII: Final = str.maketrans("çğıİöşüÇĞÖŞÜâîû", "cgiiosucgosuaiu")


def province_slug(province: str) -> str:
    """Dosya adı için il adı: ``Muğla`` → ``mugla``."""
    text = province.translate(_ASCII).lower()
    return "-".join("".join(c if c.isalnum() else " " for c in text).split())

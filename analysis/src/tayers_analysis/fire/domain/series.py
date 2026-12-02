"""Uydu serisi: aynı algılayıcının ardışık uyduları tek bir kesintisiz sayıma bağlanır (D-088).

Aynı yangını aynı gün birden çok uydu görür; uydular toplanırsa sayım şişer. Seri sıralı bir ürün
listesidir (ör. VIIRS: Suomi NPP → NOAA-20). Her ürün, sıradaki ürünün ilk gününe kadar sayılır;
son ürün bugüne kadar. Bir ürünün hızlı (NRT) eşi aynı aralıkta sayılır (yüklemede zaten SP'nin
bittiği günden sonrasıyla sınırlıdır). Sıradaki ürün henüz yüklenmemişse önceki ürün sürer.

Devir günü ayardan değil yüklenmiş veriden okunur: yeni uydu yüklendiği an devir kendiliğinden
olur, eski uydu kapandığında seri kesilmez.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class ProductSpan:
    """Ürünün sayıldığı ``[start, end)`` aralığı; ``None`` uç açıktır."""

    product: str
    start: date | None
    end: date | None

    def label(self) -> str:
        """Veri sürümüne giren kısa gösterim."""
        return f"{self.product}[{self.start or '-'}..{self.end or '-'})"


def series_spans(
    series: Sequence[str],
    near_real_time_of: Callable[[str], str | None],
    first_day: Callable[[str], date | None],
) -> list[ProductSpan]:
    """Serinin her ürünü (ve NRT eşi) için sayım aralığı."""
    loaded = [(product, first_day(product)) for product in series]
    present = [(product, first) for product, first in loaded if first is not None]
    spans: list[ProductSpan] = []
    for index, (product, _) in enumerate(present):
        start = present[index][1] if index > 0 else None
        end = present[index + 1][1] if index + 1 < len(present) else None
        spans.append(ProductSpan(product, start, end))
        if (nrt := near_real_time_of(product)) is not None:
            spans.append(ProductSpan(nrt, start, end))
    return spans


def active_product(series: Sequence[str], first_day: Callable[[str], date | None]) -> str | None:
    """Serinin bugünü sayan ürünü: yüklenmiş son ürün."""
    present = [product for product in series if first_day(product) is not None]
    return present[-1] if present else None

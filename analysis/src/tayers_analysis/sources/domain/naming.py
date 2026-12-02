"""Sınır adlarının TÜİK adlarına çevrilmesi (D-081).

Resmî ad kaynağı TÜİK'tir; yerleşimler TÜİK il/ilçe adıyla kaydedilir. geoBoundaries bazı adları
farklı yazar ve yükleme sırasında TÜİK adına çevrilir:

* Merkez ilçeler: TÜİK "Merkez" der; geoBoundaries "Adıyaman merkez", "Bilecik (merkez)",
  "Rize merkezi", "Ardahan" gibi yazar. Normalleştirilmiş ad il adı, "{il} merkez" ya da
  "{il} merkezi" ise ilçe "Merkez" olur.
* Diğer farklar (İbradi/İbradı, Prince Islands/Adalar) ayar dosyasındaki açık eşleme listesiyle
  çevrilir. Liste koda değil veriye aittir; yeni bir veri sürümünde çıkan fark oraya eklenir.

Çeviriden sonra kalan uyumsuzluklar yüklemede raporlanır (sessizce geçmez).
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace

from tayers_analysis.shared.domain.naming import normalize_settlement_name
from tayers_analysis.sources.domain.boundaries import BoundaryLevel, BoundaryRecord

CENTRAL_DISTRICT = "Merkez"


@dataclass(frozen=True, slots=True)
class BoundaryNaming:
    """Sınır adı eşlemeleri: geoBoundaries adı → TÜİK adı."""

    provinces: Mapping[str, str] = field(default_factory=dict)
    districts: Mapping[tuple[str, str], str] = field(default_factory=dict)  # (TÜİK ili, ad)

    def fingerprint(self) -> str:
        """Eşlemelerin özeti: liste değişince sınırlar yeniden yüklenir."""
        items = sorted(self.provinces.items()) + sorted(
            (f"{p}/{g}", t) for (p, g), t in self.districts.items()
        )
        text = "\n".join(f"{k}={v}" for k, v in items)
        return "adlar:" + hashlib.sha256(text.encode("utf-8")).hexdigest()

    def canonical(self, records: Sequence[BoundaryRecord]) -> list[BoundaryRecord]:
        """Kayıtların TÜİK adlı hâli; aynı ile iki kez düşen ad hata verir."""
        result: list[BoundaryRecord] = []
        seen: set[tuple[BoundaryLevel, str, str]] = set()
        for record in records:
            province = self.provinces.get(record.province, record.province)
            if record.level is BoundaryLevel.PROVINCE:
                name = province
            else:
                name = self.districts.get((province, record.name)) or _central_or_same(
                    province, record.name
                )
            key = (record.level, province, name)
            if key in seen:
                raise ValueError(
                    f"Ad çevirisinden sonra '{province}' içinde '{name}' iki kez çıkıyor; "
                    "eşleme listesini denetleyin."
                )
            seen.add(key)
            result.append(replace(record, province=province, name=name))
        return result


def _central_or_same(province: str, name: str) -> str:
    normalized = normalize_settlement_name(name)
    base = normalize_settlement_name(province)
    central = {base, f"{base} merkez", f"{base} merkezi"}
    return CENTRAL_DISTRICT if normalized in central else name

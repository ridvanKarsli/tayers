"""Konum düzeltmeleri: OSM noktası yerleşimin bugünkü yerini göstermiyorsa (D-076).

OSM'deki yer noktası bazen eski yerde kalır. Örneğin kömür ocağı yüzünden taşınan bir köyün
noktası maden sahasında durur. Böyle yerleşimlerde çıkış ve risk hesabı yanlış yerde yapılır.
Düzeltme, TÜİK koduna bağlı, gerekçesi ve kaynağı yazılı bir ayar kaydıdır; kodla değil veriyle
yapılır, sürümlenir ve raporda listelenir.

Güvenlik: düzeltme yalnızca eşleşmiş bir yerleşime uygulanır ve noktayı en fazla
``max_shift_m`` kadar kaydırabilir. Yazım hatasıyla başka ile ya da denize taşınan nokta
sessizce kabul edilmez; hata verir.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from tayers_analysis.settlements.domain.settlement import SettlementKind, SettlementMatch
from tayers_analysis.shared.domain.geo import Coordinate
from tayers_analysis.sources.domain.tuik import tuik_key


@dataclass(frozen=True, slots=True)
class LocationOverride:
    """Bir yerleşimin elle doğrulanmış konumu."""

    tuik_code: str
    kind: SettlementKind  # Köy ve mahalle kodları ayrı numaralanır (D-082).
    location: Coordinate
    reason: str
    source: str

    def __post_init__(self) -> None:
        if not self.tuik_code.strip():
            raise ValueError("Konum düzeltmesinin TÜİK kodu boş olamaz.")
        if not self.reason.strip() or not self.source.strip():
            raise ValueError(
                f"{self.tuik_code}: konum düzeltmesinin gerekçesi ve kaynağı yazılmalı."
            )


@dataclass(frozen=True, slots=True)
class AppliedOverride:
    """Uygulanan düzeltme ve eski noktadan uzaklığı."""

    override: LocationOverride
    match: SettlementMatch
    original: Coordinate
    shift_m: float


class LocationOverrideError(ValueError):
    """Düzeltme bu ilin verisiyle uyuşmuyor."""


def apply_overrides(
    matches: Sequence[SettlementMatch],
    overrides: Iterable[LocationOverride],
    max_shift_m: float,
) -> tuple[Mapping[str, Coordinate], tuple[AppliedOverride, ...]]:
    """Bu ilin eşleşmelerine uyan düzeltmeler: TÜİK kimliği (tür + kod) → yeni nokta.

    Başka ilin TÜİK koduna ait düzeltmeler yok sayılır (ayar dosyası bütün iller için ortaktır).
    Kod bu ilde var ama eşleşmemişse ya da kayma sınırı aşılıyorsa ``LocationOverrideError``.
    """
    by_key = {m.registered.key: m for m in matches}
    seen: set[str] = set()
    points: dict[str, Coordinate] = {}
    applied: list[AppliedOverride] = []
    for override in overrides:
        key = tuik_key(override.kind, override.tuik_code)
        if key in seen:
            raise LocationOverrideError(
                f"{override.tuik_code}: aynı yerleşime iki konum düzeltmesi."
            )
        seen.add(key)
        match = by_key.get(key)
        if match is None:
            continue
        if match.place is None:
            raise LocationOverrideError(
                f"{override.tuik_code} ({match.registered.name}): yerleşim eşleşmedi; "
                "konum düzeltmesi yalnızca eşleşmiş yerleşime uygulanır."
            )
        original = match.place.location
        shift = original.distance_m(override.location)
        if shift > max_shift_m:
            raise LocationOverrideError(
                f"{override.tuik_code} ({match.registered.name}): nokta {shift / 1000:.1f} km "
                f"kayıyor; sınır {max_shift_m / 1000:.1f} km. Koordinatı denetleyin."
            )
        points[key] = override.location
        applied.append(AppliedOverride(override, match, original, round(shift)))
    return points, tuple(applied)

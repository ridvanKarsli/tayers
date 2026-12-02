"""Güvenli bölge seçimi ve gevşetme kademeleri (Şartname Bölüm 7.2/4-5).

Güvenli düğüm: yerleşime en az ``min_distance_m`` uzakta, çevresindeki orman oranı eşiğin
altında ve bağlayıcı yola (``connecting_road_classes``) bağlı yol düğümü. Hedef kümesi, sıkı
(≤ %10) ve gevşetilmiş (≤ %20) eşiği sağlayan **bütün** düğümlerdir; kademe adı yalnızca sıkı
düğüm bulunup bulunmadığını söyler (D-073: kademeler birbirini dışlasaydı yeni bir hedef
eklemek başka yönlerdeki hedefleri düşürebilirdi). Hiçbiri yoksa ilçe merkezine yakın
trunk/primary düğümleri kabul edilir. Yine yoksa yerleşim puanlanmaz ("değerlendirilemedi").
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum


class SafeZoneTier(StrEnum):
    """Kullanılan kademe (``settlement_access.safe_zone_status``)."""

    STRICT = "strict"
    RELAXED = "relaxed"
    DISTRICT = "district"
    NONE = "none"


@dataclass(frozen=True, slots=True)
class SafeZoneCandidate:
    """Alt graftaki bir aday düğüm. ``forest_ratio`` bilinmiyorsa ``None``."""

    node: int
    distance_m: float
    forest_ratio: float | None
    on_connecting_road: bool
    on_district_fallback_road: bool
    near_district_center: bool


@dataclass(frozen=True, slots=True)
class SafeZoneRules:
    """Eşikler (``config.yaml → safe_zone``)."""

    min_distance_m: float
    max_forest_ratio: float
    relaxed_max_forest_ratio: float

    def __post_init__(self) -> None:
        if self.relaxed_max_forest_ratio < self.max_forest_ratio:
            raise ValueError("Gevşetilmiş orman eşiği sıkı eşikten küçük olamaz.")


@dataclass(frozen=True, slots=True)
class SafeZone:
    """Seçilen kademe ve hedef düğümleri."""

    tier: SafeZoneTier
    nodes: frozenset[int]


def select_safe_zone(candidates: Iterable[SafeZoneCandidate], rules: SafeZoneRules) -> SafeZone:
    """Hedef düğümler ve kademe (D-073)."""
    far = [c for c in candidates if c.distance_m >= rules.min_distance_m]
    measured = [
        (c.node, c.forest_ratio) for c in far if c.on_connecting_road and c.forest_ratio is not None
    ]
    strict = frozenset(node for node, ratio in measured if ratio < rules.max_forest_ratio)
    relaxed = frozenset(node for node, ratio in measured if ratio < rules.relaxed_max_forest_ratio)
    if relaxed:
        return SafeZone(SafeZoneTier.STRICT if strict else SafeZoneTier.RELAXED, relaxed)
    district = frozenset(
        c.node for c in far if c.on_district_fallback_road and c.near_district_center
    )
    if district:
        return SafeZone(SafeZoneTier.DISTRICT, district)
    return SafeZone(SafeZoneTier.NONE, frozenset())

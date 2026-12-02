"""Çıkış sayısının bağımsız denetimi (D-075).

Motorun düğüm-ayrık çıkış sayısı, ham OSM'den sayılan "yerleşim sınırını kesen yol" sayısıyla
karşılaştırılır. Sayım motorun grafiğini kullanmaz; bu yüzden graf kurma, kaynak/hedef seçimi ve
akış hesabındaki bir hata burada görünür. Kurallar Muğla kontrolünden türetildi
(docs/verification/mugla_cikis_kontrolu_2026-10-31.md).

Konum denetimi (D-077, D-078): gerçek bir yerleşimin merkezinde ya bir yol (toprak yol dahil) ya
da yerleşik alan izi (bina, konut alanı) vardır. İkisi de yoksa nokta büyük olasılıkla yanlış
yerdedir (eski köy yeri, maden sahası, ıssız yayla). Yalnızca yolların toprak olması konum kuşkusu
değildir: OSM'de köy içi yollar sıkça ``track`` etiketlidir (Muğla: Dereköy, Çatak) ve bu durum
zaten çıkış yolunun stabilize payında görünür. Bayrak çıkış sayısından bağımsızdır.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


@dataclass(frozen=True, slots=True)
class RoadCrossings:
    """Ham OSM'de yerleşim alanının sınırını kesen yollar.

    ``boundary_crossings``: sınırın kesilme sayısı (köyün içinden geçen bir yol iki kez keser);
    ``major_ways`` / ``minor_ways``: track ve service dışı / içi yol (way) sayısı;
    ``roads_near_center``: merkez noktasının yakınından geçen yol sayısı (toprak yol dahil);
    ``built_near_center``: merkezin yakınındaki bina ve konut alanı sayısı.
    """

    boundary_crossings: int
    major_ways: int
    minor_ways: int
    roads_near_center: int
    built_near_center: int


class AuditFlag(StrEnum):
    """Denetim bayrakları (``access_check_{il}.csv``)."""

    EXITS_EXCEED_CROSSINGS = (
        "CIKIS_KESISIMDEN_FAZLA"  # Mantıken olamaz: motor hatası (D-108: uzak kaynak sayılmaz).
    )
    FEW_EXITS_MANY_ROADS = "AZ_CIKIS_COK_YOL"  # ≤1 çıkış ama ≥3 ana yol: elle bakılmalı.
    MANY_EXITS_FEW_ROADS = (
        "COK_CIKIS_AZ_YOL"  # ≥2 çıkış ama sınır ≤1 kez kesiliyor: elle bakılmalı.
    )
    ONLY_MINOR_ROADS = "YALNIZ_TALI_YOL"  # Çıkışlar yalnızca track/service üzerinden.
    NO_OSM_ROAD = "OSM_YOL_YOK"  # Alanı kesen yol yok; kaynak 1 km'deki en yakın düğüm.
    LOCATION_DOUBT = "KONUM_KUSKULU"  # Merkezin yakınında ne yol ne yapı var (D-078).


_MANY_ROADS = 3
_MULTIPLE_EXITS = 2


def audit_exits(node_disjoint_exits: int | None, crossings: RoadCrossings) -> tuple[AuditFlag, ...]:
    """Motor sayısı ile ham sayımı karşılaştırır.

    Değerlendirilmeyen yerleşimde yalnızca konum denetimi yapılır.
    """
    deserted = crossings.roads_near_center == 0 and crossings.built_near_center == 0
    location = (AuditFlag.LOCATION_DOUBT,) if deserted else ()
    if node_disjoint_exits is None:
        return location
    exits = node_disjoint_exits
    ways = crossings.major_ways + crossings.minor_ways
    flags: list[AuditFlag] = []
    # Alanı hiçbir yol kesmiyorsa kaynak 1 km'deki en yakın düğümdür ve birim kapasitelidir
    # (D-069): tek çıkış tasarım gereğidir, çelişki değil (D-108). İki ve üstü yine çelişkidir.
    from_nearest_node = ways == 0 and exits <= 1
    if exits > crossings.boundary_crossings and not from_nearest_node:
        flags.append(AuditFlag.EXITS_EXCEED_CROSSINGS)
    if exits <= 1 and crossings.major_ways >= _MANY_ROADS:
        flags.append(AuditFlag.FEW_EXITS_MANY_ROADS)
    if exits >= _MULTIPLE_EXITS and crossings.boundary_crossings <= 1:
        flags.append(AuditFlag.MANY_EXITS_FEW_ROADS)
    if exits >= _MULTIPLE_EXITS and crossings.major_ways == 0:
        flags.append(AuditFlag.ONLY_MINOR_ROADS)
    if ways == 0:
        flags.append(AuditFlag.NO_OSM_ROAD)
    return (*flags, *location)


def roads_unmapped(node_disjoint_exits: int | None, flags: tuple[AuditFlag, ...]) -> bool:
    """Çıkış sayıldı ama alanın içinden yol geçmiyor: çıkış en yakın yoldan sayıldı (D-108).

    Konumu kuşkulu yerleşimde zaten daha güçlü bir uyarı gösterilir; orada konmaz.
    """
    return (
        node_disjoint_exits is not None
        and AuditFlag.NO_OSM_ROAD in flags
        and AuditFlag.LOCATION_DOUBT not in flags
    )


def is_inconsistent(flags: tuple[AuditFlag, ...]) -> bool:
    """Motorla ham sayımın çeliştiği (elle bakılsa da açıklanamayacak) durum."""
    return AuditFlag.EXITS_EXCEED_CROSSINGS in flags

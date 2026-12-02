"""Yerleşim kavramları: TÜİK kaydı, OpenStreetMap yer noktası ve eşleşme sonucu."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from tayers_analysis.shared.domain.geo import Coordinate
from tayers_analysis.sources.domain.tuik import RegisteredSettlement, SettlementKind

__all__ = [
    "LocatedPlace",
    "MatchStatus",
    "OsmElement",
    "OsmPlace",
    "RegisteredSettlement",
    "SettlementKind",
    "SettlementMatch",
]


class OsmElement(StrEnum):
    """OpenStreetMap öğe türü."""

    NODE = "node"
    WAY = "way"


@dataclass(frozen=True, slots=True)
class OsmPlace:
    """OpenStreetMap'te ``place=*`` etiketli bir nokta ya da alan (alanın ağırlık merkezi).

    ``name`` birincil addır (``name`` etiketi); ``aliases`` diğer ad etiketleridir
    (``alt_name``, ``old_name`` …). Yalnızca takma adla tutan eşleşme bulanık sayılır.
    """

    element: OsmElement
    element_id: int
    place_type: str
    name: str
    location: Coordinate
    aliases: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.element_id <= 0:
            raise ValueError(f"OSM kimliği pozitif olmalı: {self.element_id}")
        if not self.name.strip():
            raise ValueError(f"Adı olmayan yer eşleştirilemez: {self.element}/{self.element_id}")

    @property
    def osm_id(self) -> int:
        """Tek sütunda saklanabilen kimlik: düğümler pozitif, yollar negatif.

        Düğüm ve yol kimlikleri OSM'de ayrı sayaçlardır ve çakışabilir; işaret onları ayırır.
        """
        return self.element_id if self.element is OsmElement.NODE else -self.element_id

    @property
    def label(self) -> str:
        """Gösterim için birincil ad."""
        return self.name


class MatchStatus(StrEnum):
    """Eşleşme durumu (``settlements.match_status``)."""

    EXACT = "exact"
    FUZZY = "fuzzy"
    UNMATCHED = "unmatched"


@dataclass(frozen=True, slots=True)
class SettlementMatch:
    """Bir TÜİK kaydının eşleşme sonucu.

    ``outside_district``: Ad birebir tutsa da nokta TÜİK'in bildirdiği ilçenin sınırı dışında
    kaldıysa doğrudur; şartname gereği bu eşleşme bulanık sayılır.
    ``alternatives``: Seçilenle aynı derecede uygun başka aday sayısı (elle kontrol için).
    ``via_alias``: Ad yalnızca OSM'deki takma adla (eski ad, alternatif ad) tuttu.
    """

    registered: RegisteredSettlement
    place: OsmPlace | None
    status: MatchStatus
    name_distance: int | None = None
    outside_district: bool = False
    alternatives: int = 0
    via_alias: bool = False

    def __post_init__(self) -> None:
        if (self.place is None) != (self.status is MatchStatus.UNMATCHED):
            raise ValueError("Eşleşmeyen kaydın yeri olmaz; eşleşenin olmak zorundadır.")


@dataclass(frozen=True, slots=True)
class LocatedPlace:
    """İlçesi belirlenmiş bir OSM yeri (ör. TÜİK'te karşılığı olmayan mezra)."""

    place: OsmPlace
    district: str

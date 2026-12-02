"""Çekirdek motorun (Adım 4) dış dünyayla sözleşmeleri."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from tayers_analysis.access.domain.audit import AuditFlag, RoadCrossings
from tayers_analysis.access.domain.road_network import RoadNetwork
from tayers_analysis.access.domain.safe_zone import SafeZoneTier
from tayers_analysis.shared.application.config import RoadGraph
from tayers_analysis.shared.domain.geo import Coordinate


@dataclass(frozen=True, slots=True)
class RoadData:
    """Yol grafı ve geometrisi. Listeler düğüm/kenar indeksleriyle hizalıdır."""

    network: RoadNetwork
    coordinates: Sequence[Coordinate]  # Düğüm konumları.
    geometries: Sequence[Sequence[Coordinate]]  # Kenar çizgileri (uçlar dahil).
    towns: Mapping[str, Coordinate]  # Normalleştirilmiş ad → kasaba/şehir noktası (ilçe merkezi).
    ignored_ways: int  # Grafa girmeyen sınıflardaki yollar (bilgi için).


class RoadNetworkSource(Protocol):
    """Kesilmiş OSM dosyasından yol grafını kurar."""

    def read(self, path: Path, rules: RoadGraph) -> RoadData:
        """Graf, geometri ve ilçe merkezi adayları."""
        ...


@dataclass(frozen=True, slots=True)
class SourceNodes:
    """Akışın başladığı düğümler ve alanın içinde olup olmadıkları (D-069)."""

    nodes: frozenset[int]
    inside: bool  # True: düğümler yerleşim alanının içinde; False: dışarıdan seçildi.

    def __bool__(self) -> bool:
        return bool(self.nodes)


class NetworkGeometry(Protocol):
    """Yol ağı üzerinde mekânsal sorgular (metre cinsinden)."""

    def source_nodes(self, footprint_wkt: str, max_distance_m: float) -> SourceNodes:
        """Alan içindeki düğümler; yoksa alandan geçen kenarların uçları; yoksa en yakın düğüm."""
        ...

    def nearest_node(
        self, footprint_wkt: str, max_distance_m: float, excluded: frozenset[int]
    ) -> int | None:
        """Alana ``max_distance_m`` içindeki, ``excluded`` dışında kalan en yakın düğüm."""
        ...

    def nodes_within(self, point: Coordinate, radius_m: float) -> dict[int, float]:
        """Noktaya ``radius_m`` içindeki düğümler ve uzaklıkları."""
        ...

    def crossing_roads(self, footprint_wkt: str, buffer_m: float, excluded: frozenset[str]) -> int:
        """Yerleşim alanının ``buffer_m`` tamponunun sınırını kesen yol kenarı sayısı."""
        ...


class NetworkGeometryFactory(Protocol):
    """Yol verisinden mekânsal dizin kurar."""

    def build(self, roads: RoadData) -> NetworkGeometry:
        """Dizin."""
        ...


@dataclass(frozen=True, slots=True)
class SettlementSite:
    """Hesaba girecek yerleşim (``settlements`` tablosundan)."""

    settlement_id: int
    name: str
    district: str
    point: Coordinate
    footprint_wkt: str
    population: int | None
    households: int | None
    is_rural: bool


@dataclass(frozen=True, slots=True)
class ExitPathRecord:
    """``settlement_exit_paths`` satırı: bir bağımsız çıkış yolu, yerleşimden dışarı sırayla."""

    edge_ids: tuple[int, ...]  # road_edges.id
    length_m: float
    track_ratio: float = 0.0  # Uzunluk olarak stabilize/toprak yol payı (D-072).


@dataclass(frozen=True, slots=True)
class AccessRecord:
    """``settlement_access`` satırı. Kimlikler veritabanı kimlikleridir."""

    settlement_id: int
    safe_zone_status: SafeZoneTier
    edge_disjoint_exits: int | None
    node_disjoint_exits: int | None
    ucsb_style_exits: int | None
    worst_single_closure_exits: int | None
    critical_edge_ids: tuple[int, ...]
    critical_node_ids: tuple[int, ...]
    best_path_ids: tuple[int, ...]
    bottleneck_capacity_vph: int | None
    households_per_exit: float | None
    pop_per_lane: float | None
    cova_required_exits: int | None
    cova_deficit: bool | None
    exit_paths: tuple[ExitPathRecord, ...] = ()  # Düğüm-ayrık çıkışlar (yangın modülü kullanır).
    location_doubt: bool = False  # Bağımsız denetimin KONUM_KUSKULU bayrağı (D-079).
    roads_unmapped: bool = False  # Alanın içinden yol geçmiyor; çıkış en yakın yoldan (D-108).


@dataclass(frozen=True, slots=True)
class AccessResults:
    """Bir ilin yazılacak sonuçları ve hangi veri/ayar sürümünden üretildikleri."""

    province: str
    roads: RoadData
    safe_tiers: Mapping[int, SafeZoneTier]  # Düğüm → güvenli sayıldığı en sıkı kademe.
    records: Sequence[AccessRecord]
    data_version: str
    config_version: str


# Önceki ve yeni bağımsız çıkış sayıları (yerleşim kimliği → sayı; değerlendirilemeyen None).
ExitReview = Callable[[Mapping[int, int | None], Mapping[int, int | None]], None]


@dataclass(frozen=True, slots=True)
class AccessState:
    """Bir ilin kayıtlı çekirdek motor sonuçlarının sürümleri.

    ``versions``: yerleşimlerin en son sonuçlarının (veri sürümü, ayar sürümü) çiftleri.
    ``without_result``: sonucu olmayan yerleşim sayısı. ``match_version``: ilin eşleştirme sürümü.
    """

    versions: frozenset[tuple[str, str]]
    without_result: int
    match_version: str | None


class AccessStore(Protocol):
    """Yerleşimleri okur; yol ağını ve sonuçları yazar."""

    def settlements(self, province: str) -> Sequence[SettlementSite]:
        """İlin yerleşimleri (önce ``match-settlements`` çalışmış olmalı)."""
        ...

    def replace_results(self, results: AccessResults, review: ExitReview | None = None) -> int:
        """Yol ağını ve ilin sonuçlarını tek işlemde yeniler; yazılan sonuç sayısı.

        ``review`` verilirse yazmadan önce önceki ve yeni bağımsız çıkış sayılarıyla çağrılır;
        hata verirse (kalite kapısı) işlem geri alınır, yayımlanmış sonuç yerinde kalır.
        """
        ...

    def state(self, province: str) -> AccessState:
        """İlin kayıtlı sonuçlarının sürümleri (güncel mi sorusu için)."""
        ...


def edge_record_id(index: int) -> int:
    """Kenarın ``road_edges.id`` değeri: graf indeksi + 1 (kimlikler 1'den başlar)."""
    return index + 1


def edge_index(record_id: int) -> int:
    """``edge_record_id`` işleminin tersi: kenarın graf indeksi."""
    return record_id - 1


@dataclass(frozen=True, slots=True)
class CriticalRoad:
    """Kapanınca yerleşimi güvenli bölgeden koparan yol parçası (elle denetim için)."""

    osm_way_id: int
    location: Coordinate  # Parçanın orta noktası.
    distance_m: float  # Yerleşim noktasına uzaklık.


@dataclass(frozen=True, slots=True)
class ExitAudit:
    """Bir yerleşimin bağımsız denetimi."""

    crossings: RoadCrossings
    flags: tuple[AuditFlag, ...]
    critical_roads: tuple[CriticalRoad, ...] = ()  # Yakından uzağa.


@dataclass(frozen=True, slots=True)
class AccessSummary:
    """İl özeti."""

    province: str
    settlements: int
    evaluated: int
    by_tier: Mapping[str, int]
    single_exit: int  # Düğüm-ayrık çıkışı 1 olan.
    no_exit: int  # Güvenli bölgesi var ama ulaşamayan.
    cova_deficit: int
    data_version: str
    audit_inconsistent: int = 0  # Motor sayısı ham OSM kesişiminden fazla (D-075).
    audit_to_review: int = 0  # Elle bakılması önerilen (diğer bayraklar).


@dataclass(frozen=True, slots=True)
class AccessReport:
    """Sonuçlar, özet ve bağımsız denetim (raporlama için)."""

    summary: AccessSummary
    sites: Sequence[SettlementSite]
    records: Sequence[AccessRecord]
    audits: Mapping[int, ExitAudit] = field(default_factory=dict)  # yerleşim → denetim


@dataclass(frozen=True, slots=True)
class AuditArea:
    """Denetlenecek yerleşim: alanı ve merkez noktası."""

    footprint_wkt: str
    center: Coordinate


class RoadCrossingCounter(Protocol):
    """Ham OSM'den yerleşim sınırını kesen yolları sayar (bağımsız denetim, D-075)."""

    def count(
        self,
        osm_extract: Path,
        areas: Sequence[AuditArea],
        excluded_classes: frozenset[str],
        center_radius_m: float,
    ) -> Sequence[RoadCrossings]:
        """Her alan için aynı sırayla sayım."""
        ...


class AccessReportWriter(Protocol):
    """Raporu ``reports/`` altına yazar."""

    def write(self, report: AccessReport) -> Sequence[Path]:
        """Yazılan dosyalar."""
        ...

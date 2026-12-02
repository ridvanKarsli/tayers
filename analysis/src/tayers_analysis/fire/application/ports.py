"""Yangın modülünün (Adım 5) dış dünyayla sözleşmeleri."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Protocol

from tayers_analysis.archive.domain.firms import FirmsAvailability
from tayers_analysis.fire.domain.history import HistoryWindow
from tayers_analysis.fire.domain.risk import RiskInputs, RiskScore
from tayers_analysis.fire.domain.series import ProductSpan
from tayers_analysis.shared.application.ports import ForestGrid
from tayers_analysis.shared.domain.geo import Coordinate

# -- Geçmiş yangın kayıtları ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FireDetection:
    """Bir FIRMS bitki örtüsü yangını tespiti."""

    day: date
    point: Coordinate


@dataclass(frozen=True, slots=True)
class FirmsReading:
    """FIRMS dosyasının bir satırı. ``kind``: SP'deki ``type`` sütunu; NRT'de yoktur (``None``)."""

    day: date
    point: Coordinate
    kind: int | None


class FirmsFileReader(Protocol):
    """Arşivdeki FIRMS dosyalarını okur."""

    def read(self, path: Path) -> Iterable[FirmsReading]:
        """Dosyanın bütün satırları (akış halinde)."""
        ...

    def availability(self, path: Path) -> FirmsAvailability:
        """Arşivlenmiş veri kapsamı yanıtı (ürün başına ilk ve son gün)."""
        ...


class FireHistoryStore(Protocol):
    """Geçmiş yangın kayıtları (``historical_fires``)."""

    def replace_firms(
        self, product: str, detections: Iterable[FireDetection], minimum: int = 0
    ) -> int:
        """Ürünün tüm kayıtlarını tek işlemde yeniler; yazılan satır sayısı.

        ``minimum``'dan az satır yazılırsa işlem geri alınır, eski kayıtlar kalır ve
        ``PublishHeldError`` verilir (kalite kapısı, D-083).
        """
        ...

    def count(self, product: str) -> int:
        """Ürünün yüklü tespit sayısı."""
        ...

    def loaded_version(self) -> str | None:
        """Tablonun en son hangi arşiv sürümünden yüklendiği; hiç yüklenmemişse ``None``."""
        ...

    def record_version(self, version: str, rows: int) -> None:
        """Yüklemenin tamamlandığını ve sürümünü kaydeder."""
        ...

    def loaded_range(self, products: Sequence[str]) -> tuple[date, date] | None:
        """Yüklenmiş tespitlerin ilk ve son günü; hiç kayıt yoksa ``None``."""
        ...

    def detections_near(
        self, province: str, radius_m: float, window: HistoryWindow, spans: Sequence[ProductSpan]
    ) -> Mapping[int, int]:
        """İlin her yerleşimi için alanın ``radius_m`` çevresindeki tespit sayısı.

        Her ürün yalnızca kendi aralığında sayılır (uydu serisi, D-088).
        """
        ...

    def burned_area_near(
        self, province: str, radius_m: float, window: HistoryWindow
    ) -> Mapping[int, float] | None:
        """EFFIS yanmış alanlarının toplamı (ha); hiç EFFIS kaydı yüklenmemişse ``None``."""
        ...


# -- Yerleşimler ve ölçümler ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FireSite:
    """Yangın modülüne girecek yerleşim ve çekirdek motor sonucu.

    ``exit_paths``: düğüm-ayrık çıkış yollarının çizgileri, yerleşimden dışarı doğru; en az
    koridor uzunluğu kadar (yol daha kısaysa tamamı). ``node_disjoint_exits`` yoksa yerleşim
    çekirdek motorda değerlendirilememiştir (güvenli bölge ya da yol bağlantısı yok).
    """

    settlement_id: int
    name: str
    district: str
    point: Coordinate
    footprint_wkt: str
    population: int | None
    node_disjoint_exits: int | None
    bottleneck_capacity_vph: int | None
    exit_paths: tuple[tuple[Coordinate, ...], ...]
    access_data_version: str


class ExposureMeter(Protocol):
    """Orman ızgarası üzerinde mekânsal ölçümler (metre cinsinden)."""

    def surrounding_forest_ratio(self, footprint_wkt: str, radius_m: float) -> float | None:
        """Alanın çevresindeki (alan hariç, ``radius_m`` genişliğinde halka) orman oranı."""
        ...

    def forest_near_edge(
        self, footprint_wkt: str, distance_m: float, cell_min_ratio: float
    ) -> bool | None:
        """Alanın sınırına ``distance_m``'den yakın, orman oranı eşiği aşan hücre var mı."""
        ...

    def corridor_forest_ratio(
        self, path: Sequence[Coordinate], length_m: float, width_m: float
    ) -> float | None:
        """Yolun ilk ``length_m`` metresindeki ``width_m`` genişliğinde koridorun orman oranı."""
        ...

    def buffer_area_km2(self, footprint_wkt: str, radius_m: float) -> float:
        """Alanın ``radius_m`` tamponunun yüzölçümü (yangın yoğunluğunun paydası)."""
        ...


class ExposureMeterFactory(Protocol):
    """Orman ızgarasından ölçüm aracı kurar."""

    def build(self, grid: ForestGrid) -> ExposureMeter:
        """Ölçüm aracı."""
        ...


@dataclass(frozen=True, slots=True)
class ExposureRecord:
    """``fire_exposure`` satırının ölçülen kısmı (puan sonra, Türkiye geneli sırayla verilir)."""

    settlement_id: int
    forest_ratio_1km: float | None
    forest_near_edge: bool | None
    forest_contact: bool
    exit_forest_ratio: float | None
    forest_exits: int | None
    non_forest_exits: int | None
    pop_per_capacity: float | None
    fires_10y_count: int
    fires_10y_density: float
    burned_ha_10y: float | None
    # Her çıkış koridorunun orman oranı, çıkış numarası sırasıyla (yerleşim sayfası gösterir).
    exit_forest_ratios: tuple[float | None, ...] = ()

    @property
    def scorable(self) -> bool:
        """Puan verilir mi: ormanla temaslı ve çekirdek motorda değerlendirilmiş."""
        return self.forest_contact and self.non_forest_exits is not None


@dataclass(frozen=True, slots=True)
class ExposureBatch:
    """Bir ilin yazılacak ölçümleri ve hangi veri/ayar sürümünden üretildikleri."""

    province: str
    records: Sequence[ExposureRecord]
    history_cutoff: date
    data_version: str
    config_version: str


Scorer = Callable[[Sequence[RiskInputs]], Mapping[int, RiskScore]]


# Önceki ve yeni risk sınıfları (yerleşim kimliği → sınıf); kapı geçmezse hata verir.
Review = Callable[[Mapping[int, str], Mapping[int, str]], None]


@dataclass(frozen=True, slots=True)
class RescoreResult:
    """Yeniden puanlama sonucu: puanlanan yerleşim sayısı (aynı ayar sürümü) ve puanlar."""

    ranking_population: int
    scores: Mapping[int, RiskScore]


@dataclass(frozen=True, slots=True)
class FireState:
    """Bir ilin kayıtlı sonuçlarının sürümleri.

    ``access_versions``: yerleşimlerin en son çekirdek motor sonuçlarının veri sürümleri.
    ``fire_versions``: en son yangın sonuçlarının (veri sürümü, ayar sürümü, geçmiş kesim günü).
    ``without_fire``: çekirdek motor sonucu olup yangın sonucu olmayan yerleşim sayısı.
    """

    access_versions: frozenset[str]
    fire_versions: frozenset[tuple[str, str, date]]
    without_fire: int


class FireStore(Protocol):
    """Yerleşimleri okur; ölçümleri ve puanları yazar."""

    def sites(self, province: str, path_length_m: float) -> Sequence[FireSite]:
        """İlin yerleşimleri, çekirdek motor sonuçları ve çıkış yollarının ilk kısmı."""
        ...

    def computed_provinces(self) -> Sequence[str]:
        """Çekirdek motor sonucu olan iller (otomatik güncellemenin kapsamı)."""
        ...

    def state(self, province: str) -> FireState:
        """İlin kayıtlı sonuçlarının sürümleri (güncel mi sorusu için)."""
        ...

    def save_and_rescore(
        self, batch: ExposureBatch, scorer: Scorer, review: Review | None = None
    ) -> RescoreResult:
        """İlin ölçümlerini yeniler ve bütün illerin puanlarını aynı işlemde yeniden hesaplar.

        Aynı ayar sürümündeki bütün puanlanabilir yerleşimler ``scorer``'a verilir.

        ``review`` verilirse yazmadan önce ilin önceki ve yeni risk sınıflarıyla çağrılır; hata
        verirse (kalite kapısı) işlem geri alınır, yayımlanmış sonuç yerinde kalır.

        Eşzamanlı iki çalıştırma birbirini beklemelidir; yoksa her biri diğerinin henüz yazılmamış
        satırlarını görmeden sıralama yapar.
        """
        ...


# -- Rapor ------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FireSummary:
    """İl özeti."""

    province: str
    settlements: int
    forest_contact: int
    scored: int
    unscored_contact: int  # Ormanla temaslı ama çekirdek motorda değerlendirilemeyen.
    by_class: Mapping[str, int]
    single_exit: int  # Puanlanan ve tek bağımsız çıkışı olan yerleşim.
    rescored_population: int  # Aynı ayar sürümüyle yeniden puanlanan yerleşim sayısı.
    history_window: HistoryWindow
    history_data_end: date  # FIRMS verisinin bittiği gün (dahil değil).
    firms_products: tuple[str, ...]
    burned_area_available: bool
    data_version: str


@dataclass(frozen=True, slots=True)
class FireReport:
    """Sonuçlar ve özet (raporlama için)."""

    summary: FireSummary
    sites: Sequence[FireSite]
    records: Sequence[ExposureRecord]
    scores: Mapping[int, RiskScore]


class FireReportWriter(Protocol):
    """Raporu ``reports/`` altına yazar."""

    def write(self, report: FireReport) -> Sequence[Path]:
        """Yazılan dosyalar."""
        ...


@dataclass(frozen=True, slots=True)
class FireImportSummary:
    """Geçmiş yangın içe aktarma özeti.

    ``detections``: ürün → yazılan tespit; ``periods``: ürün → ilk ve son dönem;
    ``excluded_static``: NRT ürünü → sabit kaynak yakınında olduğu için sayılmayan tespit;
    ``standard_end``: SP ürünü → standart arşivin son günü (sonrası NRT'den gelir).
    ``loaded`` yanlışsa tablo zaten güncel bulunmuş, hiçbir şey yazılmamıştır.
    """

    loaded: bool
    detections: Mapping[str, int]
    periods: Mapping[str, tuple[str, str]]
    excluded_static: Mapping[str, int]
    standard_end: Mapping[str, date]


# -- Harita karoları (D-104) ---------------------------------------------------------------


class TileSink(Protocol):
    """Üretilen karoların yazıldığı yer."""

    def put(self, z: int, x: int, y: int, png: bytes) -> None:
        """Karoyu ekler (boş karolar hiç eklenmez)."""
        ...


@dataclass(frozen=True, slots=True)
class VegetationInputs:
    """Bitki örtüsü karolarının girdileri (D-100 ile aynı tanım, 10 m'lik çözünürlükte)."""

    worldcover: Sequence[Path]
    forest_classes: Sequence[int]
    corine: Sequence[Path]
    class_weights: Mapping[int, float]  # Boşsa her orman pikseli 1 sayılır.
    missing_weight: float
    corine_pixels_per_degree: int


class TileRenderer(Protocol):
    """Kaynak rasterlerden Web Mercator karoları üretir."""

    def vegetation(
        self, inputs: VegetationInputs, area: tuple[float, float, float, float], sink: TileSink
    ) -> int:
        """Yangına yatkın orman ve maki karoları; yazılan karo sayısı."""
        ...

    def relief(
        self, dem: Sequence[Path], area: tuple[float, float, float, float], sink: TileSink
    ) -> int:
        """Gölgeli kabartma karoları; yazılan karo sayısı."""
        ...


class TileArchive(Protocol):
    """Karo kümelerini saklar (her katman bir dosya)."""

    def version(self, name: str) -> str | None:
        """Kayıtlı kümenin veri sürümü (yoksa ``None``)."""
        ...

    def writing(
        self, name: str, version: str, area: tuple[float, float, float, float]
    ) -> AbstractContextManager[TileSink]:
        """Yeni küme yazar; blok hatasız biterse eskisinin yerine geçer, yoksa atılır."""
        ...

"""Analiz ayarlarının şeması (``config/config.yaml``).

Ayar dosyası, kodda sabit sayı bırakmamak için tüm eşik ve katsayıları tutar
(Şartname Bölüm 7). Bu modül dosyanın *biçimini ve iş kurallarını* tanımlar;
dosyayı okumak ``infrastructure`` katmanının işidir.

Tasarım kararları:

* Bilinmeyen alanlar reddedilir (``extra="forbid"``): yazım hatası olan bir
  anahtar sessizce görmezden gelinmez.
* Tüm modeller değişmezdir (``frozen=True``): ayarlar çalışma sırasında
  değiştirilemez, bu da sonuçların yeniden üretilebilirliğini korur.
* Birden fazla alanı ilgilendiren kurallar (ağırlık toplamı, sınıfların
  0-100 aralığını boşluksuz örtmesi) model doğrulayıcılarında denetlenir.
"""

from __future__ import annotations

import math
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from tayers_analysis.shared.domain.errors import InvalidSchemaVersionError
from tayers_analysis.shared.domain.geo import BoundingBox
from tayers_analysis.shared.domain.schema import SchemaVersion

Ratio = Annotated[float, Field(ge=0.0, le=1.0)]

# CORINE Land Cover sınıf kodları üç basamaklıdır (111 kentsel doku … 523 deniz).
_CORINE_MIN = 100
_CORINE_MAX = 999


PositiveFloat = Annotated[float, Field(gt=0.0)]


PositiveInt = Annotated[int, Field(gt=0)]


NonEmptyStrList = Annotated[list[str], Field(min_length=1)]


_WEIGHT_SUM_TOLERANCE = 1e-9


_SCORE_MIN = 0.0


_SCORE_MAX = 100.0


class _Frozen(BaseModel):
    """Tüm ayar modellerinin ortak tabanı: değişmez ve katı."""

    model_config = ConfigDict(extra="forbid", frozen=True)


ALL_PROVINCES = "*"


class StudyArea(_Frozen):
    """Analizin kapsadığı iller. ``["*"]``: sınır tablosundaki bütün iller (D-090)."""

    provinces: NonEmptyStrList

    @property
    def all_provinces(self) -> bool:
        """Bütün iller mi seçili."""
        return ALL_PROVINCES in self.provinces

    @model_validator(mode="after")
    def _wildcard_is_alone(self) -> Self:
        if self.all_provinces and len(self.provinces) > 1:
            raise ValueError('"*" (tüm iller) başka illerle birlikte yazılamaz.')
        return self


class MatchingAcceptance(_Frozen):
    """TÜİK-OSM eşleştirmesinin kabul eşikleri (Şartname Bölüm 7.1)."""

    min_match_rate: Ratio
    max_fuzzy_error_rate: Ratio
    fuzzy_review_sample_size: PositiveInt
    fuzzy_review_seed: int  # Örneklem her çalıştırmada aynı olsun diye sabittir.


class LocationOverrideSetting(_Frozen):
    """Elle doğrulanmış yerleşim konumu (D-076). Gerekçe ve kaynak zorunludur."""

    tuik_code: Annotated[str, Field(min_length=1)]
    tuik_kind: Literal["köy", "mahalle"]  # Köy ve mahalle kodları ayrı numaralanır (D-082).
    lat: Annotated[float, Field(ge=-90.0, le=90.0)]
    lon: Annotated[float, Field(ge=-180.0, le=180.0)]
    reason: Annotated[str, Field(min_length=10)]
    source: Annotated[str, Field(min_length=5)]


class SettlementMatching(_Frozen):
    """TÜİK ve OpenStreetMap yerleşimlerini eşleştirme ayarları."""

    max_levenshtein_distance: Annotated[int, Field(ge=0)]
    place_types: NonEmptyStrList  # Tercih sırasıyla.
    rural_place_types: NonEmptyStrList
    hamlet_place_types: NonEmptyStrList
    osm_name_tags: NonEmptyStrList
    district_search_buffer_m: Annotated[float, Field(ge=0.0)]
    footprint_building_radius_m: PositiveFloat
    footprint_fallback_buffer_m: PositiveFloat
    footprint_min_buildings: Annotated[int, Field(ge=3)]  # Dış sınır en az üç noktayla çizilir.
    footprint_hull_margin_m: Annotated[float, Field(ge=0.0)]
    footprint_core_buffer_m: Annotated[
        float, Field(ge=0.0)
    ]  # Zarfla birleştirilen çekirdek (D-068).
    acceptance: MatchingAcceptance
    location_override_max_shift_km: PositiveFloat = 10.0
    location_overrides: tuple[LocationOverrideSetting, ...] = ()

    @model_validator(mode="after")
    def _subsets_are_candidates(self) -> Self:
        for field_name in ("rural_place_types", "hamlet_place_types"):
            extra = set(getattr(self, field_name)) - set(self.place_types)
            if extra:
                raise ValueError(f"{field_name} place_types içinde olmalı: {sorted(extra)}")
        if len(set(self.place_types)) != len(self.place_types):
            raise ValueError("place_types tekrar içermemelidir.")
        codes = [(o.tuik_kind, o.tuik_code) for o in self.location_overrides]
        if len(set(codes)) != len(codes):
            raise ValueError("location_overrides aynı TÜİK kodunu iki kez içermemelidir.")
        return self


class Households(_Frozen):
    """Hane tahmini: kayıtlı nüfus / il ortalama hanehalkı büyüklüğü (TÜİK).

    Değerler TÜİK tablosundan (``source_household_sizes``) okunur (D-091); buradaki liste yalnızca
    tablodaki değeri bilinçli olarak geçersiz kılmak içindir.
    """

    average_size_by_province: dict[str, PositiveFloat] = Field(default_factory=dict)

    def average_size(self, province: str) -> float | None:
        """İlin ortalama hanehalkı büyüklüğü; tanımlı değilse ``None``."""
        return self.average_size_by_province.get(province)


class RoadClassCapacity(_Frozen):
    """Bir yol sınıfı için varsayılan şerit sayısı ve kapasite."""

    lanes: PositiveInt
    capacity_vph: PositiveInt


class RoadGraph(_Frozen):
    """Yol ağı grafı ayarları (Şartname Bölüm 7.2/1-2).

    Grafa yalnızca ``capacity_by_class`` içindeki sınıflar (ve ``class_aliases`` ile onlara
    eşlenenler) girer; ``excluded_highway_classes`` şartnamedeki dışlamayı belgeler ve
    kapasite tablosuyla kesişemez.
    """

    excluded_highway_classes: list[str]
    subgraph_radius_km: PositiveFloat
    capacity_by_class: dict[str, RoadClassCapacity] = Field(min_length=1)
    class_aliases: dict[str, str]
    unpaved_surfaces: list[str]
    max_source_distance_m: PositiveFloat
    max_counted_exits: PositiveInt
    audit_center_radius_m: PositiveFloat = 300.0  # Konum denetimi (D-077).

    @model_validator(mode="after")
    def _classes_are_consistent(self) -> Self:
        unknown = sorted(set(self.class_aliases.values()) - set(self.capacity_by_class))
        if unknown:
            raise ValueError(f"class_aliases bilinmeyen sınıfa eşliyor: {unknown}")
        clash = sorted(
            set(self.excluded_highway_classes)
            & (set(self.capacity_by_class) | set(self.class_aliases))
        )
        if clash:
            raise ValueError(f"Dışlanan sınıflar kapasite tablosunda olamaz: {clash}")
        return self

    def road_class(self, highway: str) -> str | None:
        """OSM ``highway`` değerinin grafta kullanılan sınıfı; grafa girmiyorsa ``None``."""
        resolved = self.class_aliases.get(highway, highway)
        return resolved if resolved in self.capacity_by_class else None


class SafeZone(_Frozen):
    """Güvenli bölge tanımı ve gevşetme kademeleri (Şartname Bölüm 7.2/4-5)."""

    min_distance_km: PositiveFloat
    forest_check_radius_m: PositiveFloat
    max_forest_ratio: Ratio
    relaxed_max_forest_ratio: Ratio
    connecting_road_classes: NonEmptyStrList
    district_fallback_road_classes: NonEmptyStrList
    district_center_radius_m: PositiveFloat

    @model_validator(mode="after")
    def _relaxed_is_looser(self) -> Self:
        if self.relaxed_max_forest_ratio < self.max_forest_ratio:
            raise ValueError("relaxed_max_forest_ratio, max_forest_ratio değerinden küçük olamaz.")
        return self


class Forest(_Frozen):
    """Ormanla temas ve ormandan geçen çıkış ayarları."""

    worldcover_forest_classes: list[int] = Field(min_length=1)
    # Orman oranı ızgarası: WorldCover pikselleri (10 m) bu sayıda birleştirilir (~100 m).
    grid_aggregation_pixels: PositiveInt
    contact_radius_km: PositiveFloat
    contact_min_ratio: Ratio
    contact_edge_distance_m: PositiveFloat
    # Sınıra yakın "orman var" sayılması için ~1 ha'lık ızgara hücresinde gereken orman oranı.
    contact_edge_cell_min_ratio: Ratio
    exit_corridor_length_km: PositiveFloat
    exit_corridor_width_m: PositiveFloat
    forested_exit_min_ratio: Ratio
    # Yangına yatkınlık (D-100): CORINE sınıfı → ağırlık (0–1). WorldCover'ın ağaç/çalı pikseli
    # bu ağırlıkla sayılır; listede olmayan sınıf (ör. 222 meyve-çay-fındık bahçesi) 0'dır. Boşsa
    # ağırlık uygulanmaz (yalnızca WorldCover).
    fire_prone_weights: dict[int, Ratio] = Field(default_factory=dict)
    # CORINE verisi olmayan hücrenin ağırlığı (deniz kıyısı, kapsam dışı): temkinli olarak 1.
    missing_land_cover_weight: Ratio = 1.0

    @field_validator("fire_prone_weights")
    @classmethod
    def _corine_codes(cls, weights: dict[int, float]) -> dict[int, float]:
        wrong = sorted(code for code in weights if not _CORINE_MIN <= code <= _CORINE_MAX)
        if wrong:
            raise ValueError(f"CORINE sınıf kodu üç basamaklı olmalı: {wrong}")
        return weights


class FireHistory(_Frozen):
    """Geçmiş yangın yoğunluğu ayarları (Şartname Bölüm 7.3/3)."""

    lookback_years: PositiveInt
    radius_km: PositiveFloat
    firms_vegetation_type: Annotated[int, Field(ge=0)]
    # Yoğunluk hesabına giren FIRMS uydu serisi, eskiden yeniye (D-050, D-088). Uydular
    # toplanmaz: her ürün sıradakinin ilk gününe kadar sayılır, son ürün bugüne kadar.
    firms_products: Annotated[
        list[Annotated[str, Field(pattern=r"^[A-Z0-9_]+_SP$")]], Field(min_length=1)
    ]
    # NRT ürününde sabit kaynak (sanayi) sütunu yoktur; SP'nin bitki örtüsü dışı sınıfladığı
    # kalıcı noktalara (yarıçap içinde en az ``static_source_min_detections`` tespit) bu
    # mesafeden yakın NRT tespitleri sayılmaz (gaz bacası, fabrika; D-083).
    static_source_radius_m: PositiveFloat
    static_source_min_detections: PositiveInt


class CovaRule(_Frozen):
    """Cova (2005) tablosunun bir satırı. ``max_households`` boşsa üst sınır yoktur."""

    min_households: PositiveInt
    max_households: PositiveInt | None
    min_exits: PositiveInt
    max_households_per_exit: PositiveInt | None

    @model_validator(mode="after")
    def _range_is_ordered(self) -> Self:
        if self.max_households is not None and self.max_households < self.min_households:
            raise ValueError("max_households, min_households değerinden küçük olamaz.")
        return self


class UcsbComparison(_Frozen):
    """UCSB tarzı çıkış sayımı (yalnızca karşılaştırma için)."""

    footprint_buffer_km: PositiveFloat
    excluded_road_classes: list[str]


class RiskPoints(_Frozen):
    """Tahliye risk puanının blok puanları; azami toplamları 100 olmalıdır (D-067)."""

    exit_count: dict[Annotated[int, Field(ge=0)], Annotated[float, Field(ge=0)]] = Field(
        min_length=1
    )
    exit_forest_max: Annotated[float, Field(ge=0)]
    capacity_deficit: Annotated[float, Field(ge=0)]
    surroundings_max: Annotated[float, Field(ge=0)]
    history_max: Annotated[float, Field(ge=0)]
    history_saturation_count: Annotated[int, Field(ge=1)]

    @model_validator(mode="after")
    def _sum_to_hundred(self) -> Self:
        total = math.fsum(
            (
                max(self.exit_count.values()),
                self.exit_forest_max,
                self.capacity_deficit,
                self.surroundings_max,
                self.history_max,
            )
        )
        if not math.isclose(total, _SCORE_MAX, abs_tol=_WEIGHT_SUM_TOLERANCE):
            raise ValueError(f"Risk bloklarının azami toplamı 100 olmalı; şu an {total}.")
        counts = sorted(self.exit_count)
        if any(
            self.exit_count[a] < self.exit_count[b]
            for a, b in zip(counts, counts[1:], strict=False)
        ):
            raise ValueError("exit_count puanı çıkış sayısı arttıkça azalmalı.")
        return self


class RiskClass(_Frozen):
    """Risk puanının bir aralığı: ``min`` dahil, ``max`` hariç (son sınıfta dahil)."""

    name: Annotated[str, Field(min_length=1)]
    min: Annotated[float, Field(ge=_SCORE_MIN, le=_SCORE_MAX)]
    max: Annotated[float, Field(ge=_SCORE_MIN, le=_SCORE_MAX)]


class RiskScore(_Frozen):
    """Tahliye risk puanı ayarları (D-067)."""

    points: RiskPoints
    classes: list[RiskClass] = Field(min_length=1)

    @model_validator(mode="after")
    def _classes_cover_scale(self) -> Self:
        _require_contiguous_classes(self.classes)
        names = [risk_class.name for risk_class in self.classes]
        if len(set(names)) != len(names):
            raise ValueError("Risk sınıfı adları tekrar edemez.")
        return self


def _require_contiguous_classes(classes: list[RiskClass]) -> None:
    """Sınıflar 0'dan 100'e boşluksuz ve çakışmasız sıralanmalıdır."""
    if classes[0].min != _SCORE_MIN or classes[-1].max != _SCORE_MAX:
        raise ValueError("Risk sınıfları 0'dan başlayıp 100'de bitmelidir.")
    for current, following in zip(classes, classes[1:], strict=False):
        if current.max != following.min:
            raise ValueError(f"Risk sınıfları arasında boşluk veya çakışma var: {current.name}.")
    for risk_class in classes:
        if risk_class.max <= risk_class.min:
            raise ValueError(f"Risk sınıfı aralığı geçersiz: {risk_class.name}.")


class Sensitivity(_Frozen):
    """Duyarlılık analizi ayarları (Şartname Bölüm 7.4/3)."""

    iterations: PositiveInt
    weight_perturbation: Ratio
    uncertain_class_change_rate: Ratio


class Runtime(_Frozen):
    """Çalıştırma ayarları. ``workers=0`` çekirdek sayısı kadar iş demektir."""

    workers: Annotated[int, Field(ge=0)]


class PublishGate(_Frozen):
    """Otomatik güncellemenin kalite kapısı (D-083).

    Zamanlayıcının ürettiği sonuç yayımlanmış sonuçla karşılaştırılır; eşik aşılırsa yeni sonuç
    yazılmaz, eskisi kalır ve iş "bekletildi" olarak kaydedilir.
    """

    # Daha önce puanlanmış yerleşimlerden risk sınıfı değişenlerin en çok payı (il başına).
    max_class_change_ratio: Ratio
    # Puanlanan yerleşim sayısının en çok düşüş payı (il başına).
    max_scored_drop_ratio: Ratio
    # SP ürününün yüklü tespit sayısının en çok düşüş payı (eksik indirmeye karşı).
    max_detection_drop_ratio: Ratio
    # Yeniden eşleştirmede il yerleşim sayısının en çok değişim payı.
    max_settlement_change_ratio: Ratio
    # Daha önce değerlendirilmiş yerleşimlerden bağımsız çıkış sayısı değişenlerin en çok payı.
    max_exit_change_ratio: Ratio


class ScheduledJob(_Frozen):
    """Zamanlanmış bir işin aralığı."""

    interval_hours: PositiveFloat


class Automation(_Frozen):
    """Zamanlayıcı ayarları (D-083)."""

    tick_s: Annotated[int, Field(ge=5)]  # İşlerin vakti bu aralıkla kontrol edilir.
    retry_after_min: PositiveInt  # Hatalı ya da bekletilen iş en erken bu kadar sonra denenir.
    jobs: Annotated[dict[str, ScheduledJob], Field(min_length=1)]
    publish_gate: PublishGate
    # Sayılan yangın verisinin son günü bundan eskiyse iş hatalı kapanır (uydu durdu mu?).
    fire_data_max_age_days: PositiveInt
    # Her gün yeniden indirilen kaynakların diskte tutulan kopya sayısı (kaynak → sayı; D-084).
    keep_copies: dict[str, PositiveInt] = Field(default_factory=dict)
    # Docker diskinde ya da veri klasörünün diskinde bundan az boş yer varsa iş başlatılmaz (D-093).
    min_free_disk_gb: Annotated[float, Field(gt=0)] = 5.0


HttpsUrl = Annotated[str, Field(pattern=r"^https://\S+$")]


class BoundingBoxConfig(_Frozen):
    """Coğrafi dikdörtgen (WGS84 derece)."""

    min_lon: float
    min_lat: float
    max_lon: float
    max_lat: float

    @model_validator(mode="after")
    def _is_valid_box(self) -> Self:
        self.to_domain()  # Domain kuralları tek yerde: geçersizse ValueError.
        return self

    def to_domain(self) -> BoundingBox:
        """Domain değer nesnesine çevirir."""
        return BoundingBox(self.min_lon, self.min_lat, self.max_lon, self.max_lat)


class OsmSourceConfig(_Frozen):
    """OpenStreetMap (Geofabrik). Adres, Geofabrik'in resmî kataloğundan çözülür."""

    index_url: HttpsUrl
    region_id: Annotated[str, Field(min_length=1)]


class DistrictAlias(_Frozen):
    """geoBoundaries ilçe adının TÜİK karşılığı (D-081)."""

    province: Annotated[str, Field(min_length=1)]  # TÜİK il adı
    geo: Annotated[str, Field(min_length=1)]
    tuik: Annotated[str, Field(min_length=1)]


class GeoBoundariesConfig(_Frozen):
    """geoBoundaries il (ADM1) ve ilçe (ADM2) sınırları."""

    api_url: HttpsUrl
    iso3: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
    levels: Annotated[list[Annotated[str, Field(pattern=r"^ADM[0-5]$")]], Field(min_length=1)]
    province_aliases: dict[str, str] = Field(default_factory=dict)  # geo adı → TÜİK adı
    district_aliases: tuple[DistrictAlias, ...] = ()

    @model_validator(mode="after")
    def _aliases_are_unique(self) -> Self:
        keys = [(a.province, a.geo) for a in self.district_aliases]
        if len(set(keys)) != len(keys):
            raise ValueError("district_aliases aynı (il, ad) çiftini iki kez içermemelidir.")
        return self


class WorldCoverConfig(_Frozen):
    """ESA WorldCover 10 m arazi örtüsü karoları.

    ``bbox`` boşsa ``study_bbox`` kullanılır; Türkiye geneli için ayrı alan verilir (D-090).
    """

    base_url: HttpsUrl
    tile_degrees: PositiveInt
    file_template: Annotated[str, Field(pattern=r"\{tile\}")]
    bbox: BoundingBoxConfig | None = None


class CorineConfig(_Frozen):
    """CORINE Land Cover 2018 (100 m) karoları; EEA'nın görüntü servisinden derece derece (D-100).

    Her karo ``tile_degrees`` × ``tile_degrees`` derecedir ve ``pixels_per_degree`` çözünürlükte
    istenir: orman ızgarasının hücresiyle (WorldCover 12 piksel = 0,001°) aynı ağa oturur.
    """

    image_service_url: HttpsUrl
    tile_degrees: PositiveInt
    pixels_per_degree: PositiveInt
    bbox: BoundingBoxConfig


class CopernicusDemConfig(_Frozen):
    """Copernicus DEM karoları; GLO-30 karosu yoksa GLO-90 denenir (Şartname Bölüm 5).

    ``prefer_glo90``: önce GLO-90 denenir (Türkiye geneli ~0,6 GB; GLO-30 ~5 GB). Haritanın
    kabartma karoları (D-104) köy ölçeğinde 30 m ister; varsayılan GLO-30'dur. ``bbox`` boşsa
    ``study_bbox`` kullanılır.
    """

    glo30_base_url: HttpsUrl
    glo90_base_url: HttpsUrl
    prefer_glo90: bool = False
    bbox: BoundingBoxConfig | None = None


class FirmsProduct(_Frozen):
    """Bir FIRMS standart (SP) ürünü, indirilecek ilk yıl ve SP'nin ardını dolduran hızlı ürün.

    ``near_real_time``: SP'nin bittiği günden bugüne kadarki boşluğu dolduran NRT ürünü (ör.
    ``MODIS_SP`` için ``MODIS_NRT``). Boşsa yalnızca SP indirilir (D-083).
    """

    id: Annotated[str, Field(pattern=r"^[A-Z0-9_]+_SP$")]
    first_year: Annotated[int, Field(ge=2000)]
    near_real_time: Annotated[str, Field(pattern=r"^[A-Z0-9_]+_NRT$")] | None = None


class FirmsArea(_Frozen):
    """FIRMS'in indirileceği alan.

    Etiket dosya adına girer (ör. ``MODIS_SP_TUR_2021.csv``): alan değişince eski alanın
    dosyaları "zaten arşivde" sayılmaz.
    """

    label: Annotated[str, Field(pattern=r"^[A-Z0-9]+$")]
    bbox: BoundingBoxConfig


class FirmsConfig(_Frozen):
    """NASA FIRMS alan API'si (ücretsiz MAP_KEY gerekir)."""

    api_url: HttpsUrl
    availability_url: HttpsUrl  # Ürün başına veri kapsamı (ilk ve son gün).
    area: FirmsArea
    products: Annotated[list[FirmsProduct], Field(min_length=1)]
    day_range: Annotated[int, Field(ge=1, le=5)]  # API sınırı: istek başına en fazla 5 gün.
    request_pause_s: Annotated[float, Field(ge=0)]
    rate_limit_wait_s: Annotated[float, Field(ge=0)]  # Sınır penceresi 10 dakikadır.
    rate_limit_retries: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def _products_are_unique(self) -> Self:
        ids = [p.id for p in self.products] + [
            p.near_real_time for p in self.products if p.near_real_time
        ]
        if len(ids) != len(set(ids)):
            raise ValueError("FIRMS ürünleri tekrarlanamaz.")
        return self

    def near_real_time_of(self, product: str) -> str | None:
        """SP ürününün ardını dolduran NRT ürünü."""
        return next((p.near_real_time for p in self.products if p.id == product), None)


class DataSourcesConfig(_Frozen):
    """Programla indirilen veri kaynakları (Şartname Bölüm 5)."""

    study_bbox: BoundingBoxConfig
    osm: OsmSourceConfig
    geoboundaries: GeoBoundariesConfig
    worldcover: WorldCoverConfig
    corine: CorineConfig | None = None
    copernicus_dem: CopernicusDemConfig
    firms: FirmsConfig


class MapTiles(_Frozen):
    """Haritanın resim karoları (D-104): orman ve arazi kabartması, Web Mercator ağında.

    ``max_zoom`` 13 ≈ 15 m'lik piksel (Türkiye enlemlerinde); harita bunun üstünde büyütür.
    ``relief_max_zoom`` kabartmayı daha aşağıda kesmek içindir (karo sayısı her yakınlıkta 4'e
    bölünür); ama büyütülen kabartma karolarının kenarında ince dikişler görünür. Alan
    ``data_sources.worldcover.bbox`` (yoksa ``study_bbox``).
    """

    min_zoom: Annotated[int, Field(ge=0, le=20)] = 6
    max_zoom: Annotated[int, Field(ge=0, le=20)] = 13
    relief_max_zoom: Annotated[int, Field(ge=0, le=20)] = 13

    @model_validator(mode="after")
    def _zooms_are_ordered(self) -> Self:
        if self.min_zoom > self.max_zoom:
            raise ValueError("map_tiles.min_zoom, max_zoom'dan büyük olamaz.")
        return self


class AnalysisConfig(_Frozen):
    """``config.yaml`` dosyasının tamamı."""

    config_version: Annotated[str, Field(min_length=1)]
    expected_schema_version: str
    study_area: StudyArea
    settlement_matching: SettlementMatching
    households: Households
    road_graph: RoadGraph
    safe_zone: SafeZone
    forest: Forest
    fire_history: FireHistory
    cova_min_exits: list[CovaRule] = Field(min_length=1)
    ucsb_comparison: UcsbComparison
    risk_score: RiskScore
    sensitivity: Sensitivity
    runtime: Runtime
    automation: Automation
    data_sources: DataSourcesConfig
    map_tiles: MapTiles = MapTiles()

    @field_validator("expected_schema_version")
    @classmethod
    def _schema_version_is_valid(cls, value: str) -> str:
        # Pydantic yalnızca ValueError'ı alan adıyla raporlar; domain hatası çevrilir.
        try:
            SchemaVersion.parse(value)
        except InvalidSchemaVersionError as error:
            raise ValueError(str(error)) from error
        return value

    @field_validator("cova_min_exits")
    @classmethod
    def _cova_table_is_contiguous(cls, rules: list[CovaRule]) -> list[CovaRule]:
        _require_contiguous_cova(rules)
        return rules

    @model_validator(mode="after")
    def _fire_products_are_downloaded(self) -> Self:
        known = {product.id for product in self.data_sources.firms.products}
        unknown = sorted(set(self.fire_history.firms_products) - known)
        if unknown:
            raise ValueError(
                f"fire_history.firms_products indirilmeyen ürün içeriyor: {', '.join(unknown)} "
                f"(data_sources.firms.products: {', '.join(sorted(known))})"
            )
        return self

    @property
    def expected_schema(self) -> SchemaVersion:
        """Beklenen şema sürümü, değer nesnesi olarak."""
        return SchemaVersion.parse(self.expected_schema_version)


def _require_contiguous_cova(rules: list[CovaRule]) -> None:
    """Cova satırları 1 haneden başlar, boşluksuz ilerler, son satır açık uçludur."""
    if rules[0].min_households != 1:
        raise ValueError("Cova tablosu 1 haneden başlamalıdır.")
    for current, following in zip(rules, rules[1:], strict=False):
        if current.max_households is None or following.min_households != current.max_households + 1:
            raise ValueError("Cova tablosunun hane aralıkları boşluksuz ve çakışmasız olmalıdır.")
        if following.min_exits <= current.min_exits:
            raise ValueError("Cova tablosunda asgari çıkış sayısı artarak ilerlemelidir.")
    if rules[-1].max_households is not None:
        raise ValueError("Cova tablosunun son satırının üst sınırı olmamalıdır (null).")

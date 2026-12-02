"""Kullanım senaryosu: bir ilin TÜİK köy/mahallelerini OSM yerleriyle eşleştirmek (Bölüm 7.1).

Akış: kaynak tablolarını arşivle eşitle (D-080) → TÜİK kayıtlarını ve il/ilçe sınırlarını kaynak
tablolarından oku → OSM'den ili
(yol ağı yarıçapı payıyla) kes → yerleri ve binaları oku → eşleştir → yerleşim alanlarını çıkar →
tek işlemde kaydet → raporları yaz. Her çalıştırma ``job_runs`` tablosuna işlenir.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

from tayers_analysis.archive.application import inputs as archive_inputs
from tayers_analysis.archive.application.catalog import ArchiveCatalog, ArchivedFile, files_version
from tayers_analysis.settlements.application.ports import (
    Footprint,
    FootprintBuilder,
    FootprintRules,
    MatchingReport,
    MatchingReportWriter,
    OsmFeatures,
    OsmFeatureSource,
    RegisteredSettlementSource,
    SettlementRecord,
    SettlementStore,
)
from tayers_analysis.settlements.domain.location_override import (
    AppliedOverride,
    LocationOverride,
    LocationOverrideError,
    apply_overrides,
)
from tayers_analysis.settlements.domain.matching import (
    MatchingResult,
    MatchingRules,
    MatchingSummary,
    SettlementMatcher,
    is_rural,
    review_sample,
)
from tayers_analysis.settlements.domain.settlement import (
    MatchStatus,
    RegisteredSettlement,
    SettlementKind,
    SettlementMatch,
)
from tayers_analysis.shared.application.config import SettlementMatching
from tayers_analysis.shared.application.errors import (
    ConfigurationError,
    InputDataError,
    PublishHeldError,
)
from tayers_analysis.shared.application.ports import (
    AdminBoundaries,
    BoundarySource,
    HouseholdSizes,
    JobLog,
    OsmExtractor,
    SourceGuard,
)
from tayers_analysis.shared.domain.geo import Coordinate

JOB_NAME = "match-settlements"


@dataclass(frozen=True, slots=True)
class _Inputs:
    osm: ArchivedFile
    adm1: ArchivedFile
    adm2: ArchivedFile
    tuik: tuple[ArchivedFile, ...]

    @property
    def all(self) -> tuple[ArchivedFile, ...]:
        return (self.osm, self.adm1, self.adm2, *self.tuik)


class MatchSettlements:
    """Bir ilin yerleşimlerini üretir ve eşleşme raporunu yazar."""

    def __init__(  # noqa: PLR0913 - her bağımlılık ayrı bir porttur (ISP).
        self,
        *,
        catalog: ArchiveCatalog,
        boundaries: BoundarySource,
        registered: RegisteredSettlementSource,
        extractor: OsmExtractor,
        osm: OsmFeatureSource,
        footprints: FootprintBuilder,
        store: SettlementStore,
        sources: SourceGuard,
        job_log: JobLog,
        reports: MatchingReportWriter,
        settings: SettlementMatching,
        households: HouseholdSizes,
        extract_margin_km: float,
        max_settlement_change_ratio: float = 1.0,
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        self._gate_ratio = max_settlement_change_ratio
        self._catalog = catalog
        self._boundaries = boundaries
        self._registered = registered
        self._extractor = extractor
        self._osm = osm
        self._footprints = footprints
        self._store = store
        self._sources = sources
        self._job_log = job_log
        self._reports = reports
        self._settings = settings
        self._households = households
        self._extract_margin_km = extract_margin_km
        self._progress = progress

    def is_current(self, province: str) -> bool:
        """İlin eşleştirmesi bugünkü arşiv dosyaları ve ayarlarla yapılmış mı."""
        return self._store.version(province) == self._version(province, self._resolve_inputs())

    def execute(self, province: str, *, gated: bool = False) -> MatchingReport:
        """İli eşleştirir; hata olursa iş kaydı ``failed`` olarak kapanır.

        ``gated`` (otomatik güncelleme): eşleşme oranı kabul eşiğinin altındaysa ya da yerleşim
        sayısı belirlenen paydan fazla değişirse yazılmaz, ``PublishHeldError`` verilir (D-084).
        """
        job_id = self._job_log.start(JOB_NAME)
        try:
            report = self._run(province, gated)
            self._reports.write(report)
        except PublishHeldError as held:
            self._job_log.hold(job_id, f"{province}: {held}")
            raise
        except Exception as error:  # İş kaydı her durumda kapanır; hata aynen yükselir.
            self._job_log.fail(job_id, str(error) or type(error).__name__)
            raise
        self._job_log.succeed(job_id, report.settlements_written)
        return report

    # -- adımlar -------------------------------------------------------------------------

    def _version(self, province: str, inputs: _Inputs) -> str:
        settings = hashlib.sha256(
            f"{self._settings.model_dump_json()}|{self._households.average_size(province)}|"
            f"{self._extract_margin_km}".encode()
        ).hexdigest()[:16]
        return files_version(inputs.all, f"ayar:{settings}")

    def _review(self, province: str, summary: MatchingSummary, written: int) -> None:
        reasons = []
        if not summary.meets(self._settings.acceptance.min_match_rate):
            reasons.append(
                f"kırsal eşleşme oranı %{summary.rural_match_rate * 100:.1f}, kabul eşiği "
                f"%{self._settings.acceptance.min_match_rate * 100:.0f}"
            )
        previous = self._store.count(province)
        if previous:
            change = abs(written - previous) / previous
            if change > self._gate_ratio:
                reasons.append(
                    f"yerleşim sayısı {previous} → {written} (%{change * 100:.1f}; "
                    f"sınır %{self._gate_ratio * 100:.0f})"
                )
        if reasons:
            raise PublishHeldError(reasons)

    def _run(self, province: str, gated: bool) -> MatchingReport:
        household_size = self._households.average_size(province)
        if household_size is None:
            raise ConfigurationError(
                f"'{province}' için ortalama hanehalkı büyüklüğü yok. TÜİK tablosunu "
                "analysis/data/inbox/hanehalki/ klasörüne bırakın (D-091)."
            )
        inputs = self._resolve_inputs()
        self._sources.ensure_current()
        self._progress("TÜİK kayıtları ve il/ilçe sınırları okunuyor")
        registered = list(self._registered.registered(province))
        if not registered:
            raise ConfigurationError(f"TÜİK kaynak tablosunda '{province}' yok.")
        boundaries = self._boundaries.read_province(
            province, self._settings.district_search_buffer_m
        )
        _require_districts(registered, boundaries)
        features = self._read_osm(inputs.osm, boundaries)
        self._progress(f"{len(registered)} kayıt, {len(features.places)} OSM yeri eşleştiriliyor")
        result = SettlementMatcher(matching_rules(self._settings)).match(
            registered, features.places, boundaries.districts
        )
        corrected, applied = self._location_overrides(result)
        self._progress(f"Yerleşim alanları çıkarılıyor ({len(features.buildings)} bina)")
        records = self._records(result, features, household_size, corrected)
        rural_types = frozenset(self._settings.rural_place_types)
        summary = MatchingSummary.of(result.matches, rural_types)
        acceptance = self._settings.acceptance
        report = MatchingReport(
            province=province,
            summary=summary,
            min_match_rate=acceptance.min_match_rate,
            matches=result.matches,
            hamlets=result.hamlets,
            unused_places=result.unused_places,
            review_sample=review_sample(
                result.matches, acceptance.fuzzy_review_sample_size, acceptance.fuzzy_review_seed
            ),
            urban=[m for m in result.matches if m.place and not is_rural(m, rural_types)],
            max_fuzzy_error_rate=acceptance.max_fuzzy_error_rate,
            inputs=inputs.all,
            settlements_written=0,
            location_overrides=applied,
        )
        if gated:
            try:
                self._review(province, summary, len(records))
            except PublishHeldError:
                # Yayımlanmasa da rapor yazılır: neden bekletildiği incelenebilsin (D-094).
                self._reports.write(report)
                raise
        written = self._store.replace_province(boundaries, records, self._version(province, inputs))
        return replace(report, settlements_written=written)

    def _resolve_inputs(self) -> _Inputs:
        adm1, adm2 = archive_inputs.boundary_files(self._catalog)
        return _Inputs(
            osm=archive_inputs.osm_file(self._catalog),
            adm1=adm1,
            adm2=adm2,
            tuik=archive_inputs.tuik_files(self._catalog),
        )

    def _read_osm(self, archived: ArchivedFile, boundaries: AdminBoundaries) -> OsmFeatures:
        area = boundaries.province_boundary.bounds.expanded_by_km(self._extract_margin_km)
        self._progress("OSM'den il kesiliyor (ilk çalıştırmada birkaç dakika sürebilir)")
        extract = self._extractor.extract(
            self._catalog.absolute_path(archived), archived.checksum, area
        )
        self._progress("OSM yerleri ve binaları okunuyor")
        return self._osm.read(extract, self._settings.place_types, self._settings.osm_name_tags)

    def _location_overrides(
        self, result: MatchingResult
    ) -> tuple[Mapping[str, Coordinate], tuple[AppliedOverride, ...]]:
        """Ayardaki konum düzeltmelerinden bu ile düşenler (D-076)."""
        overrides = [
            LocationOverride(
                tuik_code=o.tuik_code,
                kind=SettlementKind(o.tuik_kind),
                location=Coordinate(lon=o.lon, lat=o.lat),
                reason=o.reason,
                source=o.source,
            )
            for o in self._settings.location_overrides
        ]
        try:
            return apply_overrides(
                result.matches, overrides, self._settings.location_override_max_shift_km * 1000
            )
        except LocationOverrideError as error:
            raise ConfigurationError(
                f"config.yaml → settlement_matching.location_overrides: {error}"
            ) from error

    def _records(
        self,
        result: MatchingResult,
        features: OsmFeatures,
        household_size: float,
        corrected: Mapping[str, Coordinate],
    ) -> list[SettlementRecord]:
        matched = [m for m in result.matches if m.place is not None]
        points: list[Coordinate] = [
            corrected.get(m.registered.key, m.place.location)
            for m in matched
            if m.place is not None
        ]
        points += [h.place.location for h in result.hamlets]
        rules = FootprintRules(
            building_radius_m=self._settings.footprint_building_radius_m,
            fallback_buffer_m=self._settings.footprint_fallback_buffer_m,
            min_buildings=self._settings.footprint_min_buildings,
            hull_margin_m=self._settings.footprint_hull_margin_m,
            core_buffer_m=self._settings.footprint_core_buffer_m,
        )
        footprints = list(self._footprints.build(points, features.buildings, rules))
        rural_types = frozenset(self._settings.rural_place_types)

        records = [
            _matched_record(match, point, footprint, household_size, rural_types)
            for match, point, footprint in zip(
                matched, points[: len(matched)], footprints[: len(matched)], strict=True
            )
        ]
        records += [
            SettlementRecord(
                name=hamlet.place.label,
                district=hamlet.district,
                tuik_code=None,
                tuik_kind=None,
                osm_id=hamlet.place.osm_id,
                match_status=MatchStatus.UNMATCHED,
                is_rural=True,
                point=hamlet.place.location,
                footprint=footprint,
                pop_registered=None,  # Mezranın TÜİK nüfusu yoktur; paylaştırılmaz.
                households_est=None,
            )
            for hamlet, footprint in zip(result.hamlets, footprints[len(matched) :], strict=True)
        ]
        return records


def _matched_record(
    match: SettlementMatch,
    point: Coordinate,
    footprint: Footprint,
    household_size: float,
    rural_types: frozenset[str],
) -> SettlementRecord:
    place = match.place
    if place is None:  # pragma: no cover - çağıran yalnızca eşleşenleri verir.
        raise ValueError("Eşleşmeyen kayıt yerleşim olamaz.")
    registered = match.registered
    return SettlementRecord(
        name=registered.name,
        district=registered.district,
        tuik_code=registered.tuik_code,
        tuik_kind=registered.kind,
        osm_id=place.osm_id,
        match_status=match.status,
        is_rural=is_rural(match, rural_types),
        point=point,
        footprint=footprint,
        pop_registered=registered.population,
        households_est=round(registered.population / household_size),
    )


def _require_districts(
    registered: Sequence[RegisteredSettlement], boundaries: AdminBoundaries
) -> None:
    """TÜİK'teki her ilçenin sınırı olmalı; yoksa iki listeyi yan yana gösterir."""
    missing = sorted({r.district for r in registered} - set(boundaries.districts))
    if missing:
        raise InputDataError(
            f"TÜİK'teki şu ilçeler sınır dosyasında yok: {', '.join(missing)}. "
            f"Sınır dosyasındaki ilçeler: {', '.join(sorted(boundaries.districts))}"
        )


def matching_rules(settings: SettlementMatching) -> MatchingRules:
    """Ayar dosyasındaki eşleştirme kuralları, domain değer nesnesi olarak."""
    return MatchingRules(
        max_name_distance=settings.max_levenshtein_distance,
        place_types=tuple(settings.place_types),
        hamlet_types=frozenset(settings.hamlet_place_types),
    )

package tr.tayers.application.service;

import java.time.Instant;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import tr.tayers.domain.model.AccessAssessment;
import tr.tayers.domain.model.AssessmentStatus;
import tr.tayers.domain.model.Bounds;
import tr.tayers.domain.model.Coordinate;
import tr.tayers.domain.model.District;
import tr.tayers.domain.model.ExitRoute;
import tr.tayers.domain.model.FireAssessment;
import tr.tayers.domain.model.RiskBreakdown;
import tr.tayers.domain.model.FirmsSeries;
import tr.tayers.domain.model.GeoJson;
import tr.tayers.domain.model.NamedSettlement;
import tr.tayers.domain.model.Province;
import tr.tayers.domain.model.ProvinceOverview;
import tr.tayers.domain.model.Settlement;
import tr.tayers.domain.model.SettlementMarker;
import tr.tayers.domain.model.SettlementProfile;
import tr.tayers.domain.repository.FireHistoryRepository;
import tr.tayers.domain.repository.ProvinceRepository;
import tr.tayers.domain.repository.SettlementRepository;

/** Servis testleri için bellekte duran depolar: Muğla'da Datça ve Menteşe ilçeleri. */
final class FakeRepositories {

    static final GeoJson POLYGON = new GeoJson("{\"type\":\"MultiPolygon\",\"coordinates\":[]}");
    static final GeoJson LINE = new GeoJson("{\"type\":\"LineString\",\"coordinates\":[[27.5,36.7],[27.6,36.7]]}");
    static final GeoJson FIRES = new GeoJson("{\"type\":\"FeatureCollection\",\"features\":[{\"id\":1}]}");
    static final Instant NOW = Instant.parse("2026-10-31T06:00:00Z");
    static final LocalDate CUTOFF = LocalDate.of(2026, 10, 31);

    private FakeRepositories() {
    }

    static final class Provinces implements ProvinceRepository {

        final List<String> roadRequests = new ArrayList<>();

        @Override
        public List<Province> findAll() {
            return List.of(new Province("Muğla", 3, new Bounds(27.2, 36.3, 29.7, 37.5)));
        }

        @Override
        public List<ProvinceOverview> findOverview() {
            return List.of(new ProvinceOverview(
                    "Muğla", 3, 1, new ProvinceOverview.RiskCounts(0, 0, 0, 1), POLYGON));
        }

        @Override
        public List<String> findDistrictNames(String provinceName) {
            return "Muğla".equals(provinceName) ? List.of("Datça", "Menteşe") : List.of();
        }

        @Override
        public List<District> findDistricts(String provinceName) {
            return findDistrictNames(provinceName).stream().map(name -> new District(name, POLYGON)).toList();
        }

        @Override
        public GeoJson findMainRoads(String provinceName, List<String> roadClasses) {
            roadRequests.add(provinceName + ":" + String.join(",", roadClasses));
            return GeoJson.emptyFeatureCollection();
        }


    }

    static final class Settlements implements SettlementRepository {

        final Map<Long, SettlementProfile> profiles = new HashMap<>();

        Settlements() {
            profiles.put(1L, scored());
            profiles.put(2L, new SettlementProfile(settlement(2, "İkizce", "Menteşe"), null, null));
            profiles.put(3L, new SettlementProfile(settlement(3, "İkizce", "Menteşe"), null, null));
        }

        @Override
        public List<SettlementMarker> findMarkers(String provinceName) {
            return List.of(
                    marker(1, "Mesudiye", "Datça", 82.96, "Çok yüksek", AssessmentStatus.SCORED),
                    marker(2, "İkizce", "Menteşe", null, null, AssessmentStatus.NOT_COMPUTED),
                    marker(3, "İkizce", "Menteşe", null, null, AssessmentStatus.NOT_COMPUTED));
        }

        @Override
        public List<NamedSettlement> findNamesInDistrict(String provinceName, String districtName) {
            return findMarkers(provinceName).stream()
                    .filter(m -> m.districtName().equals(districtName))
                    .map(SettlementMarker::named)
                    .toList();
        }

        @Override
        public Optional<SettlementProfile> findProfile(long settlementId) {
            return Optional.ofNullable(profiles.get(settlementId));
        }

        private static SettlementMarker marker(
                long id, String name, String district, Double score, String riskClass, AssessmentStatus status) {
            return new SettlementMarker(
                    id, name, district, new Coordinate(27.57, 36.70), 991, 1, score, riskClass, status);
        }

        private static Settlement settlement(long id, String name, String district) {
            return new Settlement(
                    id, name, "Muğla", district, "176305", "exact", true, 991, 367, 64,
                    new Coordinate(27.57, 36.70), POLYGON);
        }

        private static SettlementProfile scored() {
            AccessAssessment access = new AccessAssessment(
                    "strict", 1, 1, 1, 900, 367.0, 991.0, 3, true, 8,
                    List.of(new ExitRoute(1, 18672, 0.9, 0.1, LINE)), POLYGON, LINE, NOW, "erisim-v1", false, false);
            FireAssessment fire = new FireAssessment(
                    0.89, true, true, 0.9, 1, 0, 1.1, 20, 0.22, null, CUTOFF, 85.28, "Çok yüksek",
                    new RiskBreakdown(45.0, 22.5, 10.0, 4.45, 3.33), NOW, "yangin-v1");
            return new SettlementProfile(settlement(1, "Mesudiye", "Datça"), access, fire);
        }
    }

    static final class FireHistory implements FireHistoryRepository {

        final List<String> requests = new ArrayList<>();

        @Override
        public GeoJson findNear(
                long settlementId, double radiusM, LocalDate from, LocalDate to, FirmsSeries series) {
            requests.add(settlementId + ":" + radiusM + ":" + from + ":" + to + ":" + series.products());
            return FIRES;
        }
    }
}

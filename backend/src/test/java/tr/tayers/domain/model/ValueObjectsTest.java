package tr.tayers.domain.model;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatIllegalArgumentException;

import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

class ValueObjectsTest {

    private static final GeoJson LINE = new GeoJson("{\"type\":\"LineString\",\"coordinates\":[[0,0],[1,1]]}");
    private static final Instant NOW = Instant.parse("2026-10-31T00:00:00Z");

    @Test
    void geoJsonMustBeAnObject() {
        assertThatIllegalArgumentException().isThrownBy(() -> new GeoJson("[1,2]"));
        assertThat(GeoJson.emptyFeatureCollection().json()).contains("FeatureCollection");
    }

    @Test
    void boundsAndCoordinatesStayInsideWgs84() {
        assertThatIllegalArgumentException().isThrownBy(() -> new Bounds(29, 36, 28, 37));
        assertThatIllegalArgumentException().isThrownBy(() -> new Bounds(-181, 0, 0, 1));
        assertThatIllegalArgumentException().isThrownBy(() -> new Coordinate(28, 91));
        assertThat(new Province("Muğla", 617, new Bounds(27, 36, 30, 38)).slug()).isEqualTo(new Slug("mugla"));
        assertThatIllegalArgumentException().isThrownBy(() -> new Province("X", -1, new Bounds(0, 0, 1, 1)));
    }

    @Test
    void exitRoutesAreNumberedFromOneWithAValidForestRatio() {
        assertThatIllegalArgumentException().isThrownBy(() -> new ExitRoute(0, 10, null, null, LINE));
        assertThatIllegalArgumentException().isThrownBy(() -> new ExitRoute(1, 0, null, null, LINE));
        assertThatIllegalArgumentException().isThrownBy(() -> new ExitRoute(1, 10, 1.2, null, LINE));
        assertThatIllegalArgumentException().isThrownBy(() -> new ExitRoute(1, 10, null, -0.1, LINE));
        assertThat(new ExitRoute(1, 10, null, null, LINE).forestRatio()).isNull();
    }

    @Test
    void riskScoreAndClassComeTogether() {
        assertThatIllegalArgumentException().isThrownBy(() -> new SettlementMarker(
                1, "A", "B", new Coordinate(28, 37), null, 1, 50.0, null, AssessmentStatus.SCORED));
        assertThatIllegalArgumentException().isThrownBy(() -> fire(50.0, null));
        assertThat(fire(50.0, "Yüksek").scored()).isTrue();
        assertThat(fire(null, null).scored()).isFalse();
    }

    @Test
    void fireHistoryWindowEndsAtTheCutoff() {
        FirmsSeries series = new FirmsSeries(List.of("MODIS_SP"), Map.of());
        FireHistoryPolicy policy = new FireHistoryPolicy(5000, 10, series);

        assertThat(policy.windowStart(LocalDate.of(2026, 10, 31))).isEqualTo(LocalDate.of(2016, 10, 31));
        assertThat(policy.windowStart(LocalDate.of(2024, 2, 29))).isEqualTo(LocalDate.of(2014, 2, 28));
        assertThatIllegalArgumentException().isThrownBy(() -> new FireHistoryPolicy(0, 10, series));
        assertThatIllegalArgumentException().isThrownBy(() -> new FireHistoryPolicy(1, 0, series));
        assertThatIllegalArgumentException().isThrownBy(() -> new FirmsSeries(List.of(), Map.of()));
    }

    @Test
    void firmsSeriesHandsOverOnTheNextSatellitesFirstLoadedDay() {
        FirmsSeries series = new FirmsSeries(
                List.of("VIIRS_SNPP_SP", "VIIRS_NOAA20_SP"),
                Map.of("VIIRS_SNPP_SP", "VIIRS_SNPP_NRT", "VIIRS_NOAA20_SP", "VIIRS_NOAA20_NRT"));
        LocalDate handover = LocalDate.of(2018, 4, 1);

        assertThat(series.spans(Map.of("VIIRS_SNPP_SP", LocalDate.of(2012, 1, 20), "VIIRS_NOAA20_SP", handover)))
                .containsExactly(
                        new FirmsSeries.ProductSpan("VIIRS_SNPP_SP", null, handover),
                        new FirmsSeries.ProductSpan("VIIRS_SNPP_NRT", null, handover),
                        new FirmsSeries.ProductSpan("VIIRS_NOAA20_SP", handover, null),
                        new FirmsSeries.ProductSpan("VIIRS_NOAA20_NRT", handover, null));
        // Sıradaki uydu yüklenmemişse önceki sürer.
        assertThat(series.spans(Map.of("VIIRS_SNPP_SP", LocalDate.of(2012, 1, 20))))
                .containsExactly(
                        new FirmsSeries.ProductSpan("VIIRS_SNPP_SP", null, null),
                        new FirmsSeries.ProductSpan("VIIRS_SNPP_NRT", null, null));
    }

    @Test
    void profileStatusAndAccessEvaluation() {
        Settlement settlement = new Settlement(
                1, "Köy", "Muğla", "Ula", "1", "exact", true, 100, 40, 12, new Coordinate(28, 37), null);
        AccessAssessment unscored = new AccessAssessment(
                "none", null, null, null, null, null, null, null, null, null, List.of(), null, null, NOW, "v", false, false);

        assertThat(unscored.evaluated()).isFalse();
        assertThat(new SettlementProfile(settlement, unscored, null).status()).isEqualTo(AssessmentStatus.NOT_EVALUATED);
        assertThat(new SettlementProfile(settlement, null, null).status()).isEqualTo(AssessmentStatus.NOT_COMPUTED);
        assertThat(new SettlementProfile(settlement, null, null).accessResult()).isEmpty();
    }

    static FireAssessment fire(Double score, String riskClass) {
        return new FireAssessment(
                0.5, true, true, 0.4, 1, 1, 0.2, 3, 0.1, null, LocalDate.of(2026, 10, 31), score, riskClass,
                score == null ? null : new RiskBreakdown(28.0, 10.0, 0.0, 2.5, 0.5), NOW, "v");
    }
}

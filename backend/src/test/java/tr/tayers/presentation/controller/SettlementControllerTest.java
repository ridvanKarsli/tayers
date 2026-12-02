package tr.tayers.presentation.controller;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Import;
import org.springframework.test.web.servlet.MockMvc;
import tr.tayers.application.dto.SettlementDetailDto;
import tr.tayers.application.dto.SettlementDetailDto.AccessInfo;
import tr.tayers.application.dto.SettlementDetailDto.ExitInfo;
import tr.tayers.application.dto.SettlementDetailDto.FireInfo;
import tr.tayers.application.dto.SettlementDetailDto.SettlementInfo;
import tr.tayers.application.exception.ResourceNotFoundException;
import tr.tayers.application.service.SettlementService;

/** Yerleşim uç noktası: bütün geometriler GeoJSON nesnesi, boş sonuçlar {@code null}. */
@WebMvcTest(controllers = SettlementController.class)
@Import(SettlementControllerTest.StubConfiguration.class)
class SettlementControllerTest {

    private static final String LINE = "{\"type\":\"LineString\",\"coordinates\":[[27.5,36.7],[27.6,36.7]]}";
    private static final Instant NOW = Instant.parse("2026-10-31T06:00:00Z");

    @Autowired
    private MockMvc mockMvc;

    @Test
    void returnsTheWholeSettlementPage() throws Exception {
        mockMvc.perform(get("/api/v1/settlements/mugla/datca/mesudiye"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("SCORED"))
                .andExpect(jsonPath("$.settlement.footprint.type").value("MultiPolygon"))
                .andExpect(jsonPath("$.access.exits[0].geometry.type").value("LineString"))
                .andExpect(jsonPath("$.access.exits[0].forestRatio").value(0.9))
                .andExpect(jsonPath("$.access.criticalNodes.type").value("MultiPoint"))
                .andExpect(jsonPath("$.access.criticalEdges").doesNotExist())
                .andExpect(jsonPath("$.access.computedAt").value("2026-10-31T06:00:00Z"))
                .andExpect(jsonPath("$.access.locationDoubt").value(false))
                .andExpect(jsonPath("$.access.roadsUnmapped").value(true))
                .andExpect(jsonPath("$.fire.historyStart").value("2016-10-31"))
                .andExpect(jsonPath("$.access.exits[0].trackRatio").value(0.1))
                .andExpect(jsonPath("$.fire.riskClass").value("Çok yüksek"))
                .andExpect(jsonPath("$.fire.riskBreakdown.exits").value(45.0))
                .andExpect(jsonPath("$.nearbyFires.type").value("FeatureCollection"));
    }

    @Test
    void settlementWithoutResultsHasNullSections() throws Exception {
        mockMvc.perform(get("/api/v1/settlements/mugla/mentese/ikizce-3"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("NOT_COMPUTED"))
                .andExpect(jsonPath("$.access").doesNotExist())
                .andExpect(jsonPath("$.nearbyFires").doesNotExist());
    }

    @Test
    void unknownSettlementIsNotFound() throws Exception {
        mockMvc.perform(get("/api/v1/settlements/mugla/datca/yok"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.detail").value("Datça ilçesinde yerleşim bulunamadı: yok"));
    }

    @TestConfiguration(proxyBeanMethods = false)
    static class StubConfiguration {

        @Bean
        SettlementService settlementService() {
            return (province, district, slug) -> switch (slug) {
                case "mesudiye" -> scored();
                case "ikizce-3" -> new SettlementDetailDto(identity("İkizce", null), "NOT_COMPUTED", null, null, null);
                default -> throw new ResourceNotFoundException("Datça ilçesinde yerleşim bulunamadı: " + slug);
            };
        }

        private static SettlementDetailDto scored() {
            AccessInfo access = new AccessInfo(
                    "strict", 1, 1, 1, 900, 367.0, 991.0, 3, true, 8,
                    List.of(new ExitInfo(1, 18672, 0.9, 0.1, LINE)),
                    "{\"type\":\"MultiPoint\",\"coordinates\":[[27.6,36.7]]}", null, NOW, "erisim-v1", false, true);
            FireInfo fire = new FireInfo(
                    0.89, true, true, 0.9, 1, 0, 1.1, 20, 0.22, null, LocalDate.of(2016, 10, 31),
                    LocalDate.of(2026, 10, 31), 85.28, "Çok yüksek",
                    new SettlementDetailDto.RiskBreakdownInfo(45.0, 22.5, 10.0, 4.45, 3.33), NOW, "yangin-v1");
            return new SettlementDetailDto(
                    identity("Mesudiye", "{\"type\":\"MultiPolygon\",\"coordinates\":[]}"), "SCORED", access, fire,
                    "{\"type\":\"FeatureCollection\",\"features\":[]}");
        }

        private static SettlementInfo identity(String name, String footprint) {
            return new SettlementInfo(
                    1, name, "mesudiye", "Muğla", "mugla", "Datça", "datca", "176305", "exact", true, 991, 367, 64,
                    27.57, 36.70, footprint);
        }
    }
}

package tr.tayers.integration;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.hamcrest.Matchers;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.context.annotation.Import;
import org.springframework.test.context.jdbc.Sql;
import org.springframework.test.web.servlet.MockMvc;
import org.testcontainers.junit.jupiter.Testcontainers;

/**
 * REST API uçtan uca: gerçek PostGIS, Flyway şeması ve analiz motorunun yazdığı biçimde örnek veri.
 *
 * <p>SQL sorgularının (yol birleştirme, mesafe süzgeci, en son sonucun seçimi) gerçek veritabanında
 * doğru çalıştığını sınar. Docker yoksa test atlanır.
 */
@SpringBootTest
@AutoConfigureMockMvc
@Testcontainers(disabledWithoutDocker = true)
@Import(PostgisContainerConfiguration.class)
@Sql("/integration/mugla-sample.sql")
@Sql(scripts = "/integration/cleanup.sql", executionPhase = Sql.ExecutionPhase.AFTER_TEST_METHOD)
class ApiIntegrationTest {

    @Autowired
    private MockMvc mockMvc;

    @Test
    void provincesAndMapComeFromTheDatabase() throws Exception {
        mockMvc.perform(get("/api/v1/provinces"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].slug").value("mugla"))
                .andExpect(jsonPath("$[0].settlementCount").value(2));
        mockMvc.perform(get("/api/v1/provinces/mugla/map"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.districts[0].name").value("Datça"))
                .andExpect(jsonPath("$.districts[0].boundary.type").value("MultiPolygon"))
                .andExpect(jsonPath("$.settlements[0].slug").value("mesudiye"))
                .andExpect(jsonPath("$.settlements[0].status").value("SCORED"))
                .andExpect(jsonPath("$.settlements[1].status").value("NOT_COMPUTED"));
    }

    @Test
    void mainRoadsLeaveOutVillageStreets() throws Exception {
        mockMvc.perform(get("/api/v1/provinces/mugla/roads"))
                .andExpect(status().isOk())
                .andExpect(content().contentTypeCompatibleWith("application/geo+json"))
                .andExpect(jsonPath("$.features[*].properties.roadClass",
                        Matchers.containsInAnyOrder("primary", "secondary")));
    }

    @Test
    void settlementPageJoinsExitsFireAndNearbyDetections() throws Exception {
        mockMvc.perform(get("/api/v1/settlements/mugla/datca/mesudiye"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("SCORED"))
                .andExpect(jsonPath("$.settlement.footprint.type").value("MultiPolygon"))
                // Ters yönde kayıtlı kenar dahil tek çizgi, yerleşimden dışarı.
                .andExpect(jsonPath("$.access.exits[0].geometry.type").value("LineString"))
                .andExpect(jsonPath("$.access.exits[0].geometry.coordinates.length()").value(3))
                .andExpect(jsonPath("$.access.exits[0].forestRatio").value(0.9))
                .andExpect(jsonPath("$.access.exits[0].trackRatio").value(0.25))
                .andExpect(jsonPath("$.access.locationDoubt").value(true))
                .andExpect(jsonPath("$.access.criticalNodes.type").value("MultiPoint"))
                .andExpect(jsonPath("$.access.criticalEdges.type").value("MultiLineString"))
                .andExpect(jsonPath("$.fire.riskClass").value("Çok yüksek"))
                .andExpect(jsonPath("$.fire.riskBreakdown.exits").value(45.0))
                .andExpect(jsonPath("$.fire.riskBreakdown.history").value(0.83))
                .andExpect(jsonPath("$.fire.historyStart").value("2016-10-31"))
                // Yalnızca puana giren ürün, pencere içinde ve 5 km çevrede.
                .andExpect(jsonPath("$.nearbyFires.features.length()").value(1))
                .andExpect(jsonPath("$.nearbyFires.features[0].properties.product").value("MODIS_SP"));
    }

    @Test
    void settlementWithoutResultsAndUnknownAddresses() throws Exception {
        mockMvc.perform(get("/api/v1/settlements/mugla/datca/yaka"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("NOT_COMPUTED"))
                .andExpect(jsonPath("$.access").doesNotExist());
        mockMvc.perform(get("/api/v1/settlements/mugla/datca/olmayan"))
                .andExpect(status().isNotFound());
    }
}

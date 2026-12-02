package tr.tayers.presentation.controller;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import tr.tayers.application.dto.BoundsDto;
import tr.tayers.application.dto.DistrictDto;
import tr.tayers.application.dto.ProvinceDto;
import tr.tayers.application.dto.ProvinceMapDto;
import tr.tayers.application.dto.ProvinceOverviewDto;
import tr.tayers.application.dto.SettlementMarkerDto;
import tr.tayers.application.exception.ResourceNotFoundException;
import tr.tayers.application.service.ProvinceService;

/** İl uç noktaları: GeoJSON'un metin değil nesne olarak gömülmesi, önbellek ve 404. */
@WebMvcTest(controllers = ProvinceController.class)
@Import(ProvinceControllerTest.StubConfiguration.class)
class ProvinceControllerTest {

    private static final ProvinceDto MUGLA =
            new ProvinceDto("Muğla", "mugla", 1, new BoundsDto(27.2, 36.3, 29.7, 37.5));

    @Autowired
    private MockMvc mockMvc;

    @Test
    void listsProvinces() throws Exception {
        mockMvc.perform(get("/api/v1/provinces"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].slug").value("mugla"))
                .andExpect(jsonPath("$[0].bounds.north").value(37.5));
    }

    @Test
    void overviewEmbedsProvinceBoundariesAsGeoJsonObjects() throws Exception {
        mockMvc.perform(get("/api/v1/provinces/overview"))
                .andExpect(status().isOk())
                .andExpect(header().string("Cache-Control", "max-age=300"))
                .andExpect(jsonPath("$[0].slug").value("mugla"))
                .andExpect(jsonPath("$[0].risk.veryHigh").value(65))
                .andExpect(jsonPath("$[0].boundary.type").value("MultiPolygon"));
    }

    @Test
    void mapEmbedsDistrictBoundariesAsGeoJsonObjects() throws Exception {
        mockMvc.perform(get("/api/v1/provinces/mugla/map"))
                .andExpect(status().isOk())
                .andExpect(header().string("Cache-Control", "max-age=300"))
                .andExpect(jsonPath("$.province.name").value("Muğla"))
                .andExpect(jsonPath("$.districts[0].boundary.type").value("MultiPolygon"))
                .andExpect(jsonPath("$.settlements[0].slug").value("mesudiye"))
                .andExpect(jsonPath("$.settlements[0].riskClass").value("Çok yüksek"));
    }


    @Test
    void roadsAreServedAsGeoJson() throws Exception {
        mockMvc.perform(get("/api/v1/provinces/mugla/roads"))
                .andExpect(status().isOk())
                .andExpect(content().contentTypeCompatibleWith("application/geo+json"))
                .andExpect(jsonPath("$.type").value("FeatureCollection"));
    }

    @Test
    void unknownProvinceIsATurkishNotFoundProblem() throws Exception {
        mockMvc.perform(get("/api/v1/provinces/aydin/map"))
                .andExpect(status().isNotFound())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.title").value("Bulunamadı"))
                .andExpect(jsonPath("$.detail").value("İl bulunamadı: aydin"));
    }

    @TestConfiguration(proxyBeanMethods = false)
    static class StubConfiguration {

        @Bean
        ProvinceService provinceService() {
            return new ProvinceService() {
                @Override
                public List<ProvinceDto> listProvinces() {
                    return List.of(MUGLA);
                }

                @Override
                public List<ProvinceOverviewDto> getOverview() {
                    return List.of(new ProvinceOverviewDto(
                            "Muğla", "mugla", 617, 73, 203, 178, 160, 65,
                            "{\"type\":\"MultiPolygon\",\"coordinates\":[]}"));
                }

                @Override
                public ProvinceMapDto getMap(String provinceSlug) {
                    requireMugla(provinceSlug);
                    return new ProvinceMapDto(
                            MUGLA,
                            List.of(new DistrictDto("Datça", "datca", "{\"type\":\"MultiPolygon\",\"coordinates\":[]}")),
                            List.of(new SettlementMarkerDto(
                                    1, "Mesudiye", "mesudiye", "Datça", "datca", 27.57, 36.70, 991, 1, 82.96,
                                    "Çok yüksek", "SCORED")));
                }

                @Override
                public String getMainRoads(String provinceSlug) {
                    requireMugla(provinceSlug);
                    return "{\"type\":\"FeatureCollection\",\"features\":[]}";
                }


                private void requireMugla(String slug) {
                    if (!"mugla".equals(slug)) {
                        throw new ResourceNotFoundException("İl bulunamadı: " + slug);
                    }
                }
            };
        }
    }
}

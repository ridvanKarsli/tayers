package tr.tayers.presentation.controller;

import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.not;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.sql.SQLException;
import java.time.Instant;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Import;
import org.springframework.dao.DataAccessResourceFailureException;
import org.springframework.http.MediaType;
import org.springframework.jdbc.BadSqlGrammarException;
import org.springframework.test.web.servlet.MockMvc;
import tr.tayers.application.dto.DataSourceDto;
import tr.tayers.application.dto.SystemStatusDto;
import tr.tayers.application.service.SystemStatusService;
import tr.tayers.presentation.ApiPaths;

/** Sunum katmanının dilim testi: yalnızca MVC katmanı yüklenir, servis sahtedir. */
// Hata testleri bilerek istisna fırlatır; beklenen yığın izleri test çıktısını kirletmesin.
@WebMvcTest(
        controllers = SystemStatusController.class,
        properties = "logging.level.tr.tayers.presentation.exception.GlobalExceptionHandler=OFF")
@Import(SystemStatusControllerTest.StubServiceConfiguration.class)
class SystemStatusControllerTest {

    private static final Instant NOW = Instant.parse("2026-10-30T12:00:00Z");

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private StubSystemStatusService service;

    @BeforeEach
    void resetStub() {
        service.answer.set(() -> new SystemStatusDto(
                "1", true, List.of(new DataSourceDto("osm", NOW, "ODbL")), NOW));
    }

    @Test
    void returnsStatusAsJson() throws Exception {
        mockMvc.perform(get(ApiPaths.SYSTEM_STATUS))
                .andExpect(status().isOk())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_JSON))
                .andExpect(jsonPath("$.schemaVersion").value("1"))
                .andExpect(jsonPath("$.dataLoaded").value(true))
                .andExpect(jsonPath("$.dataSources[0].source").value("osm"))
                .andExpect(jsonPath("$.dataSources[0].license").value("ODbL"))
                .andExpect(jsonPath("$.checkedAt").value("2026-10-30T12:00:00Z"));
    }

    @Test
    void databaseFailureBecomesServiceUnavailableProblemWithoutInternals() throws Exception {
        service.answer.set(() -> {
            throw new DataAccessResourceFailureException("connection refused: SELECT * FROM gizli_tablo");
        });

        mockMvc.perform(get(ApiPaths.SYSTEM_STATUS))
                .andExpect(status().isServiceUnavailable())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.title").value("Veri geçici olarak alınamıyor"))
                .andExpect(content().string(not(containsString("gizli_tablo"))));
    }

    @Test
    void unexpectedFailureBecomesInternalServerErrorProblem() throws Exception {
        service.answer.set(() -> {
            throw new IllegalStateException("iç ayrıntı");
        });

        mockMvc.perform(get(ApiPaths.SYSTEM_STATUS))
                .andExpect(status().isInternalServerError())
                .andExpect(jsonPath("$.title").value("Beklenmeyen hata"))
                .andExpect(content().string(not(containsString("iç ayrıntı"))));
    }

    @Test
    void permanentDatabaseErrorIsAnInternalErrorNotATemporaryOutage() throws Exception {
        service.answer.set(() -> {
            throw new BadSqlGrammarException("durum", "SELECT gizli_sutun", new SQLException("bozuk"));
        });

        mockMvc.perform(get(ApiPaths.SYSTEM_STATUS))
                .andExpect(status().isInternalServerError())
                .andExpect(content().string(not(containsString("gizli_sutun"))));
    }

    @Test
    void unknownPathStaysNotFoundAndIsNotSwallowedByCatchAllHandler() throws Exception {
        mockMvc.perform(get(ApiPaths.API_V1 + "/olmayan"))
                .andExpect(status().isNotFound());
    }

    @Test
    void allowsCrossOriginGetFromConfiguredFrontend() throws Exception {
        mockMvc.perform(get(ApiPaths.SYSTEM_STATUS).header("Origin", "http://localhost:3000"))
                .andExpect(status().isOk())
                .andExpect(header().string("Access-Control-Allow-Origin", "http://localhost:3000"));
    }

    @Test
    void rejectsCrossOriginRequestFromUnknownSite() throws Exception {
        mockMvc.perform(get(ApiPaths.SYSTEM_STATUS).header("Origin", "https://kotu-site.example"))
                .andExpect(status().isForbidden());
    }

    /** Değiştirilebilir cevaplı sahte servis. */
    static final class StubSystemStatusService implements SystemStatusService {

        private final AtomicReference<SystemStatusService> answer = new AtomicReference<>();

        @Override
        public SystemStatusDto getStatus() {
            return answer.get().getStatus();
        }
    }

    @TestConfiguration(proxyBeanMethods = false)
    static class StubServiceConfiguration {

        @Bean
        StubSystemStatusService stubSystemStatusService() {
            return new StubSystemStatusService();
        }
    }
}

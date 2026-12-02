package tr.tayers.integration;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.context.annotation.Import;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.test.web.servlet.MockMvc;
import org.testcontainers.junit.jupiter.Testcontainers;
import tr.tayers.presentation.ApiPaths;

/**
 * Şartname Bölüm 6.1/4: her migration boş bir PostgreSQL + PostGIS veritabanında çalıştırılır.
 *
 * <p>Uygulama gerçek bir PostGIS konteyneriyle açılır; Flyway migration'ları uygular. Ardından
 * tabloların, kısıtların ve uçtan uca API'nin çalıştığı doğrulanır. Docker yoksa test atlanır.
 *
 * <p>Veritabanı imajı, Docker Compose'un kullandığı {@code backend/docker/db/Dockerfile} dosyasından derlenir:
 * test ortamı ile çalışma ortamı aynıdır ve hem amd64 hem arm64 (Apple Silicon) üzerinde çalışır.
 */
@SpringBootTest
@AutoConfigureMockMvc
@Testcontainers(disabledWithoutDocker = true)
@Import(PostgisContainerConfiguration.class)
class SchemaMigrationIntegrationTest {

    @Autowired
    private JdbcClient jdbc;

    @Autowired
    private MockMvc mockMvc;

    /** Testler aynı konteyneri paylaşır; her test kendi eklediği veriyi siler (sıra bağımsızlığı). */
    @AfterEach
    void removeTestData() {
        jdbc.sql("TRUNCATE data_versions, road_edges, road_nodes RESTART IDENTITY CASCADE").update();
    }

    @Test
    void appliesAllMigrationsAndCreatesSprint1aTables() {
        List<String> tables = jdbc.sql("""
                SELECT table_name FROM information_schema.tables
                 WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
                """).query(String.class).list();

        assertThat(tables).contains(
                "admin_areas", "settlements", "road_nodes", "road_edges", "settlement_access",
                "settlement_exit_paths", "fire_exposure", "historical_fires", "data_versions", "job_runs");
        assertThat(jdbc.sql("SELECT postgis_version()").query(String.class).single()).isNotBlank();
    }

    @Test
    void secondMigrationMovesForestExitsToTheFireModule() {
        List<String> accessColumns = jdbc.sql("""
                SELECT column_name FROM information_schema.columns WHERE table_name = 'settlement_access'
                """).query(String.class).list();
        List<String> fireColumns = jdbc.sql("""
                SELECT column_name FROM information_schema.columns WHERE table_name = 'fire_exposure'
                """).query(String.class).list();

        assertThat(accessColumns).doesNotContain("forest_exits");
        assertThat(fireColumns).contains(
                "forest_exits", "non_forest_exits", "pop_per_capacity", "fires_10y_density", "forest_near_edge");
    }

    @Test
    void enforcesDomainConstraintsInTheDatabase() {
        assertThatThrownBy(() -> jdbc.sql("""
                INSERT INTO road_nodes (id, geom, is_safe_zone)
                VALUES (1, ST_SetSRID(ST_MakePoint(28.2, 36.8), 4326), TRUE)
                """).update())
                .as("güvenli bölge düğümü bir kademe taşımalıdır")
                .isInstanceOf(DataIntegrityViolationException.class);
    }

    @Test
    void statusEndpointReportsSchemaVersionAndLatestSnapshotPerSource() throws Exception {
        jdbc.sql("""
                INSERT INTO data_versions (source, file_path, downloaded_at, checksum, license) VALUES
                  ('osm', 'data/raw/osm/2026-03-01/turkey.osm.pbf', '2026-03-01T00:00:00Z', 'a1', 'ODbL'),
                  ('osm', 'data/raw/osm/2026-09-01/turkey.osm.pbf', '2026-09-01T00:00:00Z', 'b2', 'ODbL')
                """).update();

        mockMvc.perform(get(ApiPaths.SYSTEM_STATUS))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.schemaVersion").value("16"))
                .andExpect(jsonPath("$.dataLoaded").value(true))
                .andExpect(jsonPath("$.dataSources.length()").value(1))
                .andExpect(jsonPath("$.dataSources[0].downloadedAt").value("2026-09-01T00:00:00Z"));
    }
}

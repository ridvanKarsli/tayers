package tr.tayers.infrastructure.persistence;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;
import tr.tayers.domain.model.SchemaVersion;
import tr.tayers.domain.repository.SchemaVersionRepository;

/** {@link SchemaVersionRepository} uygulaması: Flyway'in geçmiş tablosunu okur. */
@Repository
public class FlywaySchemaVersionRepository implements SchemaVersionRepository {

    // Başarısız ve sürümsüz (repeatable) migration'lar hariç en son uygulanan sürüm.
    // Python analiz motoru da aynı sorguyu kullanır (Şartname Bölüm 6.1/5).
    private static final String LATEST_VERSION_SQL = """
            SELECT version
              FROM flyway_schema_history
             WHERE success AND version IS NOT NULL
             ORDER BY installed_rank DESC
             LIMIT 1
            """;

    private final JdbcClient jdbcClient;

    public FlywaySchemaVersionRepository(JdbcClient jdbcClient) {
        this.jdbcClient = jdbcClient;
    }

    @Override
    public SchemaVersion findCurrent() {
        return jdbcClient.sql(LATEST_VERSION_SQL)
                .query(String.class)
                .optional()
                .map(SchemaVersion::parse)
                .orElseThrow(() -> new IllegalStateException("Veritabanında uygulanmış migration yok."));
    }
}

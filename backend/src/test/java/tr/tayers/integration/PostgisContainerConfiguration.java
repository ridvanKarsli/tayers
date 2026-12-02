package tr.tayers.integration;

import java.nio.file.Path;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.context.annotation.Bean;
import org.testcontainers.images.builder.ImageFromDockerfile;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;

/**
 * Entegrasyon testlerinin ortak PostGIS konteyneri.
 *
 * <p>Konteyner bir Spring bean'idir: Spring Boot onu bağlam açılırken başlatır, kapanırken durdurur.
 * Aynı yapılandırmayı kullanan test sınıfları aynı bağlamı (ve konteyneri) paylaşır. İmaj, Docker
 * Compose'un kullandığı {@code backend/docker/db/Dockerfile} dosyasından derlenir: test ortamı ile
 * çalışma ortamı aynıdır ve hem amd64 hem arm64 (Apple Silicon) üzerinde çalışır.
 */
@TestConfiguration(proxyBeanMethods = false)
public class PostgisContainerConfiguration {

    /** Maven'in çalışma dizininden ({@code backend/}) veritabanı imaj tanımına yol. */
    private static final Path DB_DOCKERFILE = Path.of("docker", "db", "Dockerfile");

    @Bean
    @ServiceConnection
    PostgreSQLContainer postgis() {
        String image = new ImageFromDockerfile("tayers-db-test", false)
                .withDockerfile(DB_DOCKERFILE)
                .get();
        return new PostgreSQLContainer(DockerImageName.parse(image).asCompatibleSubstituteFor("postgres"));
    }
}

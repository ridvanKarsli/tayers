package tr.tayers.presentation.config;

import jakarta.validation.constraints.NotEmpty;
import java.util.List;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;

/**
 * Tarayıcıdan API'ye erişebilecek kökenler ({@code tayers.cors.allowed-origins}).
 *
 * @param allowedOrigins izin verilen kökenler; ör. {@code http://localhost:3000}
 */
@Validated
@ConfigurationProperties(prefix = "tayers.cors")
public record CorsProperties(@NotEmpty List<String> allowedOrigins) {

    public CorsProperties {
        allowedOrigins = allowedOrigins == null ? List.of() : List.copyOf(allowedOrigins);
    }
}

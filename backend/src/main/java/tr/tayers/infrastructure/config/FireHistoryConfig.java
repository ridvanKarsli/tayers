package tr.tayers.infrastructure.config;

import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import tr.tayers.domain.model.FireHistoryPolicy;
import tr.tayers.domain.model.FirmsSeries;

/** Geçmiş yangın penceresini ayarlardan domain politikasına çevirir. */
@Configuration(proxyBeanMethods = false)
@EnableConfigurationProperties(FireHistoryProperties.class)
public class FireHistoryConfig {

    @Bean
    public FireHistoryPolicy fireHistoryPolicy(FireHistoryProperties properties) {
        return new FireHistoryPolicy(
                properties.radiusM(),
                properties.lookbackYears(),
                new FirmsSeries(properties.firmsProducts(), properties.firmsNearRealTime()));
    }
}

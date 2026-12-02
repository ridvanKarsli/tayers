package tr.tayers.infrastructure.config;

import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.Positive;
import java.util.List;
import java.util.Map;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;

/**
 * Yerleşim sayfasındaki geçmiş yangın penceresi ({@code tayers.fire-history}).
 *
 * <p>Analiz motorunun {@code config.yaml → fire_history} değerleriyle aynı tutulmalıdır.
 *
 * @param radiusM       arama yarıçapı (metre)
 * @param lookbackYears geriye bakılan yıl
 * @param firmsProducts puana giren FIRMS standart ürünleri, uydu serisi sırasıyla
 * @param firmsNearRealTime standart ürün → hızlı (NRT) eşi
 */
@Validated
@ConfigurationProperties(prefix = "tayers.fire-history")
public record FireHistoryProperties(
        @Positive double radiusM, @Min(1) int lookbackYears, @NotEmpty List<String> firmsProducts,
        Map<String, String> firmsNearRealTime) {

    public FireHistoryProperties {
        firmsNearRealTime = firmsNearRealTime == null ? Map.of() : firmsNearRealTime;
    }
}

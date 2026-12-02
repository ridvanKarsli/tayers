package tr.tayers;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/**
 * TAYERS backend giriş noktası.
 *
 * <p>Katmanlı Clean Architecture; bağımlılık yalnızca içeri (domain'e) doğru akar:
 *
 * <pre>
 * tr.tayers
 *   presentation     REST katmanı: controller, hata yönetimi, web ayarları
 *     ↓
 *   application      kullanım senaryoları: service arayüzleri + uygulamaları, DTO'lar
 *     ↓
 *   domain           iş modelleri ve repository arayüzleri; hiçbir çerçeveye bağımlı değil
 *     ↑
 *   infrastructure   repository uygulamaları (JDBC), altyapı ayarları
 * </pre>
 *
 * <p>Kurallar {@code ArchitectureTest} ile otomatik denetlenir.
 */
@SpringBootApplication
public class TayersApplication {

    public static void main(String[] args) {
        SpringApplication.run(TayersApplication.class, args);
    }
}

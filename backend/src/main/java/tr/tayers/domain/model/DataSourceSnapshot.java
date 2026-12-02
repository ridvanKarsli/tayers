package tr.tayers.domain.model;

import java.time.Instant;
import java.util.Objects;

/**
 * Bir veri kaynağının yerel arşivdeki en son kopyası (Şartname Bölüm 11).
 *
 * @param source       kaynak adı (ör. "osm", "tuik")
 * @param downloadedAt indirilme zamanı
 * @param license      lisans adı (ör. "ODbL")
 */
public record DataSourceSnapshot(String source, Instant downloadedAt, String license) {

    public DataSourceSnapshot {
        requireText(source, "source");
        Objects.requireNonNull(downloadedAt, "downloadedAt");
        requireText(license, "license");
    }

    private static void requireText(String value, String name) {
        if (value == null || value.isBlank()) {
            throw new IllegalArgumentException(name + " boş olamaz.");
        }
    }
}

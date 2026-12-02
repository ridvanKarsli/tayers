package tr.tayers.domain.model;

import java.util.Objects;

/**
 * Veritabanının ürettiği GeoJSON metni (geometri ya da {@code FeatureCollection}).
 *
 * <p>Domain geometriyi yorumlamaz; yalnızca boş olmadığını ve bir JSON nesnesi olduğunu garanti
 * eder. Geometri hesapları PostGIS'te yapılır (Şartname Bölüm 6).
 *
 * @param json JSON nesnesi metni
 */
public record GeoJson(String json) {

    public GeoJson {
        Objects.requireNonNull(json, "json");
        String trimmed = json.strip();
        if (!trimmed.startsWith("{") || !trimmed.endsWith("}")) {
            throw new IllegalArgumentException("GeoJSON bir JSON nesnesi olmalı.");
        }
    }

    /** Hiç öğe içermeyen koleksiyon. */
    public static GeoJson emptyFeatureCollection() {
        return new GeoJson("{\"type\":\"FeatureCollection\",\"features\":[]}");
    }
}

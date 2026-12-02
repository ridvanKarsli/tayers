package tr.tayers.domain.model;

import java.util.Objects;

/**
 * Bir yerleşimin kimlik bilgileri (TÜİK–OSM eşleştirmesinin sonucu, Şartname Bölüm 7.1).
 *
 * @param id           veritabanı kimliği
 * @param name         yerleşim adı
 * @param provinceName il adı
 * @param districtName ilçe adı
 * @param tuikCode     TÜİK kodu; TÜİK karşılığı olmayan mezralarda {@code null}
 * @param matchStatus  eşleşme durumu ({@code exact}, {@code fuzzy}, {@code unmatched})
 * @param rural        kırsal mı
 * @param population   kayıtlı nüfus; bilinmiyorsa {@code null}
 * @param households   tahmini hane sayısı; bilinmiyorsa {@code null}
 * @param buildings    yerleşim alanındaki bina sayısı; bilinmiyorsa {@code null}
 * @param location     yerleşim noktası
 * @param footprint    yerleşim alanı; yoksa {@code null}
 */
public record Settlement(
        long id,
        String name,
        String provinceName,
        String districtName,
        String tuikCode,
        String matchStatus,
        boolean rural,
        Integer population,
        Integer households,
        Integer buildings,
        Coordinate location,
        GeoJson footprint) {

    public Settlement {
        Objects.requireNonNull(name, "name");
        Objects.requireNonNull(provinceName, "provinceName");
        Objects.requireNonNull(districtName, "districtName");
        Objects.requireNonNull(matchStatus, "matchStatus");
        Objects.requireNonNull(location, "location");
    }
}

package tr.tayers.domain.model;

import java.util.Objects;

/**
 * Haritadaki bir yerleşim noktası ve özet sonucu.
 *
 * @param id                veritabanı kimliği
 * @param name              yerleşim adı
 * @param districtName      ilçe adı
 * @param location          yerleşim noktası
 * @param population        kayıtlı nüfus; mezralarda {@code null}
 * @param nodeDisjointExits düğüm-ayrık çıkış sayısı; hesaplanmadıysa {@code null}
 * @param riskScore         yangın risk puanı (0-100); yoksa {@code null}
 * @param riskClass         risk sınıfı; yoksa {@code null}
 * @param status            değerlendirme durumu
 */
public record SettlementMarker(
        long id,
        String name,
        String districtName,
        Coordinate location,
        Integer population,
        Integer nodeDisjointExits,
        Double riskScore,
        String riskClass,
        AssessmentStatus status) {

    public SettlementMarker {
        Objects.requireNonNull(name, "name");
        Objects.requireNonNull(districtName, "districtName");
        Objects.requireNonNull(location, "location");
        Objects.requireNonNull(status, "status");
        if ((riskScore == null) != (riskClass == null)) {
            throw new IllegalArgumentException("Risk puanı ve sınıfı birlikte bulunmalı.");
        }
    }

    /** Adres adı dizini için ad. */
    public NamedSettlement named() {
        return new NamedSettlement(id, name);
    }
}

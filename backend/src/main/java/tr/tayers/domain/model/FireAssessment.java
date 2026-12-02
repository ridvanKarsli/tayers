package tr.tayers.domain.model;

import java.time.Instant;
import java.time.LocalDate;
import java.util.Objects;

/**
 * Yangın modülü sonucu (Şartname Bölüm 7.3).
 *
 * @param forestRatio1km    yerleşimin 1 km çevresindeki orman oranı
 * @param forestNearEdge    sınıra 200 m'den yakın orman var mı
 * @param forestContact     ormanla temaslı mı
 * @param exitForestRatio   en iyi (en az ormanlı) çıkışın koridor orman oranı
 * @param forestExits       ormandan geçen çıkış sayısı
 * @param nonForestExits    ormandan geçmeyen çıkış sayısı
 * @param popPerCapacity    nüfus ÷ darboğaz kapasitesi
 * @param fires10yCount     son 10 yılda 5 km çevredeki FIRMS tespiti
 * @param fires10yDensity   aynı tespitlerin km² başına yoğunluğu
 * @param burnedHa10y       EFFIS yanmış alanı (ha); veri yoksa {@code null}
 * @param historyCutoff     geçmiş yangın penceresinin bittiği gün (dahil değil)
 * @param riskScore         tahliye risk puanı (0-100); puanlanmadıysa {@code null}
 * @param riskClass         risk sınıfı; puanlanmadıysa {@code null}
 * @param riskBreakdown     puanın blok dökümü; puanlanmadıysa {@code null}
 * @param computedAt        hesap zamanı
 * @param dataVersion       girdi verisinin sürümü
 */
public record FireAssessment(
        Double forestRatio1km,
        Boolean forestNearEdge,
        boolean forestContact,
        Double exitForestRatio,
        Integer forestExits,
        Integer nonForestExits,
        Double popPerCapacity,
        Integer fires10yCount,
        Double fires10yDensity,
        Double burnedHa10y,
        LocalDate historyCutoff,
        Double riskScore,
        String riskClass,
        RiskBreakdown riskBreakdown,
        Instant computedAt,
        String dataVersion) {

    public FireAssessment {
        Objects.requireNonNull(historyCutoff, "historyCutoff");
        Objects.requireNonNull(computedAt, "computedAt");
        Objects.requireNonNull(dataVersion, "dataVersion");
        if ((riskScore == null) != (riskClass == null) || (riskScore == null) != (riskBreakdown == null)) {
            throw new IllegalArgumentException("Risk puanı, sınıfı ve dökümü birlikte bulunmalı.");
        }
    }

    public boolean scored() {
        return riskScore != null;
    }
}

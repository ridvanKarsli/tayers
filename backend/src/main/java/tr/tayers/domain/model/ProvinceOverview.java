package tr.tayers.domain.model;

import java.util.Objects;

/**
 * Türkiye özet haritasında bir il: sınırı ve yerleşimlerinin sayımları.
 *
 * @param name            il adı
 * @param settlementCount yerleşim sayısı
 * @param singleExit      tek bağımsız çıkışlı yerleşim sayısı
 * @param risk            risk sınıflarına göre puanlanan yerleşim sayıları
 * @param boundary        sadeleştirilmiş il sınırı (GeoJSON geometrisi)
 */
public record ProvinceOverview(
        String name, int settlementCount, int singleExit, RiskCounts risk, GeoJson boundary) {

    public ProvinceOverview {
        Objects.requireNonNull(name, "name");
        Objects.requireNonNull(risk, "risk");
        Objects.requireNonNull(boundary, "boundary");
        if (settlementCount < 0 || singleExit < 0 || singleExit > settlementCount) {
            throw new IllegalArgumentException("Yerleşim sayıları tutarsız: " + name);
        }
        if (risk.total() > settlementCount) {
            throw new IllegalArgumentException("Puanlanan yerleşim, yerleşim sayısından çok olamaz: " + name);
        }
    }

    public Slug slug() {
        return Slug.of(name);
    }

    /**
     * Risk sınıflarına göre sayımlar (Şartname Bölüm 7.3/5).
     *
     * @param low      Düşük
     * @param medium   Orta
     * @param high     Yüksek
     * @param veryHigh Çok yüksek
     */
    public record RiskCounts(int low, int medium, int high, int veryHigh) {

        public RiskCounts {
            if (low < 0 || medium < 0 || high < 0 || veryHigh < 0) {
                throw new IllegalArgumentException("Sayım negatif olamaz.");
            }
        }

        public int total() {
            return low + medium + high + veryHigh;
        }
    }
}

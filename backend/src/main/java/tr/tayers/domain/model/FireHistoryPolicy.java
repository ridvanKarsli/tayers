package tr.tayers.domain.model;

import java.time.LocalDate;
import java.util.Objects;

/**
 * Yerleşim sayfasında gösterilecek geçmiş yangınların penceresi (Şartname Bölüm 7.3/3).
 *
 * <p>Değerler analiz motorundaki {@code fire_history} ayarlarıyla aynı olmalıdır: sayfada gösterilen
 * yangınlar, puana giren yangınlardır.
 *
 * @param radiusM       yerleşim alanının çevresinde arama yarıçapı (metre)
 * @param lookbackYears kesim tarihinden geriye yıl sayısı
 * @param firmsSeries   puana giren FIRMS uydu serisi; aynı yangını iki uydu ayrı gördüğü için sayfada
 *                      da yalnızca serinin saydığı tespitler gösterilir
 */
public record FireHistoryPolicy(double radiusM, int lookbackYears, FirmsSeries firmsSeries) {

    public FireHistoryPolicy {
        Objects.requireNonNull(firmsSeries, "firmsSeries");
        if (radiusM <= 0) {
            throw new IllegalArgumentException("Yarıçap pozitif olmalı.");
        }
        if (lookbackYears < 1) {
            throw new IllegalArgumentException("Geriye bakılan yıl en az 1 olmalı.");
        }
    }

    /** Kesim tarihinde biten pencerenin ilk günü (29 Şubat, artık olmayan yılda 28 Şubat olur). */
    public LocalDate windowStart(LocalDate cutoff) {
        return cutoff.minusYears(lookbackYears);
    }
}

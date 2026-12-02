package tr.tayers.domain.model;

import java.util.Objects;

/**
 * Bir bağımsız (düğüm-ayrık) çıkış yolu.
 *
 * @param number      çıkış numarası (1'den başlar)
 * @param lengthM     güvenli bölgeye kadar uzunluk (metre)
 * @param forestRatio ilk 5 km'deki koridorun orman oranı (0-1); hesaplanmadıysa {@code null}
 * @param trackRatio  rotanın stabilize/toprak yol payı (0-1); bilinmiyorsa {@code null} (D-072)
 * @param geometry    yolun çizgisi
 */
public record ExitRoute(
        int number, double lengthM, Double forestRatio, Double trackRatio, GeoJson geometry) {

    public ExitRoute {
        Objects.requireNonNull(geometry, "geometry");
        if (number < 1) {
            throw new IllegalArgumentException("Çıkış numarası 1'den başlar.");
        }
        if (lengthM <= 0) {
            throw new IllegalArgumentException("Çıkış uzunluğu pozitif olmalı.");
        }
        if (forestRatio != null && (forestRatio < 0 || forestRatio > 1)) {
            throw new IllegalArgumentException("Orman oranı 0 ile 1 arasında olmalı.");
        }
        if (trackRatio != null && (trackRatio < 0 || trackRatio > 1)) {
            throw new IllegalArgumentException("Stabilize yol payı 0 ile 1 arasında olmalı.");
        }
    }
}

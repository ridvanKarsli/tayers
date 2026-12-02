package tr.tayers.domain.repository;

import java.time.LocalDate;
import tr.tayers.domain.model.FirmsSeries;
import tr.tayers.domain.model.GeoJson;

/** Geçmiş yangın kayıtları (FIRMS tespitleri, EFFIS yanmış alanları). */
public interface FireHistoryRepository {

    /**
     * Yerleşim alanının çevresindeki yangınlar ({@code FeatureCollection}): serinin her ürününün kendi
     * aralığındaki FIRMS tespitleri ({@link FirmsSeries#spans}) ve (varsa) EFFIS yanmış alanları.
     *
     * @param from ilk gün (dahil)
     * @param to   son gün (dahil değil)
     */
    GeoJson findNear(
            long settlementId, double radiusM, LocalDate from, LocalDate to, FirmsSeries series);
}

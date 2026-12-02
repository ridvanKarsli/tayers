package tr.tayers.infrastructure.persistence;

/**
 * Bir yerleşimin güncel sonuçlarını bağlayan SQL parçaları ({@code s} takma adlı {@code settlements}
 * satırına). Haritalar, yerleşim sayfası ve Türkiye özeti aynı "güncel sonuç" tanımını kullanır.
 */
final class LatestResultsSql {

    /** Son çekirdek motor sonucu ({@code a}). */
    static final String LATEST_ACCESS = """
            LEFT JOIN LATERAL (
                SELECT * FROM settlement_access a
                 WHERE a.settlement_id = s.id
                 ORDER BY a.computed_at DESC
                 LIMIT 1
            ) a ON TRUE
            """;

    /** Son ayar sürümüyle hesaplanmış yangın sonucu ({@code f}). */
    static final String LATEST_FIRE = """
            LEFT JOIN LATERAL (
                SELECT * FROM fire_exposure f
                 WHERE f.settlement_id = s.id
                   AND f.config_version = (
                       SELECT config_version FROM fire_exposure ORDER BY computed_at DESC LIMIT 1)
                 ORDER BY f.computed_at DESC
                 LIMIT 1
            ) f ON TRUE
            """;

    private LatestResultsSql() {
    }
}

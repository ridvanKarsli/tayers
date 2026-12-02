package tr.tayers.application.dto;

/**
 * Haritadaki bir yerleşim.
 *
 * @param slug     ilçe içinde tekil adres adı
 * @param status   değerlendirme durumu ({@code SCORED}, {@code NO_FOREST_CONTACT},
 *                 {@code NOT_EVALUATED}, {@code NOT_COMPUTED})
 */
public record SettlementMarkerDto(
        long id,
        String name,
        String slug,
        String districtName,
        String districtSlug,
        double lon,
        double lat,
        Integer population,
        Integer nodeDisjointExits,
        Double riskScore,
        String riskClass,
        String status) {
}

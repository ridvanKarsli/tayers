package tr.tayers.application.dto;

import tr.tayers.domain.model.ProvinceOverview;

/**
 * Türkiye özetinde bir il.
 *
 * @param boundaryGeoJson sadeleştirilmiş il sınırı (GeoJSON metni)
 */
public record ProvinceOverviewDto(
        String name,
        String slug,
        int settlementCount,
        int singleExit,
        int low,
        int medium,
        int high,
        int veryHigh,
        String boundaryGeoJson) {

    public static ProvinceOverviewDto from(ProvinceOverview province) {
        ProvinceOverview.RiskCounts risk = province.risk();
        return new ProvinceOverviewDto(
                province.name(),
                province.slug().value(),
                province.settlementCount(),
                province.singleExit(),
                risk.low(),
                risk.medium(),
                risk.high(),
                risk.veryHigh(),
                province.boundary().json());
    }
}

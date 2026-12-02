package tr.tayers.presentation.response;

import com.fasterxml.jackson.annotation.JsonRawValue;
import tr.tayers.application.dto.ProvinceOverviewDto;

/**
 * Türkiye özetinde bir il; {@code boundary} bir GeoJSON geometrisidir (metin değil).
 *
 * @param risk risk sınıflarına göre puanlanan yerleşim sayıları
 */
public record ProvinceOverviewResponse(
        String name, String slug, int settlementCount, int singleExit, Risk risk, @JsonRawValue String boundary) {

    public static ProvinceOverviewResponse from(ProvinceOverviewDto dto) {
        return new ProvinceOverviewResponse(
                dto.name(),
                dto.slug(),
                dto.settlementCount(),
                dto.singleExit(),
                new Risk(dto.low(), dto.medium(), dto.high(), dto.veryHigh()),
                dto.boundaryGeoJson());
    }

    /** Risk sınıflarına göre sayımlar. */
    public record Risk(int low, int medium, int high, int veryHigh) {
    }
}

package tr.tayers.application.dto;

import tr.tayers.domain.model.Province;

/** Sonuçları hesaplanmış bir il. */
public record ProvinceDto(String name, String slug, int settlementCount, BoundsDto bounds) {

    public static ProvinceDto from(Province province) {
        return new ProvinceDto(
                province.name(),
                province.slug().value(),
                province.settlementCount(),
                BoundsDto.from(province.bounds()));
    }
}

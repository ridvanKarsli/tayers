package tr.tayers.application.dto;

import tr.tayers.domain.model.District;

/**
 * Bir ilçe.
 *
 * @param boundaryGeoJson sınır geometrisi (GeoJSON metni)
 */
public record DistrictDto(String name, String slug, String boundaryGeoJson) {

    public static DistrictDto from(District district) {
        return new DistrictDto(district.name(), district.slug().value(), district.boundary().json());
    }
}

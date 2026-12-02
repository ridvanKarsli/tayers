package tr.tayers.presentation.response;

import com.fasterxml.jackson.annotation.JsonRawValue;
import java.util.List;
import tr.tayers.application.dto.DistrictDto;
import tr.tayers.application.dto.ProvinceDto;
import tr.tayers.application.dto.ProvinceMapDto;
import tr.tayers.application.dto.SettlementMarkerDto;

/**
 * İl haritası yanıtı. İlçe sınırları GeoJSON nesnesi olarak gömülür (metin olarak değil).
 *
 * @param province    il
 * @param districts   ilçeler ve sınırları
 * @param settlements yerleşim noktaları
 */
public record ProvinceMapResponse(
        ProvinceDto province, List<DistrictResponse> districts, List<SettlementMarkerDto> settlements) {

    public static ProvinceMapResponse from(ProvinceMapDto map) {
        return new ProvinceMapResponse(
                map.province(),
                map.districts().stream().map(DistrictResponse::from).toList(),
                map.settlements());
    }

    /** Bir ilçe; {@code boundary} bir GeoJSON geometrisidir. */
    public record DistrictResponse(String name, String slug, @JsonRawValue String boundary) {

        static DistrictResponse from(DistrictDto district) {
            return new DistrictResponse(district.name(), district.slug(), district.boundaryGeoJson());
        }
    }
}

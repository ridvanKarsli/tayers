package tr.tayers.application.dto;

import java.util.List;

/** Bir ilin haritası: il, ilçe sınırları ve yerleşimler. */
public record ProvinceMapDto(ProvinceDto province, List<DistrictDto> districts, List<SettlementMarkerDto> settlements) {

    public ProvinceMapDto {
        districts = List.copyOf(districts);
        settlements = List.copyOf(settlements);
    }
}

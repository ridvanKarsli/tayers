package tr.tayers.application.service;

import tr.tayers.application.dto.SettlementDetailDto;

/** Yerleşim sayfası. */
public interface SettlementService {

    /**
     * Adres adlarıyla yerleşimin bütün sonuçları ({@code /yerlesim/{il}/{ilce}/{ad}}).
     *
     * @throws tr.tayers.application.exception.ResourceNotFoundException il, ilçe ya da yerleşim yoksa
     */
    SettlementDetailDto getSettlement(String provinceSlug, String districtSlug, String settlementSlug);
}

package tr.tayers.presentation.controller;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;
import tr.tayers.application.service.SettlementService;
import tr.tayers.presentation.ApiPaths;
import tr.tayers.presentation.response.SettlementDetailResponse;

/** Yerleşim sayfası uç noktası ({@code /yerlesim/{il}/{ilce}/{ad}} sayfasının verisi). */
@RestController
public class SettlementController {

    private final SettlementService settlementService;

    public SettlementController(SettlementService settlementService) {
        this.settlementService = settlementService;
    }

    @GetMapping(ApiPaths.SETTLEMENT)
    public SettlementDetailResponse getSettlement(
            @PathVariable String provinceSlug, @PathVariable String districtSlug, @PathVariable String settlementSlug) {
        return SettlementDetailResponse.from(
                settlementService.getSettlement(provinceSlug, districtSlug, settlementSlug));
    }
}

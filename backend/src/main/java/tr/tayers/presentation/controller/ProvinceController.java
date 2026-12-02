package tr.tayers.presentation.controller;

import java.time.Duration;
import java.util.List;
import org.springframework.http.CacheControl;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;
import tr.tayers.application.dto.ProvinceDto;
import tr.tayers.application.service.ProvinceService;
import tr.tayers.presentation.ApiPaths;
import tr.tayers.presentation.response.ProvinceMapResponse;
import tr.tayers.presentation.response.ProvinceOverviewResponse;

/** İller ve il haritası uç noktaları. Sonuçlar toplu hesaplanır; yanıtlar kısa süre önbelleklenir. */
@RestController
public class ProvinceController {

    /** GeoJSON için IANA ortam türü (RFC 7946). */
    static final MediaType GEO_JSON = MediaType.parseMediaType("application/geo+json");

    private static final CacheControl CACHE = CacheControl.maxAge(Duration.ofMinutes(5));

    private final ProvinceService provinceService;

    public ProvinceController(ProvinceService provinceService) {
        this.provinceService = provinceService;
    }

    @GetMapping(ApiPaths.PROVINCES)
    public List<ProvinceDto> listProvinces() {
        return provinceService.listProvinces();
    }

    @GetMapping(ApiPaths.PROVINCES_OVERVIEW)
    public ResponseEntity<List<ProvinceOverviewResponse>> getOverview() {
        return ResponseEntity.ok()
                .cacheControl(CACHE)
                .body(provinceService.getOverview().stream().map(ProvinceOverviewResponse::from).toList());
    }

    @GetMapping(ApiPaths.PROVINCE_MAP)
    public ResponseEntity<ProvinceMapResponse> getMap(@PathVariable String provinceSlug) {
        return ResponseEntity.ok()
                .cacheControl(CACHE)
                .body(ProvinceMapResponse.from(provinceService.getMap(provinceSlug)));
    }

    @GetMapping(ApiPaths.PROVINCE_ROADS)
    public ResponseEntity<String> getMainRoads(@PathVariable String provinceSlug) {
        return ResponseEntity.ok()
                .cacheControl(CACHE)
                .contentType(GEO_JSON)
                .body(provinceService.getMainRoads(provinceSlug));
    }
}

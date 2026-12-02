package tr.tayers.presentation.response;

import com.fasterxml.jackson.annotation.JsonRawValue;
import java.time.Instant;
import java.util.List;
import tr.tayers.application.dto.SettlementDetailDto;
import tr.tayers.application.dto.SettlementDetailDto.AccessInfo;
import tr.tayers.application.dto.SettlementDetailDto.FireInfo;
import tr.tayers.application.dto.SettlementDetailDto.SettlementInfo;

/**
 * Yerleşim sayfası yanıtı. Geometri alanları GeoJSON nesnesi olarak gömülür.
 *
 * @param settlement  kimlik bilgileri
 * @param status      değerlendirme durumu
 * @param access      çekirdek motor sonucu; yoksa {@code null}
 * @param fire        yangın modülü sonucu; yoksa {@code null}
 * @param nearbyFires çevredeki geçmiş yangınlar ({@code FeatureCollection}); yoksa {@code null}
 */
public record SettlementDetailResponse(
        Identity settlement,
        String status,
        Access access,
        FireInfo fire,
        @JsonRawValue String nearbyFires) {

    public static SettlementDetailResponse from(SettlementDetailDto dto) {
        AccessInfo a = dto.access();
        return new SettlementDetailResponse(
                Identity.from(dto.settlement()),
                dto.status(),
                a == null ? null : Access.from(a),
                dto.fire(),
                dto.nearbyFiresGeoJson());
    }

    /** Kimlik bilgileri; {@code footprint} yerleşim alanı geometrisidir. */
    public record Identity(
            long id,
            String name,
            String slug,
            String provinceName,
            String provinceSlug,
            String districtName,
            String districtSlug,
            String tuikCode,
            String matchStatus,
            boolean rural,
            Integer population,
            Integer households,
            Integer buildings,
            double lon,
            double lat,
            @JsonRawValue String footprint) {

        static Identity from(SettlementInfo s) {
            return new Identity(
                    s.id(), s.name(), s.slug(), s.provinceName(), s.provinceSlug(), s.districtName(),
                    s.districtSlug(), s.tuikCode(), s.matchStatus(), s.rural(), s.population(), s.households(),
                    s.buildings(), s.lon(), s.lat(), s.footprintGeoJson());
        }
    }

    /** Çekirdek motor sonucu; kritik noktalar ve yollar GeoJSON geometrisidir. */
    public record Access(
            String safeZoneStatus,
            Integer edgeDisjointExits,
            Integer nodeDisjointExits,
            Integer worstSingleClosureExits,
            Integer bottleneckCapacityVph,
            Double householdsPerExit,
            Double popPerLane,
            Integer covaRequiredExits,
            Boolean covaDeficit,
            Integer ucsbStyleExits,
            List<Exit> exits,
            @JsonRawValue String criticalNodes,
            @JsonRawValue String criticalEdges,
            Instant computedAt,
            String dataVersion,
            boolean locationDoubt,
            boolean roadsUnmapped) {

        static Access from(AccessInfo a) {
            return new Access(
                    a.safeZoneStatus(), a.edgeDisjointExits(), a.nodeDisjointExits(), a.worstSingleClosureExits(),
                    a.bottleneckCapacityVph(), a.householdsPerExit(), a.popPerLane(), a.covaRequiredExits(),
                    a.covaDeficit(), a.ucsbStyleExits(),
                    a.exits().stream()
                            .map(e -> new Exit(
                                    e.number(), e.lengthM(), e.forestRatio(), e.trackRatio(), e.geometryGeoJson()))
                            .toList(),
                    a.criticalNodesGeoJson(), a.criticalEdgesGeoJson(), a.computedAt(), a.dataVersion(),
                    a.locationDoubt(), a.roadsUnmapped());
        }
    }

    /** Bir çıkış yolu; {@code geometry} çizgisidir. */
    public record Exit(
            int number, double lengthM, Double forestRatio, Double trackRatio, @JsonRawValue String geometry) {
    }
}

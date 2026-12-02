package tr.tayers.application.dto;

import java.time.Instant;
import java.time.LocalDate;
import java.util.List;

/**
 * Yerleşim sayfasının içeriği. Geometri alanları GeoJSON metnidir.
 *
 * @param status      değerlendirme durumu
 * @param access      çekirdek motor sonucu; hesaplanmadıysa {@code null}
 * @param fire        yangın modülü sonucu; hesaplanmadıysa {@code null}
 * @param nearbyFires yerleşimin çevresindeki geçmiş yangınlar ({@code FeatureCollection});
 *                    yangın modülü çalışmadıysa {@code null}
 */
public record SettlementDetailDto(
        SettlementInfo settlement,
        String status,
        AccessInfo access,
        FireInfo fire,
        String nearbyFiresGeoJson) {

    /** Kimlik bilgileri. */
    public record SettlementInfo(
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
            String footprintGeoJson) {
    }

    /** Çekirdek motor sonucu. */
    public record AccessInfo(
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
            List<ExitInfo> exits,
            String criticalNodesGeoJson,
            String criticalEdgesGeoJson,
            Instant computedAt,
            String dataVersion,
            boolean locationDoubt,
            boolean roadsUnmapped) {

        public AccessInfo {
            exits = List.copyOf(exits);
        }
    }

    /** Bir çıkış yolu. */
    public record ExitInfo(
            int number, double lengthM, Double forestRatio, Double trackRatio, String geometryGeoJson) {
    }

    /** Yangın modülü sonucu. */
    public record FireInfo(
            Double forestRatio1km,
            Boolean forestNearEdge,
            boolean forestContact,
            Double exitForestRatio,
            Integer forestExits,
            Integer nonForestExits,
            Double popPerCapacity,
            Integer fires10yCount,
            Double fires10yDensity,
            Double burnedHa10y,
            LocalDate historyStart,
            LocalDate historyCutoff,
            Double riskScore,
            String riskClass,
            RiskBreakdownInfo riskBreakdown,
            Instant computedAt,
            String dataVersion) {
    }

    /** Puanın blok dökümü; {@code null} blok = veri yok (D-067). */
    public record RiskBreakdownInfo(
            double exits, Double exitForest, Double capacity, Double surroundings, Double history) {
    }
}

package tr.tayers.domain.model;

import java.time.Instant;
import java.util.List;
import java.util.Objects;

/**
 * Çekirdek motor sonucu (Şartname Bölüm 7.2).
 *
 * @param safeZoneStatus          güvenli bölge kademesi ({@code strict}, {@code relaxed},
 *                                {@code district}, {@code none})
 * @param edgeDisjointExits       kenar-ayrık çıkış sayısı
 * @param nodeDisjointExits       düğüm-ayrık çıkış sayısı (sınıflama bununla yapılır)
 * @param worstSingleClosureExits tek yol kapanınca kalan en az çıkış
 * @param bottleneckCapacityVph   darboğaz kapasitesi (araç/saat)
 * @param householdsPerExit       çıkış başına hane
 * @param popPerLane              şerit başına nüfus
 * @param covaRequiredExits       Cova tablosuna göre gereken çıkış
 * @param covaDeficit             Cova tablosunu karşılamıyor mu
 * @param ucsbStyleExits          UCSB tarzı çıkış sayısı (yalnızca karşılaştırma)
 * @param exits                   bağımsız çıkış yolları
 * @param criticalNodes           kapanınca bağlantıyı koparan kavşaklar; yoksa {@code null}
 * @param criticalEdges           kapanınca bağlantıyı koparan yol parçaları; yoksa {@code null}
 * @param computedAt              hesap zamanı
 * @param dataVersion             girdi verisinin sürümü
 * @param locationDoubt           yerleşim noktasının çevresinde ne yol ne yapı izi var; konum
 *                                doğrulanmalı (DECISIONS D-079)
 * @param roadsUnmapped           yerleşim alanının içinden yol geçmiyor; çıkış en yakın yoldan
 *                                sayıldı, gerçekte daha fazla olabilir (DECISIONS D-108)
 */
public record AccessAssessment(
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
        List<ExitRoute> exits,
        GeoJson criticalNodes,
        GeoJson criticalEdges,
        Instant computedAt,
        String dataVersion,
        boolean locationDoubt,
            boolean roadsUnmapped) {

    public AccessAssessment {
        Objects.requireNonNull(safeZoneStatus, "safeZoneStatus");
        Objects.requireNonNull(computedAt, "computedAt");
        Objects.requireNonNull(dataVersion, "dataVersion");
        exits = List.copyOf(Objects.requireNonNull(exits, "exits"));
    }

    /** Güvenli bölgeye çıkış sayısı hesaplanabildi mi. */
    public boolean evaluated() {
        return nodeDisjointExits != null;
    }
}

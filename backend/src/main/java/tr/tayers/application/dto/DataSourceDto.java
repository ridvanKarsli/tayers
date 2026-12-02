package tr.tayers.application.dto;

import java.time.Instant;
import tr.tayers.domain.model.DataSourceSnapshot;

/**
 * Bir veri kaynağının en son kopyası (API sözleşmesi).
 *
 * @param source       kaynak adı (ör. "osm")
 * @param downloadedAt indirilme zamanı
 * @param license      lisans adı (ör. "ODbL")
 */
public record DataSourceDto(String source, Instant downloadedAt, String license) {

    public static DataSourceDto from(DataSourceSnapshot snapshot) {
        return new DataSourceDto(snapshot.source(), snapshot.downloadedAt(), snapshot.license());
    }
}

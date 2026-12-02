package tr.tayers.application.dto;

import java.time.Instant;
import java.util.List;
import tr.tayers.domain.model.SystemStatus;

/**
 * Sistem durumu (API sözleşmesi).
 *
 * <p>Domain nesnesi katman dışına çıkmaz: sunum katmanı yalnızca DTO'ları bilir; böylece iç model
 * değiştiğinde API sözleşmesi bozulmaz.
 *
 * @param schemaVersion veritabanına uygulanmış en son şema sürümü
 * @param dataLoaded    arşive en az bir kaynak indirilmiş mi
 * @param dataSources   her kaynağın en son kopyası (ada göre sıralı)
 * @param checkedAt     durumun okunduğu an
 */
public record SystemStatusDto(
        String schemaVersion, boolean dataLoaded, List<DataSourceDto> dataSources, Instant checkedAt) {

    public SystemStatusDto {
        dataSources = List.copyOf(dataSources);
    }

    public static SystemStatusDto from(SystemStatus status) {
        return new SystemStatusDto(
                status.schemaVersion().toString(),
                status.hasData(),
                status.dataSources().stream().map(DataSourceDto::from).toList(),
                status.checkedAt());
    }
}

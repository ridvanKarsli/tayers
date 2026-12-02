package tr.tayers.domain.model;

import java.time.Instant;
import java.util.Comparator;
import java.util.List;
import java.util.Objects;

/**
 * Sistemin anlık durumu: şema sürümü ve yerel arşivdeki veri kaynakları.
 *
 * <p>Veri kaynakları ada göre sıralı tutulur; aynı durum her zaman aynı biçimde sunulur.
 *
 * @param schemaVersion veritabanına uygulanmış en son şema sürümü
 * @param dataSources   her kaynağın en son kopyası
 * @param checkedAt     durumun okunduğu an
 */
public record SystemStatus(SchemaVersion schemaVersion, List<DataSourceSnapshot> dataSources, Instant checkedAt) {

    public SystemStatus {
        Objects.requireNonNull(schemaVersion, "schemaVersion");
        Objects.requireNonNull(dataSources, "dataSources");
        Objects.requireNonNull(checkedAt, "checkedAt");
        dataSources = dataSources.stream().sorted(Comparator.comparing(DataSourceSnapshot::source)).toList();
        long distinctSources = dataSources.stream().map(DataSourceSnapshot::source).distinct().count();
        if (distinctSources != dataSources.size()) {
            throw new IllegalArgumentException("Her veri kaynağı yalnızca bir kez yer alabilir.");
        }
    }

    /** Yerel arşive en az bir veri kaynağı indirilmiş mi? */
    public boolean hasData() {
        return !dataSources.isEmpty();
    }
}

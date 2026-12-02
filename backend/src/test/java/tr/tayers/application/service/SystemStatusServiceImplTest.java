package tr.tayers.application.service;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import org.junit.jupiter.api.Test;
import tr.tayers.application.dto.DataSourceDto;
import tr.tayers.application.dto.SystemStatusDto;
import tr.tayers.domain.model.DataSourceSnapshot;
import tr.tayers.domain.model.SchemaVersion;

/** Servis Spring'siz test edilir: depolar lambda ile, saat sabit verilir. */
class SystemStatusServiceImplTest {

    private static final Instant NOW = Instant.parse("2026-10-30T12:00:00Z");
    private static final Clock FIXED_CLOCK = Clock.fixed(NOW, ZoneOffset.UTC);

    @Test
    void combinesSchemaVersionDataSourcesAndCurrentTime() {
        Instant downloadedAt = NOW.minusSeconds(3600);
        List<DataSourceSnapshot> snapshots = List.of(
                new DataSourceSnapshot("tuik", downloadedAt, "TÜİK"),
                new DataSourceSnapshot("osm", downloadedAt, "ODbL"));
        SystemStatusService service = new SystemStatusServiceImpl(
                () -> SchemaVersion.parse("1.0"), () -> snapshots, FIXED_CLOCK);

        SystemStatusDto status = service.getStatus();

        assertThat(status.schemaVersion()).isEqualTo("1");
        assertThat(status.dataLoaded()).isTrue();
        assertThat(status.dataSources()).containsExactly(
                new DataSourceDto("osm", downloadedAt, "ODbL"),
                new DataSourceDto("tuik", downloadedAt, "TÜİK"));
        assertThat(status.checkedAt()).isEqualTo(NOW);
    }

    @Test
    void reportsNoDataWhenArchiveIsEmpty() {
        SystemStatusService service = new SystemStatusServiceImpl(
                () -> SchemaVersion.parse("1"), List::of, FIXED_CLOCK);

        assertThat(service.getStatus().dataLoaded()).isFalse();
        assertThat(service.getStatus().dataSources()).isEmpty();
    }
}

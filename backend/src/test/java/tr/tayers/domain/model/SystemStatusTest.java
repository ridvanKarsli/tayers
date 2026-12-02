package tr.tayers.domain.model;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatIllegalArgumentException;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;

class SystemStatusTest {

    private static final Instant NOW = Instant.parse("2026-10-30T12:00:00Z");
    private static final SchemaVersion V1 = SchemaVersion.parse("1");

    private static DataSourceSnapshot snapshot(String source) {
        return new DataSourceSnapshot(source, NOW, "ODbL");
    }

    @Test
    void sortsDataSourcesByNameAndDefendsAgainstOutsideChanges() {
        List<DataSourceSnapshot> input = new ArrayList<>(List.of(snapshot("tuik"), snapshot("osm")));

        SystemStatus status = new SystemStatus(V1, input, NOW);
        input.clear();

        assertThat(status.dataSources()).extracting(DataSourceSnapshot::source).containsExactly("osm", "tuik");
        assertThat(status.hasData()).isTrue();
    }

    @Test
    void reportsNoDataWhenArchiveIsEmpty() {
        assertThat(new SystemStatus(V1, List.of(), NOW).hasData()).isFalse();
    }

    @Test
    void rejectsDuplicateSources() {
        assertThatIllegalArgumentException()
                .isThrownBy(() -> new SystemStatus(V1, List.of(snapshot("osm"), snapshot("osm")), NOW));
    }

    @Test
    void snapshotRequiresSourceAndLicense() {
        assertThatIllegalArgumentException().isThrownBy(() -> new DataSourceSnapshot(" ", NOW, "ODbL"));
        assertThatIllegalArgumentException().isThrownBy(() -> new DataSourceSnapshot("osm", NOW, ""));
    }
}

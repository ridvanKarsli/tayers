package tr.tayers.domain.model;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatIllegalArgumentException;

import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

class SchemaVersionTest {

    @Test
    void parsesFlywayVersionsIgnoringSurroundingWhitespace() {
        assertThat(SchemaVersion.parse(" 2.0.3 ").parts()).containsExactly(2, 0, 3);
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "v1", "1.", ".1", "1..2", "1.a", "-1"})
    void rejectsInvalidText(String text) {
        assertThatIllegalArgumentException().isThrownBy(() -> SchemaVersion.parse(text));
    }

    @Test
    void rejectsEmptyOrNegativeParts() {
        assertThatIllegalArgumentException().isThrownBy(() -> new SchemaVersion(List.of()));
        assertThatIllegalArgumentException().isThrownBy(() -> new SchemaVersion(List.of(1, -1)));
    }

    @Test
    void comparesNumericallyNotLexically() {
        assertThat(SchemaVersion.parse("1.10")).isGreaterThan(SchemaVersion.parse("1.9"));
        assertThat(SchemaVersion.parse("2")).isGreaterThan(SchemaVersion.parse("1.99"));
        assertThat(SchemaVersion.parse("1.1")).isGreaterThan(SchemaVersion.parse("1"));
    }

    @Test
    void trailingZerosAreInsignificant() {
        assertThat(SchemaVersion.parse("1.0.0")).isEqualTo(SchemaVersion.parse("1"));
        assertThat(SchemaVersion.parse("1.0.0")).hasToString("1");
        assertThat(SchemaVersion.parse("0")).hasToString("0");
    }
}

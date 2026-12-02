package tr.tayers.domain.model;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatIllegalArgumentException;

import java.util.List;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.ValueSource;
import org.junit.jupiter.api.Test;

class SlugTest {

    @ParameterizedTest
    @CsvSource({
        "Muğla, mugla",
        "Menteşe, mentese",
        "Yeniköy (Yerkesik), yenikoy-yerkesik",
        "İKİZCE, ikizce",
        "Çakırlar, cakirlar",
        "  Eski   Datça  , eski-datca",
        "Kâzım Karabekir, kazim-karabekir",
        "Hacı-Ömer'ler, haci-omer-ler"
    })
    void turkishNamesBecomeAsciiSlugs(String name, String expected) {
        assertThat(Slug.of(name).value()).isEqualTo(expected);
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "Muğla", "a--b", "-a", "a b", "A"})
    void rejectsInvalidValues(String value) {
        assertThatIllegalArgumentException().isThrownBy(() -> new Slug(value));
    }

    @Test
    void textWithoutLettersHasNoSlug() {
        assertThatIllegalArgumentException().isThrownBy(() -> Slug.of(" () "));
    }

    @Test
    void suffixDistinguishesSameNames() {
        assertThat(Slug.of("İkizce").withSuffix(42)).isEqualTo(new Slug("ikizce-42"));
        assertThat(List.of(Slug.of("Yayla")).getFirst()).hasToString("yayla");
    }
}

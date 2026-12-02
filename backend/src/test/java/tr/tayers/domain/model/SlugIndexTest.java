package tr.tayers.domain.model;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatIllegalArgumentException;

import java.util.List;
import org.junit.jupiter.api.Test;

class SlugIndexTest {

    private final SlugIndex index = SlugIndex.of(List.of(
            new NamedSettlement(1, "Yeniköy"),
            new NamedSettlement(2, "İkizce"),
            new NamedSettlement(3, "Ikizce")));

    @Test
    void uniqueNamesKeepThePlainSlug() {
        assertThat(index.slugOf(1)).isEqualTo(new Slug("yenikoy"));
        assertThat(index.find(new Slug("yenikoy"))).contains(1L);
    }

    @Test
    void everySettlementSharingASlugGetsItsIdSoNoneStealsTheOthersAddress() {
        assertThat(index.slugOf(2)).isEqualTo(new Slug("ikizce-2"));
        assertThat(index.slugOf(3)).isEqualTo(new Slug("ikizce-3"));
        assertThat(index.find(new Slug("ikizce"))).isEmpty();
        assertThat(index.find(new Slug("ikizce-3"))).contains(3L);
    }

    @Test
    void unknownSettlementIsAnError() {
        assertThatIllegalArgumentException().isThrownBy(() -> index.slugOf(99));
    }
}

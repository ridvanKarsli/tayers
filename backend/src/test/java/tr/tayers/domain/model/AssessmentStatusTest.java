package tr.tayers.domain.model;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

class AssessmentStatusTest {

    @ParameterizedTest
    @CsvSource({
        // erişim, değerlendirildi, yangın, temas, puan → durum
        "false, false, false, false, false, NOT_COMPUTED",
        "true,  false, true,  true,  false, NOT_EVALUATED",
        "true,  true,  false, false, false, NOT_COMPUTED",
        "true,  true,  true,  false, false, NO_FOREST_CONTACT",
        "true,  true,  true,  true,  true,  SCORED",
        "true,  true,  true,  true,  false, NOT_EVALUATED"
    })
    void statusFollowsThePipeline(
            boolean access, boolean evaluated, boolean fire, boolean contact, boolean scored,
            AssessmentStatus expected) {
        assertThat(AssessmentStatus.of(access, evaluated, fire, contact, scored)).isEqualTo(expected);
    }
}

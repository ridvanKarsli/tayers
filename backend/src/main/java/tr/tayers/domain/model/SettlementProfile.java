package tr.tayers.domain.model;

import java.util.Objects;
import java.util.Optional;

/**
 * Yerleşim sayfasının bütün içeriği: kimlik, çekirdek motor ve yangın modülü sonuçları.
 *
 * @param settlement kimlik bilgileri
 * @param access     çekirdek motor sonucu; hesaplanmadıysa {@code null}
 * @param fire       yangın modülü sonucu; hesaplanmadıysa {@code null}
 */
public record SettlementProfile(Settlement settlement, AccessAssessment access, FireAssessment fire) {

    public SettlementProfile {
        Objects.requireNonNull(settlement, "settlement");
    }

    public Optional<AccessAssessment> accessResult() {
        return Optional.ofNullable(access);
    }

    public Optional<FireAssessment> fireResult() {
        return Optional.ofNullable(fire);
    }

    /** Değerlendirme durumu. */
    public AssessmentStatus status() {
        return AssessmentStatus.of(
                access != null,
                access != null && access.evaluated(),
                fire != null,
                fire != null && fire.forestContact(),
                fire != null && fire.scored());
    }
}

package tr.tayers.application.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import tr.tayers.application.dto.SettlementDetailDto;
import tr.tayers.application.exception.ResourceNotFoundException;
import tr.tayers.domain.model.FireHistoryPolicy;
import tr.tayers.domain.model.FirmsSeries;

class SettlementServiceImplTest {

    private final FakeRepositories.FireHistory history = new FakeRepositories.FireHistory();
    private final SettlementService service = new SettlementServiceImpl(
            new FakeRepositories.Provinces(),
            new FakeRepositories.Settlements(),
            history,
            new FireHistoryPolicy(5000, 10, new FirmsSeries(List.of("MODIS_SP"), Map.of())));

    @Test
    void resolvesAddressAndReturnsAllResults() {
        SettlementDetailDto detail = service.getSettlement("mugla", "datca", "mesudiye");

        assertThat(detail.status()).isEqualTo("SCORED");
        assertThat(detail.settlement().name()).isEqualTo("Mesudiye");
        assertThat(detail.settlement().provinceSlug()).isEqualTo("mugla");
        assertThat(detail.settlement().districtSlug()).isEqualTo("datca");
        assertThat(detail.access().nodeDisjointExits()).isEqualTo(1);
        assertThat(detail.access().exits()).singleElement().satisfies(e -> {
            assertThat(e.forestRatio()).isEqualTo(0.9);
            assertThat(e.geometryGeoJson()).contains("LineString");
        });
        assertThat(detail.fire().historyStart()).hasToString("2016-10-31");
        assertThat(detail.fire().riskClass()).isEqualTo("Çok yüksek");
        assertThat(detail.nearbyFiresGeoJson()).isEqualTo(FakeRepositories.FIRES.json());
        // Sayfadaki yangınlar puana giren pencere ve ürünle aynıdır.
        assertThat(history.requests).containsExactly("1:5000.0:2016-10-31:2026-10-31:[MODIS_SP]");
    }

    @Test
    void settlementWithoutResultsHasNoFireHistoryQuery() {
        SettlementDetailDto detail = service.getSettlement("mugla", "mentese", "ikizce-3");

        assertThat(detail.status()).isEqualTo("NOT_COMPUTED");
        assertThat(detail.access()).isNull();
        assertThat(detail.fire()).isNull();
        assertThat(detail.nearbyFiresGeoJson()).isNull();
        assertThat(detail.settlement().slug()).isEqualTo("ikizce-3");
        assertThat(history.requests).isEmpty();
    }

    @Test
    void unknownAddressesExplainWhatWasNotFound() {
        assertThatThrownBy(() -> service.getSettlement("mugla", "bodrum", "x"))
                .isInstanceOf(ResourceNotFoundException.class)
                .hasMessage("Muğla ilinde ilçe bulunamadı: bodrum");
        assertThatThrownBy(() -> service.getSettlement("mugla", "mentese", "ikizce"))
                .isInstanceOf(ResourceNotFoundException.class)
                .hasMessage("Menteşe ilçesinde yerleşim bulunamadı: ikizce");
        assertThatThrownBy(() -> service.getSettlement("mugla", "datca", "Mesudiye"))
                .isInstanceOf(ResourceNotFoundException.class);
    }
}

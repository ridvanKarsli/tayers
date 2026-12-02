package tr.tayers.application.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.Test;
import tr.tayers.application.dto.ProvinceMapDto;
import tr.tayers.application.dto.SettlementMarkerDto;
import tr.tayers.application.exception.ResourceNotFoundException;

class ProvinceServiceImplTest {

    private final FakeRepositories.Provinces provinces = new FakeRepositories.Provinces();
    private final ProvinceService service =
            new ProvinceServiceImpl(provinces, new FakeRepositories.Settlements());

    @Test
    void listsProvincesWithSlugsAndBounds() {
        assertThat(service.listProvinces())
                .singleElement()
                .satisfies(p -> {
                    assertThat(p.slug()).isEqualTo("mugla");
                    assertThat(p.settlementCount()).isEqualTo(3);
                    assertThat(p.bounds().west()).isEqualTo(27.2);
                });
    }

    @Test
    void overviewCarriesSlugCountsAndBoundary() {
        assertThat(service.getOverview())
                .singleElement()
                .satisfies(p -> {
                    assertThat(p.slug()).isEqualTo("mugla");
                    assertThat(p.singleExit()).isEqualTo(1);
                    assertThat(p.veryHigh()).isEqualTo(1);
                    assertThat(p.boundaryGeoJson()).contains("Polygon");
                });
    }

    @Test
    void mapGivesEverySettlementAUniqueAddressWithinItsDistrict() {
        ProvinceMapDto map = service.getMap("mugla");

        assertThat(map.province().name()).isEqualTo("Muğla");
        assertThat(map.districts()).extracting(d -> d.slug()).containsExactly("datca", "mentese");
        assertThat(map.settlements())
                .extracting(SettlementMarkerDto::districtSlug, SettlementMarkerDto::slug, SettlementMarkerDto::status)
                .containsExactly(
                        org.assertj.core.groups.Tuple.tuple("datca", "mesudiye", "SCORED"),
                        org.assertj.core.groups.Tuple.tuple("mentese", "ikizce-2", "NOT_COMPUTED"),
                        org.assertj.core.groups.Tuple.tuple("mentese", "ikizce-3", "NOT_COMPUTED"));
        assertThat(map.settlements().getFirst().riskClass()).isEqualTo("Çok yüksek");
    }


    @Test
    void roadsAskOnlyForMainRoadClasses() {
        assertThat(service.getMainRoads("mugla")).contains("FeatureCollection");
        assertThat(provinces.roadRequests).containsExactly("Muğla:motorway,trunk,primary,secondary,tertiary");
    }

    @Test
    void unknownOrMalformedProvinceIsNotFound() {
        assertThatThrownBy(() -> service.getMap("aydin"))
                .isInstanceOf(ResourceNotFoundException.class)
                .hasMessage("İl bulunamadı: aydin");
        assertThatThrownBy(() -> service.getMainRoads("Muğla")).isInstanceOf(ResourceNotFoundException.class);
    }
}

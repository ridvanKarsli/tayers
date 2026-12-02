package tr.tayers.application.service;

import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tr.tayers.application.dto.DistrictDto;
import tr.tayers.application.dto.ProvinceDto;
import tr.tayers.application.dto.ProvinceMapDto;
import tr.tayers.application.dto.ProvinceOverviewDto;
import tr.tayers.application.dto.SettlementMarkerDto;
import tr.tayers.domain.model.Province;
import tr.tayers.domain.model.SettlementMarker;
import tr.tayers.domain.model.Slug;
import tr.tayers.domain.model.SlugIndex;
import tr.tayers.domain.repository.ProvinceRepository;
import tr.tayers.domain.repository.SettlementRepository;

/** {@link ProvinceService} uygulaması. */
@Service
@Transactional(readOnly = true)
public class ProvinceServiceImpl implements ProvinceService {

    /** Haritada bağlam için gösterilen yol sınıfları; köy içi ve stabilize yollar gösterilmez. */
    static final List<String> MAIN_ROAD_CLASSES = List.of("motorway", "trunk", "primary", "secondary", "tertiary");

    private final ProvinceRepository provinceRepository;
    private final SettlementRepository settlementRepository;
    private final SlugResolver slugs;

    public ProvinceServiceImpl(ProvinceRepository provinceRepository, SettlementRepository settlementRepository) {
        this.provinceRepository = provinceRepository;
        this.settlementRepository = settlementRepository;
        this.slugs = new SlugResolver(provinceRepository);
    }

    @Override
    public List<ProvinceDto> listProvinces() {
        return provinceRepository.findAll().stream().map(ProvinceDto::from).toList();
    }

    @Override
    public List<ProvinceOverviewDto> getOverview() {
        return provinceRepository.findOverview().stream().map(ProvinceOverviewDto::from).toList();
    }

    @Override
    public ProvinceMapDto getMap(String provinceSlug) {
        Province province = slugs.province(provinceSlug);
        List<DistrictDto> districts = provinceRepository.findDistricts(province.name()).stream()
                .map(DistrictDto::from)
                .toList();
        List<SettlementMarker> markers = settlementRepository.findMarkers(province.name());
        // Adres adları ilçe içinde tekildir: dizin ilçe başına kurulur.
        Map<String, SlugIndex> indexByDistrict = markers.stream()
                .collect(Collectors.groupingBy(
                        SettlementMarker::districtName,
                        Collectors.collectingAndThen(
                                Collectors.mapping(SettlementMarker::named, Collectors.toList()), SlugIndex::of)));
        List<SettlementMarkerDto> settlements = markers.stream()
                .map(marker -> toDto(marker, indexByDistrict.get(marker.districtName())))
                .toList();
        return new ProvinceMapDto(ProvinceDto.from(province), districts, settlements);
    }

    @Override
    public String getMainRoads(String provinceSlug) {
        Province province = slugs.province(provinceSlug);
        return provinceRepository.findMainRoads(province.name(), MAIN_ROAD_CLASSES).json();
    }

    private static SettlementMarkerDto toDto(SettlementMarker marker, SlugIndex index) {
        return new SettlementMarkerDto(
                marker.id(),
                marker.name(),
                index.slugOf(marker.id()).value(),
                marker.districtName(),
                Slug.of(marker.districtName()).value(),
                marker.location().lon(),
                marker.location().lat(),
                marker.population(),
                marker.nodeDisjointExits(),
                marker.riskScore(),
                marker.riskClass(),
                marker.status().name());
    }
}

package tr.tayers.application.service;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tr.tayers.application.dto.SettlementDetailDto;
import tr.tayers.application.dto.SettlementDetailDto.AccessInfo;
import tr.tayers.application.dto.SettlementDetailDto.ExitInfo;
import tr.tayers.application.dto.SettlementDetailDto.FireInfo;
import tr.tayers.application.dto.SettlementDetailDto.SettlementInfo;
import tr.tayers.application.exception.ResourceNotFoundException;
import tr.tayers.domain.model.AccessAssessment;
import tr.tayers.domain.model.FireAssessment;
import tr.tayers.domain.model.RiskBreakdown;
import tr.tayers.domain.model.FireHistoryPolicy;
import tr.tayers.domain.model.GeoJson;
import tr.tayers.domain.model.Province;
import tr.tayers.domain.model.Settlement;
import tr.tayers.domain.model.SettlementProfile;
import tr.tayers.domain.model.Slug;
import tr.tayers.domain.model.SlugIndex;
import tr.tayers.domain.repository.FireHistoryRepository;
import tr.tayers.domain.repository.ProvinceRepository;
import tr.tayers.domain.repository.SettlementRepository;

/** {@link SettlementService} uygulaması. */
@Service
@Transactional(readOnly = true)
public class SettlementServiceImpl implements SettlementService {

    private final SettlementRepository settlementRepository;
    private final FireHistoryRepository fireHistoryRepository;
    private final FireHistoryPolicy fireHistoryPolicy;
    private final SlugResolver slugs;

    public SettlementServiceImpl(
            ProvinceRepository provinceRepository,
            SettlementRepository settlementRepository,
            FireHistoryRepository fireHistoryRepository,
            FireHistoryPolicy fireHistoryPolicy) {
        this.settlementRepository = settlementRepository;
        this.fireHistoryRepository = fireHistoryRepository;
        this.fireHistoryPolicy = fireHistoryPolicy;
        this.slugs = new SlugResolver(provinceRepository);
    }

    @Override
    public SettlementDetailDto getSettlement(String provinceSlug, String districtSlug, String settlementSlug) {
        Province province = slugs.province(provinceSlug);
        String district = slugs.district(province, districtSlug);
        SlugIndex index = SlugIndex.of(settlementRepository.findNamesInDistrict(province.name(), district));
        long id = SlugResolver.parse(settlementSlug)
                .flatMap(index::find)
                .orElseThrow(() -> new ResourceNotFoundException(
                        district + " ilçesinde yerleşim bulunamadı: " + settlementSlug));
        SettlementProfile profile = settlementRepository.findProfile(id)
                .orElseThrow(() -> new ResourceNotFoundException("Yerleşim bulunamadı: " + settlementSlug));
        String nearbyFires = profile.fireResult()
                .map(fire -> fireHistoryRepository.findNear(
                        id,
                        fireHistoryPolicy.radiusM(),
                        fireHistoryPolicy.windowStart(fire.historyCutoff()),
                        fire.historyCutoff(),
                        fireHistoryPolicy.firmsSeries()).json())
                .orElse(null);
        return new SettlementDetailDto(
                settlementInfo(profile.settlement(), index.slugOf(id)),
                profile.status().name(),
                profile.accessResult().map(SettlementServiceImpl::accessInfo).orElse(null),
                profile.fireResult().map(this::fireInfo).orElse(null),
                nearbyFires);
    }

    private static SettlementInfo settlementInfo(Settlement s, Slug slug) {
        return new SettlementInfo(
                s.id(),
                s.name(),
                slug.value(),
                s.provinceName(),
                Slug.of(s.provinceName()).value(),
                s.districtName(),
                Slug.of(s.districtName()).value(),
                s.tuikCode(),
                s.matchStatus(),
                s.rural(),
                s.population(),
                s.households(),
                s.buildings(),
                s.location().lon(),
                s.location().lat(),
                json(s.footprint()));
    }

    private static AccessInfo accessInfo(AccessAssessment a) {
        return new AccessInfo(
                a.safeZoneStatus(),
                a.edgeDisjointExits(),
                a.nodeDisjointExits(),
                a.worstSingleClosureExits(),
                a.bottleneckCapacityVph(),
                a.householdsPerExit(),
                a.popPerLane(),
                a.covaRequiredExits(),
                a.covaDeficit(),
                a.ucsbStyleExits(),
                a.exits().stream()
                        .map(e -> new ExitInfo(
                                e.number(), e.lengthM(), e.forestRatio(), e.trackRatio(), e.geometry().json()))
                        .toList(),
                json(a.criticalNodes()),
                json(a.criticalEdges()),
                a.computedAt(),
                a.dataVersion(),
                a.locationDoubt(), a.roadsUnmapped());
    }

    private FireInfo fireInfo(FireAssessment f) {
        return new FireInfo(
                f.forestRatio1km(),
                f.forestNearEdge(),
                f.forestContact(),
                f.exitForestRatio(),
                f.forestExits(),
                f.nonForestExits(),
                f.popPerCapacity(),
                f.fires10yCount(),
                f.fires10yDensity(),
                f.burnedHa10y(),
                fireHistoryPolicy.windowStart(f.historyCutoff()),
                f.historyCutoff(),
                f.riskScore(),
                f.riskClass(),
                breakdown(f.riskBreakdown()),
                f.computedAt(),
                f.dataVersion());
    }

    private static SettlementDetailDto.RiskBreakdownInfo breakdown(RiskBreakdown b) {
        return b == null ? null : new SettlementDetailDto.RiskBreakdownInfo(
                b.exits(), b.exitForest(), b.capacity(), b.surroundings(), b.history());
    }

    private static String json(GeoJson geometry) {
        return geometry == null ? null : geometry.json();
    }
}

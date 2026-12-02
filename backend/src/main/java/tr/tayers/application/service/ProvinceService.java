package tr.tayers.application.service;

import java.util.List;
import tr.tayers.application.dto.ProvinceDto;
import tr.tayers.application.dto.ProvinceMapDto;
import tr.tayers.application.dto.ProvinceOverviewDto;

/** İller ve il haritası. */
public interface ProvinceService {

    /** Sonuçları hesaplanmış iller. */
    List<ProvinceDto> listProvinces();

    /** Türkiye özeti: her ilin sınırı ve sonuç sayımları. */
    List<ProvinceOverviewDto> getOverview();

    /**
     * İlin haritası: ilçe sınırları ve yerleşimler.
     *
     * @throws tr.tayers.application.exception.ResourceNotFoundException il yoksa
     */
    ProvinceMapDto getMap(String provinceSlug);

    /**
     * İl alanındaki ana yollar (GeoJSON {@code FeatureCollection} metni).
     *
     * @throws tr.tayers.application.exception.ResourceNotFoundException il yoksa
     */
    String getMainRoads(String provinceSlug);
}

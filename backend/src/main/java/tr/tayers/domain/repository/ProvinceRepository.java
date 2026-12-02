package tr.tayers.domain.repository;

import java.util.List;
import tr.tayers.domain.model.District;
import tr.tayers.domain.model.GeoJson;
import tr.tayers.domain.model.Province;
import tr.tayers.domain.model.ProvinceOverview;

/** İller, ilçeler ve harita katmanları. */
public interface ProvinceRepository {

    /** Yerleşimi olan iller, ada göre sıralı. */
    List<Province> findAll();

    /** Türkiye özeti: yerleşimi olan her ilin sınırı ve sonuç sayımları, ada göre sıralı. */
    List<ProvinceOverview> findOverview();

    /** İlin ilçe adları, ada göre sıralı. */
    List<String> findDistrictNames(String provinceName);

    /** İlin ilçeleri ve sadeleştirilmiş sınırları. */
    List<District> findDistricts(String provinceName);

    /**
     * İl alanındaki ana yollar ({@code FeatureCollection}; her öğe bir yol sınıfı).
     *
     * @param roadClasses gösterilecek OSM yol sınıfları
     */
    GeoJson findMainRoads(String provinceName, List<String> roadClasses);
}

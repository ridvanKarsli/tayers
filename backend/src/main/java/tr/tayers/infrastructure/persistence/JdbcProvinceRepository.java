package tr.tayers.infrastructure.persistence;

import java.util.List;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;
import tr.tayers.domain.model.Bounds;
import tr.tayers.domain.model.District;
import tr.tayers.domain.model.GeoJson;
import tr.tayers.domain.model.Province;
import tr.tayers.domain.model.ProvinceOverview;
import tr.tayers.domain.model.ProvinceOverview.RiskCounts;
import tr.tayers.domain.repository.ProvinceRepository;

/** {@link ProvinceRepository} uygulaması: {@code admin_areas}, {@code settlements}, {@code road_edges}. */
@Repository
public class JdbcProvinceRepository implements ProvinceRepository {

    private static final String PROVINCES_SQL = """
            SELECT p.name, count(s.id) AS settlements,
                   ST_XMin(ST_Extent(s.point)) AS west, ST_YMin(ST_Extent(s.point)) AS south,
                   ST_XMax(ST_Extent(s.point)) AS east, ST_YMax(ST_Extent(s.point)) AS north
              FROM admin_areas p
              JOIN settlements s ON s.province_id = p.id
             WHERE p.level = 'province'
             GROUP BY p.id, p.name
             ORDER BY p.name
            """;

    // Sınırlar ~1 km'de sadeleştirilir: Türkiye ölçeğinde yeterli, 81 il birkaç yüz kilobayt tutar.
    private static final String OVERVIEW_SQL = """
            SELECT p.name, count(*) AS settlements,
                   count(*) FILTER (WHERE a.node_disjoint_exits = 1) AS single_exit,
                   count(*) FILTER (WHERE f.risk_class = 'Düşük') AS low,
                   count(*) FILTER (WHERE f.risk_class = 'Orta') AS medium,
                   count(*) FILTER (WHERE f.risk_class = 'Yüksek') AS high,
                   count(*) FILTER (WHERE f.risk_class = 'Çok yüksek') AS very_high,
                   ST_AsGeoJSON(ST_Multi(ST_SimplifyPreserveTopology(p.geom, 0.01)), 3) AS boundary
              FROM admin_areas p
              JOIN settlements s ON s.province_id = p.id
            """ + LatestResultsSql.LATEST_ACCESS + LatestResultsSql.LATEST_FIRE + """
             WHERE p.level = 'province'
             GROUP BY p.id, p.name, p.geom
             ORDER BY p.name
            """;

    private static final String DISTRICT_NAMES_SQL = """
            SELECT d.name
              FROM admin_areas d
              JOIN admin_areas p ON p.id = d.parent_id AND p.level = 'province'
             WHERE d.level = 'district' AND p.name = :province
             ORDER BY d.name
            """;

    // Sınırlar ~50 m'de sadeleştirilir: il haritası için yeterli, yükü onda birine indirir.
    private static final String DISTRICTS_SQL = """
            SELECT d.name, ST_AsGeoJSON(ST_Multi(ST_SimplifyPreserveTopology(d.geom, 0.0005)), 5) AS boundary
              FROM admin_areas d
              JOIN admin_areas p ON p.id = d.parent_id AND p.level = 'province'
             WHERE d.level = 'district' AND p.name = :province
             ORDER BY d.name
            """;

    // Yol ağı tabloları son hesaplanan alanın ağını tutar; il kutusuyla kesişen ana yollar alınır.
    // Her sınıf tek bir çoklu çizgi olur (~20 m'de sadeleştirilmiş).
    private static final String MAIN_ROADS_SQL = """
            SELECT json_build_object(
                       'type', 'FeatureCollection',
                       'features', coalesce(json_agg(feature ORDER BY road_class), '[]'::json))::text
              FROM (
                SELECT e.road_class,
                       json_build_object(
                           'type', 'Feature',
                           'properties', json_build_object('roadClass', e.road_class),
                           'geometry', ST_AsGeoJSON(ST_Simplify(ST_Collect(e.geom), 0.0002), 5)::json
                       ) AS feature
                  FROM road_edges e
                  JOIN admin_areas p ON p.level = 'province' AND p.name = :province
                 WHERE e.province_id = p.id AND e.road_class = ANY(:classes)
                 GROUP BY e.road_class
              ) roads
            """;

    private final JdbcClient jdbcClient;

    public JdbcProvinceRepository(JdbcClient jdbcClient) {
        this.jdbcClient = jdbcClient;
    }

    @Override
    public List<Province> findAll() {
        return jdbcClient.sql(PROVINCES_SQL)
                .query((rs, row) -> new Province(
                        rs.getString("name"),
                        rs.getInt("settlements"),
                        new Bounds(rs.getDouble("west"), rs.getDouble("south"), rs.getDouble("east"),
                                rs.getDouble("north"))))
                .list();
    }

    @Override
    public List<ProvinceOverview> findOverview() {
        return jdbcClient.sql(OVERVIEW_SQL)
                .query((rs, row) -> new ProvinceOverview(
                        rs.getString("name"),
                        rs.getInt("settlements"),
                        rs.getInt("single_exit"),
                        new RiskCounts(rs.getInt("low"), rs.getInt("medium"), rs.getInt("high"),
                                rs.getInt("very_high")),
                        new GeoJson(rs.getString("boundary"))))
                .list();
    }

    @Override
    public List<String> findDistrictNames(String provinceName) {
        return jdbcClient.sql(DISTRICT_NAMES_SQL).param("province", provinceName).query(String.class).list();
    }

    @Override
    public List<District> findDistricts(String provinceName) {
        return jdbcClient.sql(DISTRICTS_SQL)
                .param("province", provinceName)
                .query((rs, row) -> new District(rs.getString("name"), new GeoJson(rs.getString("boundary"))))
                .list();
    }

    @Override
    public GeoJson findMainRoads(String provinceName, List<String> roadClasses) {
        String json = jdbcClient.sql(MAIN_ROADS_SQL)
                .param("province", provinceName)
                .param("classes", roadClasses.toArray(String[]::new))
                .query(String.class)
                .single();
        return new GeoJson(json);
    }
}

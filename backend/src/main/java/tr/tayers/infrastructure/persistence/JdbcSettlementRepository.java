package tr.tayers.infrastructure.persistence;

import static tr.tayers.infrastructure.persistence.SqlRows.bool;
import static tr.tayers.infrastructure.persistence.SqlRows.decimal;
import static tr.tayers.infrastructure.persistence.SqlRows.geoJson;
import static tr.tayers.infrastructure.persistence.SqlRows.integer;

import java.sql.Array;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.stream.Collectors;
import java.util.stream.IntStream;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;
import tr.tayers.domain.model.AccessAssessment;
import tr.tayers.domain.model.AssessmentStatus;
import tr.tayers.domain.model.Coordinate;
import tr.tayers.domain.model.ExitRoute;
import tr.tayers.domain.model.FireAssessment;
import tr.tayers.domain.model.RiskBreakdown;
import tr.tayers.domain.model.GeoJson;
import tr.tayers.domain.model.NamedSettlement;
import tr.tayers.domain.model.Settlement;
import tr.tayers.domain.model.SettlementMarker;
import tr.tayers.domain.model.SettlementProfile;
import tr.tayers.domain.repository.SettlementRepository;

/**
 * {@link SettlementRepository} uygulaması.
 *
 * <p>Sonuç tabloları sürümlüdür (veri ve ayar sürümü). Erişim sonucu olarak yerleşimin en son
 * hesaplanan satırı okunur. Yangın puanları Türkiye geneli bir sıralamadır: yalnızca en son
 * kullanılan ayar sürümüyle hesaplanmış satırlar okunur; eski ayarla kalmış bir ilin puanı başka
 * bir sıralamaya aittir ve "hesaplanmadı" sayılır (DECISIONS D-054).
 */
@Repository
public class JdbcSettlementRepository implements SettlementRepository {

    private static final String MARKERS_SQL = """
            SELECT s.id, s.name, d.name AS district, ST_X(s.point) AS lon, ST_Y(s.point) AS lat,
                   s.pop_registered, a.settlement_id IS NOT NULL AS has_access, a.node_disjoint_exits,
                   f.settlement_id IS NOT NULL AS has_fire, f.forest_contact, f.risk_score, f.risk_class
              FROM settlements s
              JOIN admin_areas p ON p.id = s.province_id AND p.level = 'province'
              JOIN admin_areas d ON d.id = s.district_id
            """ + LatestResultsSql.LATEST_ACCESS + LatestResultsSql.LATEST_FIRE + """
             WHERE p.name = :province
             ORDER BY d.name, s.name, s.id
            """;

    private static final String NAMES_SQL = """
            SELECT s.id, s.name
              FROM settlements s
              JOIN admin_areas p ON p.id = s.province_id AND p.level = 'province'
              JOIN admin_areas d ON d.id = s.district_id
             WHERE p.name = :province AND d.name = :district
             ORDER BY s.id
            """;

    private static final String PROFILE_SQL = """
            SELECT s.id, s.name, p.name AS province, d.name AS district, s.tuik_code, s.match_status,
                   s.is_rural, s.pop_registered, s.households_est, s.buildings_count,
                   ST_X(s.point) AS lon, ST_Y(s.point) AS lat, ST_AsGeoJSON(s.footprint, 6) AS footprint,
                   a.settlement_id IS NOT NULL AS has_access, a.data_version AS a_data,
                   a.config_version AS a_config, a.safe_zone_status, a.edge_disjoint_exits,
                   a.node_disjoint_exits, a.worst_single_closure_exits, a.bottleneck_capacity_vph,
                   a.households_per_exit, a.pop_per_lane, a.cova_required_exits, a.cova_deficit,
                   a.ucsb_style_exits, a.location_doubt, a.roads_unmapped, a.computed_at AS a_computed,
                   (SELECT ST_AsGeoJSON(ST_Collect(n.geom), 6)
                      FROM road_nodes n WHERE n.id = ANY(a.critical_node_ids)) AS critical_nodes,
                   (SELECT ST_AsGeoJSON(ST_Collect(e.geom), 6)
                      FROM road_edges e WHERE e.id = ANY(a.critical_edge_ids)) AS critical_edges,
                   f.settlement_id IS NOT NULL AS has_fire, f.data_version AS f_data,
                   f.forest_ratio_1km, f.forest_near_edge, f.forest_contact, f.exit_forest_ratio,
                   f.forest_exits, f.non_forest_exits, f.pop_per_capacity, f.fires_10y_count,
                   f.fires_10y_density, f.burned_ha_10y, f.history_cutoff, f.risk_score, f.risk_class,
                   f.computed_at AS f_computed, f.exit_forest_ratios,
                   (f.risk_components->>'exits')::double precision AS rc_exits,
                   (f.risk_components->>'exit_forest')::double precision AS rc_exit_forest,
                   (f.risk_components->>'capacity')::double precision AS rc_capacity,
                   (f.risk_components->>'surroundings')::double precision AS rc_surroundings,
                   (f.risk_components->>'history')::double precision AS rc_history
              FROM settlements s
              JOIN admin_areas p ON p.id = s.province_id
              JOIN admin_areas d ON d.id = s.district_id
            """ + LatestResultsSql.LATEST_ACCESS + LatestResultsSql.LATEST_FIRE + """
             WHERE s.id = :id
            """;

    // Çıkış yolları kenar sırasıyla tek çizgiye birleştirilir.
    private static final String EXITS_SQL = """
            SELECT p.exit_no, p.length_m, p.track_ratio,
                   ST_AsGeoJSON(ST_LineMerge(ST_Collect(e.geom ORDER BY u.ord)), 6) AS geometry
              FROM settlement_exit_paths p
             CROSS JOIN LATERAL unnest(p.edge_ids) WITH ORDINALITY AS u(edge_id, ord)
              JOIN road_edges e ON e.id = u.edge_id
             WHERE p.settlement_id = :id AND p.data_version = :data AND p.config_version = :config
             GROUP BY p.exit_no, p.length_m, p.track_ratio
             ORDER BY p.exit_no
            """;

    private final JdbcClient jdbcClient;

    public JdbcSettlementRepository(JdbcClient jdbcClient) {
        this.jdbcClient = jdbcClient;
    }

    @Override
    public List<SettlementMarker> findMarkers(String provinceName) {
        return jdbcClient.sql(MARKERS_SQL)
                .param("province", provinceName)
                .query((rs, row) -> {
                    Integer exits = integer(rs, "node_disjoint_exits");
                    Double score = decimal(rs, "risk_score");
                    AssessmentStatus status = AssessmentStatus.of(
                            rs.getBoolean("has_access"),
                            exits != null,
                            rs.getBoolean("has_fire"),
                            Boolean.TRUE.equals(bool(rs, "forest_contact")),
                            score != null);
                    return new SettlementMarker(
                            rs.getLong("id"),
                            rs.getString("name"),
                            rs.getString("district"),
                            new Coordinate(rs.getDouble("lon"), rs.getDouble("lat")),
                            integer(rs, "pop_registered"),
                            exits,
                            score,
                            rs.getString("risk_class"),
                            status);
                })
                .list();
    }

    @Override
    public List<NamedSettlement> findNamesInDistrict(String provinceName, String districtName) {
        return jdbcClient.sql(NAMES_SQL)
                .param("province", provinceName)
                .param("district", districtName)
                .query((rs, row) -> new NamedSettlement(rs.getLong("id"), rs.getString("name")))
                .list();
    }

    @Override
    public Optional<SettlementProfile> findProfile(long settlementId) {
        return jdbcClient.sql(PROFILE_SQL)
                .param("id", settlementId)
                .query((rs, row) -> new ProfileRow(
                        new Settlement(
                                rs.getLong("id"),
                                rs.getString("name"),
                                rs.getString("province"),
                                rs.getString("district"),
                                rs.getString("tuik_code"),
                                rs.getString("match_status"),
                                rs.getBoolean("is_rural"),
                                integer(rs, "pop_registered"),
                                integer(rs, "households_est"),
                                integer(rs, "buildings_count"),
                                new Coordinate(rs.getDouble("lon"), rs.getDouble("lat")),
                                geoJson(rs, "footprint")),
                        rs.getBoolean("has_access") ? new AccessRow(
                                rs.getString("a_data"),
                                rs.getString("a_config"),
                                rs.getString("safe_zone_status"),
                                integer(rs, "edge_disjoint_exits"),
                                integer(rs, "node_disjoint_exits"),
                                integer(rs, "worst_single_closure_exits"),
                                integer(rs, "bottleneck_capacity_vph"),
                                decimal(rs, "households_per_exit"),
                                decimal(rs, "pop_per_lane"),
                                integer(rs, "cova_required_exits"),
                                bool(rs, "cova_deficit"),
                                integer(rs, "ucsb_style_exits"),
                                geoJson(rs, "critical_nodes"),
                                geoJson(rs, "critical_edges"),
                                rs.getTimestamp("a_computed").toInstant(),
                                rs.getBoolean("location_doubt"),
                                rs.getBoolean("roads_unmapped")) : null,
                        rs.getBoolean("has_fire") ? new FireAssessment(
                                decimal(rs, "forest_ratio_1km"),
                                bool(rs, "forest_near_edge"),
                                rs.getBoolean("forest_contact"),
                                decimal(rs, "exit_forest_ratio"),
                                integer(rs, "forest_exits"),
                                integer(rs, "non_forest_exits"),
                                decimal(rs, "pop_per_capacity"),
                                integer(rs, "fires_10y_count"),
                                decimal(rs, "fires_10y_density"),
                                decimal(rs, "burned_ha_10y"),
                                rs.getObject("history_cutoff", LocalDate.class),
                                decimal(rs, "risk_score"),
                                rs.getString("risk_class"),
                                breakdown(rs),
                                rs.getTimestamp("f_computed").toInstant(),
                                rs.getString("f_data")) : null,
                        exitRatios(rs.getArray("exit_forest_ratios"))))
                .optional()
                .map(this::profile);
    }

    private SettlementProfile profile(ProfileRow row) {
        if (row.access() == null) {
            return new SettlementProfile(row.settlement(), null, row.fire());
        }
        AccessRow a = row.access();
        List<ExitRoute> exits = jdbcClient.sql(EXITS_SQL)
                .param("id", row.settlement().id())
                .param("data", a.dataVersion())
                .param("config", a.configVersion())
                .query((rs, n) -> {
                    int number = rs.getInt("exit_no");
                    return new ExitRoute(
                            number,
                            rs.getDouble("length_m"),
                            row.exitRatios().get(number),
                            decimal(rs, "track_ratio"),
                            new GeoJson(rs.getString("geometry")));
                })
                .list();
        AccessAssessment access = new AccessAssessment(
                a.safeZoneStatus(), a.edgeDisjointExits(), a.nodeDisjointExits(), a.worstSingleClosureExits(),
                a.bottleneckCapacityVph(), a.householdsPerExit(), a.popPerLane(), a.covaRequiredExits(),
                a.covaDeficit(), a.ucsbStyleExits(), exits, a.criticalNodes(), a.criticalEdges(),
                a.computedAt(), a.dataVersion(), a.locationDoubt(), a.roadsUnmapped());
        return new SettlementProfile(row.settlement(), access, row.fire());
    }

    /** Çıkış numarası (1'den) → orman oranı; dizide boş eleman orman verisi yok demektir. */
    /** Puan dökümü (JSONB); puan yoksa {@code null}. */
    private static RiskBreakdown breakdown(ResultSet rs) throws SQLException {
        Double exits = decimal(rs, "rc_exits");
        return exits == null ? null : new RiskBreakdown(
                exits,
                decimal(rs, "rc_exit_forest"),
                decimal(rs, "rc_capacity"),
                decimal(rs, "rc_surroundings"),
                decimal(rs, "rc_history"));
    }

    private static Map<Integer, Double> exitRatios(Array array) throws SQLException {
        if (array == null) {
            return Map.of();
        }
        Object[] values = (Object[]) array.getArray();
        return IntStream.range(0, values.length)
                .filter(i -> values[i] != null)
                .boxed()
                .collect(Collectors.toUnmodifiableMap(i -> i + 1, i -> ((Number) values[i]).doubleValue()));
    }

    private record ProfileRow(
            Settlement settlement, AccessRow access, FireAssessment fire, Map<Integer, Double> exitRatios) {
    }

    private record AccessRow(
            String dataVersion,
            String configVersion,
            String safeZoneStatus,
            Integer edgeDisjointExits,
            Integer nodeDisjointExits,
            Integer worstSingleClosureExits,
            Integer bottleneckCapacityVph,
            Double householdsPerExit,
            Double popPerLane,
            Integer covaRequiredExits,
            Boolean covaDeficit,
            Integer ucsbStyleExits,
            GeoJson criticalNodes,
            GeoJson criticalEdges,
            Instant computedAt,
            boolean locationDoubt,
            boolean roadsUnmapped) {
    }
}

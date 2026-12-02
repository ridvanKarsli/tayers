package tr.tayers.infrastructure.persistence;

import java.time.LocalDate;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;
import tr.tayers.domain.model.FirmsSeries;
import tr.tayers.domain.model.FirmsSeries.ProductSpan;
import tr.tayers.domain.model.GeoJson;
import tr.tayers.domain.repository.FireHistoryRepository;

/**
 * {@link FireHistoryRepository} uygulaması: {@code historical_fires}.
 *
 * <p>Mesafe analiz motorundakiyle aynı ölçülür: önce dizini kullanan kaba derece süzgeci, sonra
 * {@code geography} ile metre cinsinden kesin kontrol. Uydu serisinin devir günleri analiz motorundaki
 * gibi yüklenmiş veriden okunur (her ürünün ilk günü).
 */
@Repository
public class JdbcFireHistoryRepository implements FireHistoryRepository {

    private static final String NEAR_SQL = """
            SELECT json_build_object(
                       'type', 'FeatureCollection',
                       'features', coalesce(json_agg(json_build_object(
                           'type', 'Feature',
                           'geometry', ST_AsGeoJSON(h.geom, 5)::json,
                           'properties', json_build_object(
                               'date', h.date, 'source', h.source, 'product', h.product,
                               'areaHa', h.area_ha))
                       ORDER BY h.date), '[]'::json))::text
              FROM settlements s
              JOIN historical_fires h
                ON ST_DWithin(h.geom, s.footprint,
                              :radius / (111320.0 * greatest(cos(radians(ST_Y(s.point))), 0.01)) * 1.05)
               AND ST_DWithin(h.geom::geography, s.footprint::geography, :radius)
             WHERE s.id = :id AND h.date >= :from AND h.date < :to
               AND (h.source = 'effis' OR EXISTS (
                       SELECT 1 FROM unnest(string_to_array(:products, ','), string_to_array(:froms, ',')::date[],
                                     string_to_array(:tos, ',')::date[]) AS sp(p, f, t)
                        WHERE h.product = sp.p AND h.date >= sp.f AND h.date < sp.t))
            """;

    private static final String FIRST_DAYS_SQL = """
            SELECT product, min(date) FROM historical_fires
             WHERE source = 'firms' AND product = ANY(string_to_array(:products, ','))
             GROUP BY product
            """;

    private static final String OPEN_START = "0001-01-01";
    private static final String OPEN_END = "9999-12-31";

    private final JdbcClient jdbcClient;

    public JdbcFireHistoryRepository(JdbcClient jdbcClient) {
        this.jdbcClient = jdbcClient;
    }

    @Override
    public GeoJson findNear(
            long settlementId, double radiusM, LocalDate from, LocalDate to, FirmsSeries series) {
        List<ProductSpan> spans = series.spans(firstDays(series.products()));
        String json = jdbcClient.sql(NEAR_SQL)
                .param("id", settlementId)
                .param("radius", radiusM)
                .param("from", from)
                .param("to", to)
                .param("products", join(spans.stream().map(ProductSpan::product).toList()))
                .param("froms", join(spans.stream().map(s -> bound(s.start(), OPEN_START)).toList()))
                .param("tos", join(spans.stream().map(s -> bound(s.end(), OPEN_END)).toList()))
                .query(String.class)
                .single();
        return new GeoJson(json);
    }

    private Map<String, LocalDate> firstDays(List<String> products) {
        Map<String, LocalDate> days = new HashMap<>();
        jdbcClient.sql(FIRST_DAYS_SQL)
                .param("products", join(products))
                .query((rs, n) -> days.put(rs.getString(1), rs.getObject(2, LocalDate.class)))
                .list();
        return days;
    }

    /** Diziler tek metin olarak verilir: JDBC katmanı dizi parametrelerini listeye açabilir. */
    private static String join(List<String> values) {
        return String.join(",", values);
    }

    private static String bound(LocalDate day, String open) {
        return day == null ? open : day.toString();
    }
}

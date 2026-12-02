package tr.tayers.infrastructure.persistence;

import java.sql.ResultSet;
import java.sql.SQLException;
import tr.tayers.domain.model.GeoJson;

/** {@code ResultSet}'ten boş olabilen değerleri okuma yardımcıları. */
final class SqlRows {

    private SqlRows() {
    }

    static Integer integer(ResultSet rs, String column) throws SQLException {
        return rs.getObject(column, Integer.class);
    }

    static Double decimal(ResultSet rs, String column) throws SQLException {
        return rs.getObject(column, Double.class);
    }

    static Boolean bool(ResultSet rs, String column) throws SQLException {
        return rs.getObject(column, Boolean.class);
    }

    static GeoJson geoJson(ResultSet rs, String column) throws SQLException {
        String json = rs.getString(column);
        return json == null ? null : new GeoJson(json);
    }
}

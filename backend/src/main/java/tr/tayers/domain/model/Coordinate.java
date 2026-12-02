package tr.tayers.domain.model;

/**
 * WGS84 nokta (derece).
 *
 * @param lon boylam
 * @param lat enlem
 */
public record Coordinate(double lon, double lat) {

    public Coordinate {
        if (lon < -180 || lon > 180 || lat < -90 || lat > 90) {
            throw new IllegalArgumentException("Geçersiz koordinat: " + lon + ", " + lat);
        }
    }
}

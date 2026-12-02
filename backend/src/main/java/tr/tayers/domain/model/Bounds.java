package tr.tayers.domain.model;

/**
 * WGS84 sınırlayıcı kutu (derece).
 *
 * @param west  batı boylamı
 * @param south güney enlemi
 * @param east  doğu boylamı
 * @param north kuzey enlemi
 */
public record Bounds(double west, double south, double east, double north) {

    public Bounds {
        if (west > east || south > north) {
            throw new IllegalArgumentException("Kutunun batısı doğusundan, güneyi kuzeyinden büyük olamaz.");
        }
        if (west < -180 || east > 180 || south < -90 || north > 90) {
            throw new IllegalArgumentException("Kutu WGS84 sınırlarının dışında.");
        }
    }
}

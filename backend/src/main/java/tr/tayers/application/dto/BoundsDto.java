package tr.tayers.application.dto;

import tr.tayers.domain.model.Bounds;

/** Sınırlayıcı kutu: batı, güney, doğu, kuzey (derece). */
public record BoundsDto(double west, double south, double east, double north) {

    public static BoundsDto from(Bounds bounds) {
        return new BoundsDto(bounds.west(), bounds.south(), bounds.east(), bounds.north());
    }
}

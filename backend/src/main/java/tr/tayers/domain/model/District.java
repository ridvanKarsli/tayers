package tr.tayers.domain.model;

import java.util.Objects;

/**
 * Bir ilçe ve sınırı.
 *
 * @param name     ilçe adı
 * @param boundary sınır geometrisi (haritada gösterilmek üzere sadeleştirilmiş)
 */
public record District(String name, GeoJson boundary) {

    public District {
        Objects.requireNonNull(name, "name");
        Objects.requireNonNull(boundary, "boundary");
    }

    public Slug slug() {
        return Slug.of(name);
    }
}

package tr.tayers.domain.model;

import java.util.Objects;

/**
 * Sonuçları hesaplanmış bir il.
 *
 * @param name            il adı (ör. "Muğla")
 * @param settlementCount ildeki yerleşim sayısı
 * @param bounds          yerleşimlerin kapladığı kutu (harita açılışı için)
 */
public record Province(String name, int settlementCount, Bounds bounds) {

    public Province {
        Objects.requireNonNull(name, "name");
        Objects.requireNonNull(bounds, "bounds");
        if (settlementCount < 0) {
            throw new IllegalArgumentException("Yerleşim sayısı negatif olamaz.");
        }
    }

    public Slug slug() {
        return Slug.of(name);
    }
}

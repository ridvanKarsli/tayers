package tr.tayers.domain.model;

import java.util.Objects;

/**
 * Bir yerleşimin kimliği ve adı (adres adı çözümü için).
 *
 * @param id   veritabanı kimliği
 * @param name yerleşim adı
 */
public record NamedSettlement(long id, String name) {

    public NamedSettlement {
        Objects.requireNonNull(name, "name");
    }
}

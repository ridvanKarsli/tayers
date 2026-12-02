package tr.tayers.domain.model;

import java.util.Collection;
import java.util.HashMap;
import java.util.Map;
import java.util.Optional;
import java.util.stream.Collectors;

/**
 * Bir ilçedeki yerleşimlerin adres adları.
 *
 * <p>Ad ilçede tekse adres adı yalın addır ({@code yenikoy}). Aynı adı taşıyan birden çok yerleşim
 * varsa hepsine kimlik eklenir ({@code ikizce-12}, {@code ikizce-57}); böylece hiçbiri ötekinin
 * adresini "çalmaz" ve adresler eklenme sırasına bağlı olmaz.
 */
public final class SlugIndex {

    private final Map<Long, Slug> slugById;
    private final Map<Slug, Long> idBySlug;

    private SlugIndex(Map<Long, Slug> slugById) {
        this.slugById = Map.copyOf(slugById);
        this.idBySlug = slugById.entrySet().stream()
                .collect(Collectors.toUnmodifiableMap(Map.Entry::getValue, Map.Entry::getKey));
    }

    /** Yerleşimlerden dizin kurar. */
    public static SlugIndex of(Collection<NamedSettlement> settlements) {
        Map<Slug, Long> counts = settlements.stream()
                .collect(Collectors.groupingBy(s -> Slug.of(s.name()), Collectors.counting()));
        Map<Long, Slug> slugs = new HashMap<>();
        for (NamedSettlement settlement : settlements) {
            Slug base = Slug.of(settlement.name());
            slugs.put(settlement.id(), counts.get(base) > 1 ? base.withSuffix(settlement.id()) : base);
        }
        return new SlugIndex(slugs);
    }

    /** Yerleşimin adres adı. */
    public Slug slugOf(long id) {
        Slug slug = slugById.get(id);
        if (slug == null) {
            throw new IllegalArgumentException("Dizinde olmayan yerleşim: " + id);
        }
        return slug;
    }

    /** Adres adının yerleşimi. */
    public Optional<Long> find(Slug slug) {
        return Optional.ofNullable(idBySlug.get(slug));
    }
}

package tr.tayers.domain.model;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Objects;
import java.util.regex.Pattern;
import java.util.stream.Collectors;

/**
 * Flyway şema sürümü ("1", "1.1", "2.0.3").
 *
 * <p>Sayısal parçalar olarak saklanır; böylece "1.10" &gt; "1.9" doğru sıralanır. Sondaki
 * sıfırlar anlam taşımaz: "1" ile "1.0" eşittir. Değişmez bir değer nesnesidir.
 *
 * @param parts sürümün sayısal parçaları; boş olamaz
 */
public record SchemaVersion(List<Integer> parts) implements Comparable<SchemaVersion> {

    private static final Pattern FORMAT = Pattern.compile("\\d+(\\.\\d+)*");

    public SchemaVersion {
        Objects.requireNonNull(parts, "parts");
        if (parts.isEmpty() || parts.stream().anyMatch(part -> part == null || part < 0)) {
            throw new IllegalArgumentException("Şema sürümü en az bir negatif olmayan parçadan oluşmalı.");
        }
        parts = List.copyOf(stripTrailingZeros(parts));
    }

    /**
     * Metinden sürüm üretir.
     *
     * @param text "1.1" gibi Flyway sürüm metni
     * @return sürüm
     * @throws IllegalArgumentException metin geçerli bir sürüm değilse
     */
    public static SchemaVersion parse(String text) {
        Objects.requireNonNull(text, "text");
        String cleaned = text.strip();
        if (!FORMAT.matcher(cleaned).matches()) {
            throw new IllegalArgumentException("Geçersiz şema sürümü: '" + text + "'");
        }
        return new SchemaVersion(Arrays.stream(cleaned.split("\\.")).map(Integer::valueOf).toList());
    }

    @Override
    public int compareTo(SchemaVersion other) {
        int shared = Math.min(parts.size(), other.parts.size());
        for (int index = 0; index < shared; index++) {
            int difference = Integer.compare(parts.get(index), other.parts.get(index));
            if (difference != 0) {
                return difference;
            }
        }
        return Integer.compare(parts.size(), other.parts.size());
    }

    @Override
    public String toString() {
        return parts.stream().map(String::valueOf).collect(Collectors.joining("."));
    }

    private static List<Integer> stripTrailingZeros(List<Integer> parts) {
        List<Integer> trimmed = new ArrayList<>(parts);
        while (trimmed.size() > 1 && trimmed.getLast() == 0) {
            trimmed.removeLast();
        }
        return trimmed;
    }
}

package tr.tayers.domain.model;

import java.text.Normalizer;
import java.util.Locale;
import java.util.Objects;
import java.util.regex.Pattern;

/**
 * Adres çubuğunda kullanılan ad: "Yeniköy (Yerkesik)" → {@code yenikoy-yerkesik}.
 *
 * <p>Türkçe harfler ASCII karşılıklarına çevrilir, harf ve rakam dışındakiler tireye dönüşür.
 * Kural analiz motorunun rapor dosya adlarıyla ({@code province_slug}) aynıdır.
 *
 * @param value boş olmayan, yalnızca {@code a-z}, {@code 0-9} ve tire içeren değer
 */
public record Slug(String value) {

    private static final Pattern VALID = Pattern.compile("[a-z0-9]+(-[a-z0-9]+)*");
    private static final Pattern SEPARATORS = Pattern.compile("[^a-z0-9]+");
    private static final Pattern COMBINING_MARKS = Pattern.compile("\\p{M}+");

    public Slug {
        Objects.requireNonNull(value, "value");
        if (!VALID.matcher(value).matches()) {
            throw new IllegalArgumentException("Geçersiz adres adı: '" + value + "'");
        }
    }

    /**
     * Metinden adres adı üretir.
     *
     * @throws IllegalArgumentException metinde harf ya da rakam yoksa
     */
    public static Slug of(String text) {
        Objects.requireNonNull(text, "text");
        String ascii = text
                .replace('ı', 'i').replace('İ', 'i')
                .replace('ğ', 'g').replace('Ğ', 'g')
                .replace('ş', 's').replace('Ş', 's')
                .replace('ç', 'c').replace('Ç', 'c')
                .replace('ö', 'o').replace('Ö', 'o')
                .replace('ü', 'u').replace('Ü', 'u');
        String withoutMarks = COMBINING_MARKS.matcher(Normalizer.normalize(ascii, Normalizer.Form.NFD))
                .replaceAll("");
        String joined = SEPARATORS.matcher(withoutMarks.toLowerCase(Locale.ROOT)).replaceAll("-");
        String trimmed = joined.replaceAll("^-+|-+$", "");
        if (trimmed.isEmpty()) {
            throw new IllegalArgumentException("Adres adı üretilemedi: '" + text + "'");
        }
        return new Slug(trimmed);
    }

    /** Aynı adlı iki yerleşimi ayırmak için kimlikli biçim: {@code ikizce-1234}. */
    public Slug withSuffix(long id) {
        return new Slug(value + "-" + id);
    }

    @Override
    public String toString() {
        return value;
    }
}

package tr.tayers.application.service;

import java.util.List;
import java.util.Optional;
import tr.tayers.application.exception.ResourceNotFoundException;
import tr.tayers.domain.model.Province;
import tr.tayers.domain.model.Slug;
import tr.tayers.domain.repository.ProvinceRepository;

/** Adres adlarını (il, ilçe) gerçek adlara çevirir; bulunamazsa Türkçe "bulunamadı" hatası verir. */
final class SlugResolver {

    private final ProvinceRepository provinces;

    SlugResolver(ProvinceRepository provinces) {
        this.provinces = provinces;
    }

    Province province(String provinceSlug) {
        Optional<Slug> slug = parse(provinceSlug);
        return provinces.findAll().stream()
                .filter(province -> slug.isPresent() && province.slug().equals(slug.get()))
                .findFirst()
                .orElseThrow(() -> new ResourceNotFoundException("İl bulunamadı: " + provinceSlug));
    }

    String district(Province province, String districtSlug) {
        Optional<Slug> slug = parse(districtSlug);
        List<String> names = provinces.findDistrictNames(province.name());
        return names.stream()
                .filter(name -> slug.isPresent() && Slug.of(name).equals(slug.get()))
                .findFirst()
                .orElseThrow(() -> new ResourceNotFoundException(
                        province.name() + " ilinde ilçe bulunamadı: " + districtSlug));
    }

    /** Adres çubuğundan gelen değer; geçersizse (ör. büyük harf, boşluk) boş. */
    static Optional<Slug> parse(String value) {
        try {
            return Optional.of(new Slug(value));
        } catch (IllegalArgumentException | NullPointerException invalid) {
            return Optional.empty();
        }
    }
}

package tr.tayers.domain.model;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Objects;

/**
 * Puana giren FIRMS uydu serisi (analiz motorundaki {@code fire_history.firms_products}, D-088/D-089).
 *
 * <p>Aynı yangını aynı gün birden çok uydu görür; uydular toplanırsa sayım şişer. Seri sıralı bir ürün
 * listesidir (ör. Suomi NPP → NOAA-20). Her ürün, sıradaki ürünün yüklenmiş ilk gününe kadar sayılır;
 * son ürün bugüne kadar. Ürünün hızlı (NRT) eşi aynı aralıkta sayılır. Analiz motorundaki
 * {@code series_spans} ile aynı kuraldır: sayfada gösterilen yangınlar, puana giren yangınlardır.
 *
 * @param products     standart ürünler, seri sırasıyla (ör. {@code VIIRS_SNPP_SP, VIIRS_NOAA20_SP})
 * @param nearRealTime standart ürün → hızlı eşi (ör. {@code VIIRS_SNPP_SP → VIIRS_SNPP_NRT})
 */
public record FirmsSeries(List<String> products, Map<String, String> nearRealTime) {

    public FirmsSeries {
        products = List.copyOf(Objects.requireNonNull(products, "products"));
        nearRealTime = Map.copyOf(Objects.requireNonNull(nearRealTime, "nearRealTime"));
        if (products.isEmpty()) {
            throw new IllegalArgumentException("En az bir FIRMS ürünü gerekir.");
        }
        if (!products.containsAll(nearRealTime.keySet())) {
            throw new IllegalArgumentException("Hızlı ürünü olan her ürün seride olmalı: " + nearRealTime.keySet());
        }
    }

    /**
     * Her ürünün (ve hızlı eşinin) sayıldığı aralıklar.
     *
     * @param firstDays ürün → veritabanındaki ilk günü; hiç yüklenmemiş ürün yer almaz
     */
    public List<ProductSpan> spans(Map<String, LocalDate> firstDays) {
        List<String> present = products.stream().filter(firstDays::containsKey).toList();
        List<ProductSpan> spans = new ArrayList<>();
        for (int i = 0; i < present.size(); i++) {
            String product = present.get(i);
            LocalDate start = i > 0 ? firstDays.get(product) : null;
            LocalDate end = i + 1 < present.size() ? firstDays.get(present.get(i + 1)) : null;
            spans.add(new ProductSpan(product, start, end));
            String nrt = nearRealTime.get(product);
            if (nrt != null) {
                spans.add(new ProductSpan(nrt, start, end));
            }
        }
        return List.copyOf(spans);
    }

    /**
     * Ürünün sayıldığı {@code [start, end)} aralığı; {@code null} uç açıktır.
     *
     * @param product FIRMS ürünü
     * @param start   ilk gün (dahil) ya da {@code null}
     * @param end     son gün (dahil değil) ya da {@code null}
     */
    public record ProductSpan(String product, LocalDate start, LocalDate end) {

        public ProductSpan {
            Objects.requireNonNull(product, "product");
        }
    }
}

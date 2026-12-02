package tr.tayers.domain.model;

/**
 * Tahliye risk puanının blok dökümü (DECISIONS D-067). Blokların toplamı puandır; {@code null}
 * blok, o blok için verinin olmadığını (0 sayıldığını) gösterir.
 *
 * @param exits        bağımsız çıkış sayısı bloğu
 * @param exitForest   çıkış yollarının orman oranı bloğu
 * @param capacity     hane sayısına göre çıkış yeterliliği bloğu
 * @param surroundings çevredeki orman oranı bloğu
 * @param history      geçmiş yangın bloğu
 */
public record RiskBreakdown(
        double exits, Double exitForest, Double capacity, Double surroundings, Double history) {

    public RiskBreakdown {
        for (Double part : new Double[] {exits, exitForest, capacity, surroundings, history}) {
            if (part != null && part < 0) {
                throw new IllegalArgumentException("Puan bloğu negatif olamaz.");
            }
        }
    }
}

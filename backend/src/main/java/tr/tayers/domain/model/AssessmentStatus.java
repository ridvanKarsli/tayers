package tr.tayers.domain.model;

/**
 * Bir yerleşimin değerlendirme durumu (Şartname Bölüm 7.2/5 ve 7.3/1).
 *
 * <ul>
 *   <li>{@link #NOT_COMPUTED}: çekirdek motor ya da yangın modülü bu yerleşim için çalışmadı.</li>
 *   <li>{@link #NOT_EVALUATED}: güvenli bölge ya da yol bağlantısı bulunamadı; puanlanmaz.</li>
 *   <li>{@link #NO_FOREST_CONTACT}: ormanla temaslı değil; yangın puanı verilmez.</li>
 *   <li>{@link #SCORED}: risk puanı ve sınıfı var.</li>
 * </ul>
 */
public enum AssessmentStatus {
    NOT_COMPUTED,
    NOT_EVALUATED,
    NO_FOREST_CONTACT,
    SCORED;

    /**
     * Sonuçlardan durum.
     *
     * @param accessComputed   çekirdek motor sonucu var mı
     * @param accessEvaluated  güvenli bölgeye çıkış sayısı hesaplandı mı
     * @param fireComputed     yangın modülü sonucu var mı
     * @param forestContact    ormanla temaslı mı (yangın sonucu yoksa önemsiz)
     * @param scored           risk puanı var mı
     */
    public static AssessmentStatus of(
            boolean accessComputed, boolean accessEvaluated, boolean fireComputed, boolean forestContact,
            boolean scored) {
        if (!accessComputed) {
            return NOT_COMPUTED;
        }
        if (!accessEvaluated) {
            return NOT_EVALUATED;
        }
        if (!fireComputed) {
            return NOT_COMPUTED;
        }
        if (!forestContact) {
            return NO_FOREST_CONTACT;
        }
        return scored ? SCORED : NOT_EVALUATED;
    }
}

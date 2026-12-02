package tr.tayers.presentation;

/** REST API yol sabitleri. Sürüm yolda taşınır; kırıcı değişiklik yeni sürüm demektir. */
public final class ApiPaths {

    public static final String API_V1 = "/api/v1";
    public static final String SYSTEM_STATUS = API_V1 + "/system/status";
    public static final String PROVINCES = API_V1 + "/provinces";
    public static final String PROVINCES_OVERVIEW = PROVINCES + "/overview";
    public static final String PROVINCE_MAP = PROVINCES + "/{provinceSlug}/map";
    public static final String PROVINCE_ROADS = PROVINCES + "/{provinceSlug}/roads";
    public static final String SETTLEMENT = API_V1 + "/settlements/{provinceSlug}/{districtSlug}/{settlementSlug}";

    private ApiPaths() {
        // Yalnızca sabit tutar.
    }
}

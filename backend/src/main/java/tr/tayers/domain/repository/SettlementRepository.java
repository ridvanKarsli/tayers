package tr.tayers.domain.repository;

import java.util.List;
import java.util.Optional;
import tr.tayers.domain.model.NamedSettlement;
import tr.tayers.domain.model.SettlementMarker;
import tr.tayers.domain.model.SettlementProfile;

/** Yerleşimler ve hesaplanmış sonuçları. */
public interface SettlementRepository {

    /** İlin bütün yerleşimleri, harita noktası olarak. */
    List<SettlementMarker> findMarkers(String provinceName);

    /** İlçedeki yerleşimlerin adları (adres adı çözümü için). */
    List<NamedSettlement> findNamesInDistrict(String provinceName, String districtName);

    /** Yerleşim sayfasının içeriği; yerleşim yoksa boş. */
    Optional<SettlementProfile> findProfile(long settlementId);
}

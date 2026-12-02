package tr.tayers.domain.repository;

import java.util.List;
import tr.tayers.domain.model.DataSourceSnapshot;

/** Yerel veri arşivindeki kaynakların deposu (Şartname Bölüm 11). */
public interface DataSourceRepository {

    /** Her kaynağın en son indirilen kopyası; arşiv boşsa boş liste. */
    List<DataSourceSnapshot> findLatestPerSource();
}

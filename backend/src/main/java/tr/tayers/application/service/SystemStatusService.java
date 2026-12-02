package tr.tayers.application.service;

import tr.tayers.application.dto.SystemStatusDto;

/** Sistem durumu kullanım senaryosu. Sunum katmanı yalnızca bu arayüzü bilir. */
public interface SystemStatusService {

    /** Şema sürümü ve yerel arşivdeki veri kaynaklarıyla sistemin anlık durumu. */
    SystemStatusDto getStatus();
}

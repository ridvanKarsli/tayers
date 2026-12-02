package tr.tayers.application.service;

import java.time.Clock;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tr.tayers.application.dto.SystemStatusDto;
import tr.tayers.domain.model.SystemStatus;
import tr.tayers.domain.repository.DataSourceRepository;
import tr.tayers.domain.repository.SchemaVersionRepository;

/**
 * {@link SystemStatusService} uygulaması.
 *
 * <p>Depoları domain arayüzleri üzerinden kullanır; hangi veritabanı teknolojisinin kullanıldığını
 * bilmez. Saat dışarıdan verilir, böylece testler zamanı sabitleyebilir. İki okuma tek salt-okunur
 * işlemde yapılır: şema sürümü ve kaynaklar aynı anlık görüntüden gelir.
 */
@Service
@Transactional(readOnly = true)
public class SystemStatusServiceImpl implements SystemStatusService {

    private final SchemaVersionRepository schemaVersionRepository;
    private final DataSourceRepository dataSourceRepository;
    private final Clock clock;

    public SystemStatusServiceImpl(
            SchemaVersionRepository schemaVersionRepository, DataSourceRepository dataSourceRepository, Clock clock) {
        this.schemaVersionRepository = schemaVersionRepository;
        this.dataSourceRepository = dataSourceRepository;
        this.clock = clock;
    }

    @Override
    public SystemStatusDto getStatus() {
        SystemStatus status = new SystemStatus(
                schemaVersionRepository.findCurrent(),
                dataSourceRepository.findLatestPerSource(),
                clock.instant());
        return SystemStatusDto.from(status);
    }
}

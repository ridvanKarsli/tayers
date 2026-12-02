package tr.tayers.presentation.controller;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
import tr.tayers.application.dto.SystemStatusDto;
import tr.tayers.application.service.SystemStatusService;
import tr.tayers.presentation.ApiPaths;

/** Sistem durumu uç noktası. Yalnızca servis arayüzünü bilir; iş mantığı içermez. */
@RestController
public class SystemStatusController {

    private final SystemStatusService systemStatusService;

    public SystemStatusController(SystemStatusService systemStatusService) {
        this.systemStatusService = systemStatusService;
    }

    @GetMapping(ApiPaths.SYSTEM_STATUS)
    public SystemStatusDto getStatus() {
        return systemStatusService.getStatus();
    }
}

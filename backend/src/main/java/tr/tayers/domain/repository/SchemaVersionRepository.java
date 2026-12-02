package tr.tayers.domain.repository;

import tr.tayers.domain.model.SchemaVersion;

/**
 * Veritabanına uygulanmış şema sürümünün deposu.
 *
 * <p>Arayüz domain katmanındadır, uygulaması altyapı katmanındadır (Dependency Inversion): iş
 * kuralları veritabanını değil, bu sözleşmeyi bilir.
 */
public interface SchemaVersionRepository {

    /**
     * En son başarılı migration'ın sürümü.
     *
     * @throws IllegalStateException hiç migration uygulanmamışsa (Flyway açılışta çalıştığı için
     *     normal işleyişte olamaz)
     */
    SchemaVersion findCurrent();
}

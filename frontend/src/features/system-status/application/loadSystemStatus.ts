import type { Result } from "@/shared/lib/result";
import type { SystemStatus, SystemStatusFailure } from "../domain/systemStatus";
import type { SystemStatusRepository } from "./ports";

/**
 * Kullanım senaryosu: sistem durumunu yükle.
 *
 * Sayfa bileşeni veri kaynağını değil yalnızca bu fonksiyonu bilir; kaynak (REST, önbellek,
 * statik dosya) değiştiğinde sayfa değişmez.
 */
export function loadSystemStatus(
  repository: SystemStatusRepository,
): Promise<Result<SystemStatus, SystemStatusFailure>> {
  return repository.fetchStatus();
}

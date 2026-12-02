import type { Result } from "@/shared/lib/result";
import type { SystemStatus, SystemStatusFailure } from "../domain/systemStatus";

/** Giden port: sistem durumunu bir kaynaktan (bugün REST API) okur. */
export interface SystemStatusRepository {
  fetchStatus(): Promise<Result<SystemStatus, SystemStatusFailure>>;
}

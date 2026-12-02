import type { Result } from "@/shared/lib/result";
import type { OverviewLoadFailure, ProvinceOverview } from "../domain/overview";

/** Giden port: Türkiye özeti (bugün REST API). */
export interface OverviewRepository {
  loadOverview(): Promise<Result<readonly ProvinceOverview[], OverviewLoadFailure>>;
}

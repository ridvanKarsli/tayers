import type { Result } from "@/shared/lib/result";
import type { OverviewLoadFailure, ProvinceOverview } from "../domain/overview";
import type { OverviewRepository } from "./ports";

/** Kullanım senaryosu: Türkiye özeti. */
export function loadOverview(
  repository: OverviewRepository,
): Promise<Result<readonly ProvinceOverview[], OverviewLoadFailure>> {
  return repository.loadOverview();
}

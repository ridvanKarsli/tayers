import type { Result } from "@/shared/lib/result";
import type { DetailLoadFailure, SettlementDetail } from "../domain/settlementDetail";

/** Giden port: yerleşim sayfasının verisi (bugün REST API). */
export interface SettlementDetailRepository {
  load(
    provinceSlug: string,
    districtSlug: string,
    settlementSlug: string,
  ): Promise<Result<SettlementDetail, DetailLoadFailure>>;
}

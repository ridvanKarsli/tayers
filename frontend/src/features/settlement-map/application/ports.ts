import type { Result } from "@/shared/lib/result";
import type { MapLoadFailure, ProvinceMap, ProvinceSummary } from "../domain/provinceMap";

/** Giden port: il listesi ve il haritası (bugün REST API). */
export interface ProvinceMapRepository {
  listProvinces(): Promise<Result<readonly ProvinceSummary[], MapLoadFailure>>;
  loadProvinceMap(provinceSlug: string): Promise<Result<ProvinceMap, MapLoadFailure>>;
}

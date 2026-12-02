import type { Result } from "@/shared/lib/result";
import type { MapLoadFailure, ProvinceMap, ProvinceSummary } from "../domain/provinceMap";
import type { ProvinceMapRepository } from "./ports";

/** Kullanım senaryosu: sonuçları hesaplanmış iller. */
export function listProvinces(
  repository: ProvinceMapRepository,
): Promise<Result<readonly ProvinceSummary[], MapLoadFailure>> {
  return repository.listProvinces();
}

/** Kullanım senaryosu: bir ilin haritası. */
export function loadProvinceMap(
  repository: ProvinceMapRepository,
  provinceSlug: string,
): Promise<Result<ProvinceMap, MapLoadFailure>> {
  return repository.loadProvinceMap(provinceSlug);
}

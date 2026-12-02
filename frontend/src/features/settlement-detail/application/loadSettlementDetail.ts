import type { Result } from "@/shared/lib/result";
import type { DetailLoadFailure, SettlementDetail } from "../domain/settlementDetail";
import type { SettlementDetailRepository } from "./ports";

/** Kullanım senaryosu: `/yerlesim/{il}/{ilce}/{ad}` adresindeki yerleşimi yükle. */
export function loadSettlementDetail(
  repository: SettlementDetailRepository,
  address: { readonly province: string; readonly district: string; readonly settlement: string },
): Promise<Result<SettlementDetail, DetailLoadFailure>> {
  return repository.load(address.province, address.district, address.settlement);
}

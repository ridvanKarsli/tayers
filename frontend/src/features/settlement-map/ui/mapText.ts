import { STATUS_LABELS } from "@/shared/assessment/assessment";
import type { MapLoadFailure, SettlementPoint } from "../domain/provinceMap";

/** İl haritasında kullanıcıya gösterilen metinler. */

const numberFormat = new Intl.NumberFormat("tr-TR");

export function describeExits(point: SettlementPoint): string {
  if (point.nodeDisjointExits === null) {
    return "Çıkış sayısı hesaplanamadı";
  }
  if (point.nodeDisjointExits === 0) {
    return "Güvenli bölgeye yol bulunamadı";
  }
  return point.nodeDisjointExits === 1
    ? "Tek bağımsız çıkış"
    : `${point.nodeDisjointExits} bağımsız çıkış`;
}

export function describeRisk(point: SettlementPoint): string {
  if (point.riskClass === null || point.riskScore === null) {
    return STATUS_LABELS[point.status];
  }
  return `${point.riskClass} tahliye riski (${point.riskScore.toLocaleString("tr-TR", { maximumFractionDigits: 0 })}/100)`;
}

export function describePopulation(point: SettlementPoint): string {
  return point.population === null
    ? "Nüfus bilinmiyor"
    : `${numberFormat.format(point.population)} kişi`;
}

export function describeMapFailure(failure: MapLoadFailure): string {
  switch (failure) {
    case "not-found":
      return "Bu il için hesaplanmış sonuç yok.";
    case "invalid-response":
    case "unreachable":
      return "Bilgiler şu anda yüklenemiyor. Lütfen biraz sonra yeniden deneyin.";
  }
}

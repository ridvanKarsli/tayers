import type { Geometry } from "geojson";

/** Türkiye özeti: illerin sınırı ve sonuç sayımları. Saf; çerçeveye bağımlı değildir. */

export interface RiskCounts {
  readonly low: number;
  readonly medium: number;
  readonly high: number;
  readonly veryHigh: number;
}

export interface ProvinceOverview {
  readonly name: string;
  readonly slug: string;
  readonly settlementCount: number;
  readonly singleExit: number;
  readonly risk: RiskCounts;
  readonly boundary: Geometry;
}

export type OverviewLoadFailure = "unreachable" | "invalid-response";

/** Haritada boyanan ölçü. */
export const OVERVIEW_METRICS = ["risk", "single-exit"] as const;

export type OverviewMetric = (typeof OVERVIEW_METRICS)[number];

export const METRIC_LABELS: Readonly<Record<OverviewMetric, string>> = {
  risk: "Tahliye riski yüksek ya da çok yüksek olan yerleşimlerin payı",
  "single-exit": "Tek çıkışlı yerleşim oranı",
};

/** Kısa düğme adları. */
export const METRIC_SHORT_LABELS: Readonly<Record<OverviewMetric, string>> = {
  risk: "Yangında tahliye riski",
  "single-exit": "Tek çıkışlı yerleşimler",
};

export function scoredCount(risk: RiskCounts): number {
  return risk.low + risk.medium + risk.high + risk.veryHigh;
}

/**
 * İlin ölçü değeri (0–1).
 *
 * İkisinin de paydası ilin bütün yerleşimleridir (D-106):
 * - Risk: Yüksek + Çok yüksek tahliye riskli yerleşimlerin payı. Çevresinde yangına yatkın örtü
 *   olmayan yerleşim puanlanmaz ve riskli sayılmaz. Payda yalnızca puanlananlar olsaydı ormanı az
 *   olan il (ör. Muş: 481 yerleşimden 54'ü puanlanır) birkaç düzine köyden hesaplanan oranla en
 *   riskli il gibi görünürdü.
 * - Tek çıkış: tek bağımsız çıkışı olanların payı.
 *
 * İlde yerleşim yoksa `null`: pay yoktur, sıfır değildir.
 */
export function metricValue(province: ProvinceOverview, metric: OverviewMetric): number | null {
  if (province.settlementCount === 0) {
    return null;
  }
  const count =
    metric === "risk" ? province.risk.high + province.risk.veryHigh : province.singleExit;
  return count / province.settlementCount;
}

/** Renk basamaklarının alt sınırları; basamak sayısı = sınır sayısı + 1. */
export const METRIC_BREAKS: Readonly<Record<OverviewMetric, readonly number[]>> = {
  // İllerin dağılımına göre (2026-11): yarısı %10'un altında, en yüksekler Artvin %44, Kastamonu %37.
  risk: [0.05, 0.1, 0.2, 0.3],
  "single-exit": [0.1, 0.15, 0.2, 0.3],
};

/** Değerin renk basamağı (0 en açık); değer yoksa `null`. */
export function metricStep(value: number | null, breaks: readonly number[]): number | null {
  if (value === null) {
    return null;
  }
  return breaks.filter((limit) => value >= limit).length;
}

/** Basamağın yazıyla gösterimi (ör. "%20 – %35", "%65 ve üstü"). */
export function stepLabel(step: number, breaks: readonly number[]): string {
  const percent = (value: number): string => `%${Math.round(value * 100)}`;
  if (step === 0) {
    return `${percent(breaks[0] ?? 0)} altı`;
  }
  const lower = breaks[step - 1] ?? 0;
  const upper = breaks[step];
  return upper === undefined
    ? `${percent(lower)} ve üstü`
    : `${percent(lower)} – ${percent(upper)}`;
}

export interface NationalTotals {
  readonly provinces: number;
  readonly settlements: number;
  readonly singleExit: number;
  readonly scored: number;
  readonly veryHigh: number;
}

export function nationalTotals(provinces: readonly ProvinceOverview[]): NationalTotals {
  return provinces.reduce<NationalTotals>(
    (sum, p) => ({
      provinces: sum.provinces + 1,
      settlements: sum.settlements + p.settlementCount,
      singleExit: sum.singleExit + p.singleExit,
      scored: sum.scored + scoredCount(p.risk),
      veryHigh: sum.veryHigh + p.risk.veryHigh,
    }),
    { provinces: 0, settlements: 0, singleExit: 0, scored: 0, veryHigh: 0 },
  );
}

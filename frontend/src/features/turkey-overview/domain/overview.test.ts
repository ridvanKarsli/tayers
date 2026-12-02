import { describe, expect, it } from "vitest";
import {
  METRIC_BREAKS,
  metricStep,
  metricValue,
  nationalTotals,
  stepLabel,
  type ProvinceOverview,
} from "./overview";

const province = (overrides: Partial<ProvinceOverview> = {}): ProvinceOverview => ({
  name: "Rize",
  slug: "rize",
  settlementCount: 640,
  singleExit: 188,
  risk: { low: 77, medium: 141, high: 219, veryHigh: 159 },
  boundary: { type: "MultiPolygon", coordinates: [] },
  ...overrides,
});

describe("Türkiye özeti", () => {
  it("risk payını ilin bütün yerleşimleri içinde hesaplar", () => {
    expect(metricValue(province(), "risk")).toBeCloseTo(378 / 640);
    expect(metricValue(province(), "single-exit")).toBeCloseTo(188 / 640);
  });

  it("puanlanan yerleşimi olmayan ilin payı sıfır, yerleşimi olmayanınki yok", () => {
    const unscored = province({ risk: { low: 0, medium: 0, high: 0, veryHigh: 0 } });
    expect(metricValue(unscored, "risk")).toBe(0);
    expect(metricValue(province({ settlementCount: 0 }), "risk")).toBeNull();
    expect(metricStep(null, METRIC_BREAKS.risk)).toBeNull();
  });

  it("renk basamağını alt sınırlara göre seçer ve yazıyla gösterir", () => {
    const breaks = METRIC_BREAKS.risk;
    expect(metricStep(0.02, breaks)).toBe(0);
    expect(metricStep(0.05, breaks)).toBe(1);
    expect(metricStep(0.9, breaks)).toBe(4);
    expect(stepLabel(0, breaks)).toBe("%5 altı");
    expect(stepLabel(1, breaks)).toBe("%5 – %10");
    expect(stepLabel(4, breaks)).toBe("%30 ve üstü");
  });

  it("ülke toplamlarını çıkarır", () => {
    const totals = nationalTotals([province(), province({ settlementCount: 10, singleExit: 2 })]);
    expect(totals).toEqual({
      provinces: 2,
      settlements: 650,
      singleExit: 190,
      scored: 1192,
      veryHigh: 318,
    });
  });
});

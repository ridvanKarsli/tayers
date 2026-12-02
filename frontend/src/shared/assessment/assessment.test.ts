import { exitBucket, isRiskClass, RISK_COLORS, RISK_GROUPS, STATUS_LABELS } from "./assessment";

describe("assessment vocabulary", () => {
  it("groups exit counts as the specification does", () => {
    expect([null, 0, 1, 2, 3, 10].map(exitBucket)).toEqual(["none", "none", "1", "2", "3+", "3+"]);
  });

  it("recognises risk classes and gives every group a colour", () => {
    expect(isRiskClass("Çok yüksek")).toBe(true);
    expect(isRiskClass("Kırmızı")).toBe(false);
    expect(RISK_GROUPS.every((group) => RISK_COLORS[group].startsWith("#"))).toBe(true);
    expect(STATUS_LABELS.NOT_EVALUATED).toBe("Değerlendirilemedi");
  });
});

import { point } from "@/testing/fixtures";
import { describeExits, describeMapFailure, describePopulation, describeRisk } from "./mapText";

describe("map texts", () => {
  it("describes exits", () => {
    expect(describeExits(point({ nodeDisjointExits: null }))).toBe("Çıkış sayısı hesaplanamadı");
    expect(describeExits(point({ nodeDisjointExits: 0 }))).toBe("Güvenli bölgeye yol bulunamadı");
    expect(describeExits(point({ nodeDisjointExits: 1 }))).toBe("Tek bağımsız çıkış");
    expect(describeExits(point({ nodeDisjointExits: 3 }))).toBe("3 bağımsız çıkış");
  });

  it("describes risk, falling back to the status", () => {
    expect(describeRisk(point())).toBe("Çok yüksek tahliye riski (83/100)");
    expect(
      describeRisk(point({ riskClass: null, riskScore: null, status: "NO_FOREST_CONTACT" })),
    ).toBe("Ormanla temaslı değil");
  });

  it("describes population", () => {
    expect(describePopulation(point({ population: 1234 }))).toBe("1.234 kişi");
    expect(describePopulation(point({ population: null }))).toBe("Nüfus bilinmiyor");
  });

  it("describes every failure in Turkish", () => {
    expect(describeMapFailure("not-found")).toMatch(/sonuç yok/);
    expect(describeMapFailure("invalid-response")).toMatch(/yüklenemiyor/);
    expect(describeMapFailure("unreachable")).toMatch(/yüklenemiyor/);
  });
});

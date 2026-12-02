import type { SystemStatus } from "../domain/systemStatus";
import { describeFailure, describeSource, summarize } from "./systemStatusText";

const base: SystemStatus = {
  schemaVersion: "1",
  dataLoaded: false,
  dataSources: [],
  checkedAt: new Date("2026-10-30T12:00:00Z"),
};

describe("summarize", () => {
  it("reports an empty archive", () => {
    expect(summarize(base)).toBe("Veri arşivi boş: henüz hiçbir kaynak indirilmedi.");
  });

  it("counts loaded sources", () => {
    const source = { source: "osm", downloadedAt: base.checkedAt, license: "ODbL" };
    expect(summarize({ ...base, dataLoaded: true, dataSources: [source, source] })).toBe(
      "2 veri kaynağı yerel arşivde.",
    );
  });
});

describe("describeSource", () => {
  it("translates known source codes", () => {
    expect(describeSource("tuik")).toBe("TÜİK ADNKS");
  });

  it("keeps unknown codes as they are", () => {
    expect(describeSource("yeni_kaynak")).toBe("yeni_kaynak");
  });
});

describe("describeFailure", () => {
  it.each([
    ["unreachable", "Sunucuya şu an ulaşılamıyor"],
    ["invalid-response", "beklenmeyen bir yanıt"],
  ] as const)("explains %s", (failure, text) => {
    expect(describeFailure(failure)).toContain(text);
  });
});

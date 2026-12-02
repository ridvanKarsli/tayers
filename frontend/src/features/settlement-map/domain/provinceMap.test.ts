import { EXIT_BUCKETS, RISK_GROUPS } from "@/shared/assessment/assessment";
import { point } from "@/testing/fixtures";
import {
  countBy,
  foldForSearch,
  matchesFilter,
  riskGroupOf,
  searchSettlements,
  settlementPath,
  type MapFilter,
} from "./provinceMap";

const all: MapFilter = {
  districtSlug: null,
  riskGroups: new Set(RISK_GROUPS),
  exitBuckets: new Set(EXIT_BUCKETS),
};

describe("riskGroupOf", () => {
  it("uses the risk class, or 'none' when the settlement is not scored", () => {
    expect(riskGroupOf(point())).toBe("Çok yüksek");
    expect(riskGroupOf(point({ riskClass: null }))).toBe("none");
  });
});

describe("matchesFilter", () => {
  it("accepts everything with the full filter", () => {
    expect(matchesFilter(point(), all)).toBe(true);
  });

  it("filters by district, risk group and exit bucket", () => {
    expect(matchesFilter(point(), { ...all, districtSlug: "bodrum" })).toBe(false);
    expect(matchesFilter(point(), { ...all, districtSlug: "datca" })).toBe(true);
    expect(matchesFilter(point(), { ...all, riskGroups: new Set(["Düşük"]) })).toBe(false);
    expect(matchesFilter(point(), { ...all, exitBuckets: new Set(["2", "3+"]) })).toBe(false);
    expect(
      matchesFilter(point({ nodeDisjointExits: null }), { ...all, exitBuckets: new Set(["none"]) }),
    ).toBe(true);
  });
});

describe("foldForSearch", () => {
  it("ignores Turkish case, dotless i and diacritics", () => {
    expect(foldForSearch("ÇAMLI")).toBe("camli");
    expect(foldForSearch("İkizce")).toBe("ikizce");
    expect(foldForSearch("  Tepecik (Karaova) ")).toBe("tepecik karaova");
  });
});

describe("searchSettlements", () => {
  const points = [
    point({ id: 1, name: "Çamlıca" }),
    point({ id: 2, name: "Yeniçamlı" }),
    point({ id: 3, name: "Çamlı" }),
    point({ id: 4, name: "Bozalan" }),
  ];

  it("suggests from the first letter and ignores an empty query", () => {
    expect(searchSettlements(points, "ç").map((p) => p.id)).toEqual([3, 1, 2]);
    expect(searchSettlements(points, "  ")).toEqual([]);
  });

  it("ranks word starts before other substrings", () => {
    const named = [point({ id: 7, name: "Akaraca" }), point({ id: 8, name: "Tepecik (Karaova)" })];
    expect(searchSettlements(named, "kara").map((p) => p.id)).toEqual([8, 7]);
  });

  it("ranks prefix matches first, then alphabetically", () => {
    expect(searchSettlements(points, "caml").map((p) => p.id)).toEqual([3, 1, 2]);
  });

  it("respects the limit", () => {
    expect(searchSettlements(points, "caml", 2)).toHaveLength(2);
  });
});

describe("settlementPath", () => {
  it("builds /yerlesim/{il}/{ilce}/{ad}", () => {
    expect(settlementPath("mugla", point())).toBe("/yerlesim/mugla/datca/mesudiye");
  });
});

describe("countBy", () => {
  it("counts points per key", () => {
    const counts = countBy([point(), point({ riskClass: null }), point()], riskGroupOf);
    expect(counts.get("Çok yüksek")).toBe(2);
    expect(counts.get("none")).toBe(1);
  });
});

import { settlementDetail } from "@/testing/fixtures";
import { distanceM, fireSpotLines } from "./firePopup";
import {
  closureText,
  covaText,
  describeDetailFailure,
  EXIT_COLORS,
  exitColor,
  exitsVerdict,
  externalMapLinks,
  forestContactText,
  formatCount,
  formatDate,
  formatKm,
  formatPercent,
  formatPoints,
  RISK_BLOCKS,
  statusLine,
} from "./detailText";

const detail = settlementDetail();
const access = detail.access!;
const fire = detail.fire!;

describe("detail texts", () => {
  it("cycles exit colours", () => {
    expect(exitColor(1)).toBe(EXIT_COLORS[0]);
    expect(exitColor(EXIT_COLORS.length + 2)).toBe(EXIT_COLORS[1]);
  });

  it("formats numbers in Turkish", () => {
    expect(formatCount(1234, " kişi")).toBe("1.234 kişi");
    expect(formatCount(null)).toBe("—");
    expect(formatPercent(0.904)).toBe("%90");
    expect(formatPercent(null)).toBe("—");
    expect(formatKm(12_400)).toBe("12,4 km");
    expect(formatDate("2026-09-30")).toBe("30 Eylül 2026");
    expect(formatDate(new Date("2026-10-20T10:00:00Z"))).toBe("20 Ekim 2026");
  });

  it("writes the status line", () => {
    expect(statusLine(detail)).toBe("Çok yüksek tahliye riski · 85,3/100");
  });

  it("lists the five score blocks with maxima summing to 100", () => {
    expect(RISK_BLOCKS.reduce((sum, block) => sum + block.max, 0)).toBe(100);
    expect(formatPoints(22.5)).toBe("22,5");
    expect(formatPoints(null)).toBe("veri yok");
    expect(statusLine(settlementDetail({ status: "NO_FOREST_CONTACT", fire: null }))).toBe(
      "Ormanla temaslı değil",
    );
  });

  it("explains the exit count", () => {
    expect(exitsVerdict({ ...access, nodeDisjointExits: null })).toMatch(/hesaplanamadı/);
    expect(exitsVerdict({ ...access, nodeDisjointExits: 0 })).toMatch(/bulunamadı/);
    expect(exitsVerdict(access)).toMatch(/^Tek bağımsız/);
    expect(exitsVerdict({ ...access, nodeDisjointExits: 3 })).toMatch(/^3 bağımsız/);
  });

  it("explains closures and the Cova table", () => {
    expect(closureText(access)).toBe("Bağlantı kesilebilir");
    expect(closureText({ ...access, nodeDisjointExits: 3 })).toBe("En az 2 çıkış kalır");
    expect(closureText({ ...access, nodeDisjointExits: 0 })).toBe("Yol yok");
    expect(closureText({ ...access, nodeDisjointExits: null })).toBe("—");
    expect(covaText(access)).toMatch(/^Yetersiz.*2/);
    expect(covaText({ ...access, covaDeficit: false })).toBe("Yeterli (gereken: 2)");
    expect(covaText({ ...access, covaDeficit: null })).toMatch(/değerlendirilemedi/);
  });

  it("explains forest contact", () => {
    expect(forestContactText(fire)).toMatch(/200 m/);
    expect(forestContactText({ ...fire, forestNearEdge: false })).toMatch(/yoğun orman/);
    expect(forestContactText({ ...fire, forestContact: false })).toBe("Ormanla temaslı değil");
  });

  it("describes every failure in Turkish", () => {
    expect(describeDetailFailure("not-found")).toMatch(/bulunamadı/);
    expect(describeDetailFailure("invalid-response")).toMatch(/yüklenemiyor/);
    expect(describeDetailFailure("unreachable")).toMatch(/yüklenemiyor/);
  });

  it("labels a fire detection with its date", () => {});

  it("builds external map links at the settlement", () => {
    const links = externalMapLinks(36.72, 27.62);
    expect(links).toHaveLength(2);
    expect(links[1]?.[1]).toBe("https://www.openstreetmap.org/#map=15/36.72000/27.62000");
  });
});

describe("fire spots", () => {
  it("tells the date, distance and how many points burned that day", () => {
    expect(fireSpotLines({ date: "2021-08-02", distanceM: 2345, sameDay: 14 })).toEqual([
      "2 Ağustos 2021",
      "Yerleşime 2,3 km",
      "Aynı gün çevrede 14 noktada yangın algılandı",
    ]);
    expect(fireSpotLines({ date: "2021-08-02", distanceM: 400, sameDay: 1 })).toEqual([
      "2 Ağustos 2021",
      "Yerleşime 1 km'den yakın",
    ]);
  });

  it("measures ground distance", () => {
    expect(distanceM([27.0, 37.0], [27.0, 37.01])).toBeCloseTo(1112, -1);
  });
});

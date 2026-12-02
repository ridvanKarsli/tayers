import { settlementDetail } from "@/testing/fixtures";
import { firesByYear, hasSingleExit, isMostlyTrack } from "./settlementDetail";

describe("settlement detail rules", () => {
  it("detects a single independent exit", () => {
    const detail = settlementDetail();
    expect(hasSingleExit(detail.access)).toBe(true);
    expect(hasSingleExit(null)).toBe(false);
    expect(hasSingleExit({ ...detail.access!, nodeDisjointExits: 2 })).toBe(false);
  });

  it("flags exits that run mostly on tracks", () => {
    const exit = settlementDetail().access!.exits[0]!;
    expect(isMostlyTrack(exit)).toBe(false);
    expect(isMostlyTrack({ ...exit, trackRatio: 0.2 })).toBe(true);
    expect(isMostlyTrack({ ...exit, trackRatio: null })).toBe(false);
  });

  it("counts fires per year, oldest first", () => {
    expect(firesByYear(settlementDetail())).toEqual([
      [2019, 1],
      [2021, 2],
    ]);
    expect(firesByYear(settlementDetail({ nearbyFires: null }))).toEqual([]);
  });
});

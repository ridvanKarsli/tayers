import { presentLayers } from "@/shared/map/layers";
import { mapTiles, point, provinceMap } from "@/testing/fixtures";
import {
  districtFeatures,
  LIGHT_PALETTE,
  provinceLayers,
  SETTLEMENT_LAYER,
  settlementFeatures,
} from "./mapLayers";

describe("map layers", () => {
  it("turns points into features and marks the selected one", () => {
    const features = settlementFeatures(
      [point({ id: 1 }), point({ id: 2, population: null, riskClass: null })],
      2,
    );
    expect(features.features.map((f) => f.properties)).toEqual([
      { id: 1, riskGroup: "Çok yüksek", population: 512, selected: false },
      { id: 2, riskGroup: "none", population: 0, selected: true },
    ]);
    expect(features.features[0]?.geometry.coordinates).toEqual([27.62, 36.72]);
  });

  it("marks the selected district", () => {
    const features = districtFeatures(provinceMap().districts, "bodrum");
    expect(features.features.map((f) => f.properties.selected)).toEqual([false, true]);
  });

  it("draws districts below roads and settlements on top", () => {
    const ids = provinceLayers({ palette: LIGHT_PALETTE }).map((l) => l.id);
    expect(ids[0]).toBe("district-fill");
    expect(ids.at(-1)).toBe(SETTLEMENT_LAYER);
    expect(ids.filter((id) => id.startsWith("road-"))).toHaveLength(5);
    expect(ids).not.toContain("vegetation");
  });

  it("lays relief, then forest, then the outside mask over the land but under the roads", () => {
    const tiles = presentLayers(mapTiles());
    const ids = provinceLayers({ palette: LIGHT_PALETTE, tiles }).map((l) => l.id);
    expect(ids.slice(0, 4)).toEqual(["district-fill", "relief", "vegetation", "outside-province"]);
    expect(ids.indexOf("outside-province")).toBeLessThan(ids.indexOf("road-tertiary"));
  });
});

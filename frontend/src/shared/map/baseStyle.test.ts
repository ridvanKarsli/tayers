import { baseStyle, MAP_ATTRIBUTION } from "./baseStyle";

describe("baseStyle", () => {
  it("uses no external sources, glyphs or sprites", () => {
    const style = baseStyle();
    expect(style.sources).toEqual({});
    expect(style.glyphs).toBeUndefined();
    expect(style.sprite).toBeUndefined();
    expect(style.layers).toHaveLength(1);
  });

  it("credits the data sources", () => {
    expect(MAP_ATTRIBUTION).toContain("OpenStreetMap");
  });
});

import { mapTiles } from "@/testing/fixtures";
import { NO_TILES, outsideMask, presentLayers, tileSource } from "./layers";

describe("map layers", () => {
  it("draws relief under forest and skips missing sets", () => {
    expect(presentLayers(mapTiles())).toEqual(["relief", "vegetation"]);
    expect(presentLayers({ ...NO_TILES, vegetation: mapTiles().vegetation })).toEqual([
      "vegetation",
    ]);
  });

  it("addresses tiles by set name and version", () => {
    expect(tileSource(mapTiles().relief!)).toMatchObject({
      type: "raster",
      tiles: ["/karolar/arazi/{z}/{x}/{y}?v=arazi-v1"],
      maxzoom: 12,
    });
  });

  it("masks the world outside the given areas", () => {
    const mask = outsideMask([
      {
        type: "Polygon",
        coordinates: [
          [
            [27, 36],
            [28, 36],
            [28, 37],
            [27, 36],
          ],
        ],
      },
      {
        type: "MultiPolygon",
        coordinates: [
          [
            [
              [29, 36],
              [30, 36],
              [30, 37],
              [29, 36],
            ],
          ],
          [
            [
              [31, 36],
              [32, 36],
              [31, 37],
              [31, 36],
            ],
          ],
        ],
      },
    ]);
    expect(mask.geometry.coordinates).toHaveLength(4);
  });
});

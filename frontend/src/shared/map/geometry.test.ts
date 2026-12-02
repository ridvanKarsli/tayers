import { boundsOf } from "./geometry";

describe("boundsOf", () => {
  it("covers every geometry type", () => {
    expect(
      boundsOf([
        { type: "Point", coordinates: [28, 37] },
        {
          type: "LineString",
          coordinates: [
            [27, 36],
            [27.5, 36.5],
          ],
        },
        {
          type: "MultiPolygon",
          coordinates: [
            [
              [
                [29, 38],
                [29.5, 38],
                [29, 38.5],
                [29, 38],
              ],
            ],
          ],
        },
        {
          type: "GeometryCollection",
          geometries: [
            {
              type: "MultiLineString",
              coordinates: [
                [
                  [26, 35],
                  [26.1, 35.1],
                ],
              ],
            },
          ],
        },
        {
          type: "Polygon",
          coordinates: [
            [
              [28, 37],
              [28.1, 37],
              [28, 37],
            ],
          ],
        },
        { type: "MultiPoint", coordinates: [[28.2, 37.2]] },
        null,
        undefined,
      ]),
    ).toEqual([26, 35, 29.5, 38.5]);
  });

  it("is null without coordinates", () => {
    expect(boundsOf([])).toBeNull();
    expect(boundsOf([{ type: "MultiPoint", coordinates: [] }])).toBeNull();
  });
});

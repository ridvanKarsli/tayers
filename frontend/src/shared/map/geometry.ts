import type { Geometry, Position } from "geojson";

/** Haritada kullanılan basit geometri yardımcıları (saf fonksiyonlar). */

/** [batı, güney, doğu, kuzey] (derece). */
export type Box = [west: number, south: number, east: number, north: number];

/** Geometrilerin kapladığı kutu: [batı, güney, doğu, kuzey]; geometri yoksa `null`. */
export function boundsOf(geometries: readonly (Geometry | null | undefined)[]): Box | null {
  let west = Infinity;
  let south = Infinity;
  let east = -Infinity;
  let north = -Infinity;
  for (const geometry of geometries) {
    if (!geometry) {
      continue;
    }
    for (const [lon, lat] of positions(geometry)) {
      if (lon === undefined || lat === undefined) {
        continue;
      }
      west = Math.min(west, lon);
      south = Math.min(south, lat);
      east = Math.max(east, lon);
      north = Math.max(north, lat);
    }
  }
  return west === Infinity ? null : [west, south, east, north];
}

function positions(geometry: Geometry): Position[] {
  switch (geometry.type) {
    case "Point":
      return [geometry.coordinates];
    case "MultiPoint":
    case "LineString":
      return geometry.coordinates;
    case "MultiLineString":
    case "Polygon":
      return geometry.coordinates.flat();
    case "MultiPolygon":
      return geometry.coordinates.flat(2);
    case "GeometryCollection":
      return geometry.geometries.flatMap(positions);
  }
}

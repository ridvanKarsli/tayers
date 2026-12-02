import type { Feature, Geometry, Polygon, Position } from "geojson";
import type { ExpressionSpecification, LayerSpecification, SourceSpecification } from "maplibre-gl";
import type { LayerKind, MapTiles, TileSet } from "./tileTypes";

/**
 * Harita kütüphanesine verilen karo kaynakları ve katmanları (D-104). İl haritası ve yerleşim
 * haritası aynı kümeleri aynı biçimde serer.
 */

export type { LayerKind, MapTiles, TileSet } from "./tileTypes";
export { NO_TILES } from "./tileTypes";

/** Çizim sırası: önce kabartma, üstüne yarı saydam orman (gölgeler orman altından seçilir). */
export const LAYER_ORDER: readonly LayerKind[] = ["relief", "vegetation"];

export function presentLayers(tiles: MapTiles): LayerKind[] {
  return LAYER_ORDER.filter((kind) => tiles[kind] !== null);
}

export function tileSource(set: TileSet): SourceSpecification {
  return {
    type: "raster",
    tiles: [`/karolar/${set.name}/{z}/{x}/{y}?v=${encodeURIComponent(set.version)}`],
    tileSize: 256,
    minzoom: set.minZoom,
    // Üstünde harita karoyu büyütür (kabartma yumuşak bir yüzey, bozulmaz).
    maxzoom: set.maxZoom,
    bounds: [...set.bounds],
  };
}

/** Katmanın saydamlığı: orman yakında biraz geri çekilir ki yollar ve noktalar öne çıksın. */
export function layerOpacity(kind: LayerKind, base: number): ExpressionSpecification {
  const close = kind === "vegetation" ? 0.75 : 0.85;
  return ["interpolate", ["linear"], ["zoom"], 11, base, 15, base * close];
}

export function tileLayerSpec(kind: LayerKind, base: number, fadeMs: number): LayerSpecification {
  return {
    id: kind,
    type: "raster",
    source: kind,
    paint: {
      "raster-opacity": layerOpacity(kind, base),
      "raster-opacity-transition": { duration: fadeMs, delay: 0 },
      "raster-resampling": "linear",
      "raster-fade-duration": fadeMs,
    },
  };
}

/** Sayfa temasından katman saydamlıkları (`--map-vegetation-opacity`, `--map-relief-opacity`). */
export function layerOpacities(element: HTMLElement): Readonly<Record<LayerKind, number>> {
  const style = getComputedStyle(element);
  const read = (name: string, fallback: number): number =>
    Number.parseFloat(style.getPropertyValue(name)) || fallback;
  return {
    vegetation: read("--map-vegetation-opacity", 0.7),
    relief: read("--map-relief-opacity", 0.6),
  };
}

const WORLD: Position[] = [
  [-180, -85],
  [180, -85],
  [180, 85],
  [-180, 85],
  [-180, -85],
];

/**
 * İlin dışını örten çokgen: dünya, ilçelerin dış halkaları delik olarak. Karolar Türkiye
 * genelidir; il dışı soluk kalır, il öne çıkar.
 */
export function outsideMask(areas: readonly Geometry[]): Feature<Polygon> {
  const holes = areas.flatMap((geometry): Position[][] => {
    if (geometry.type === "Polygon") {
      return geometry.coordinates.slice(0, 1);
    }
    if (geometry.type === "MultiPolygon") {
      return geometry.coordinates.map((polygon) => polygon[0] ?? []);
    }
    return [];
  });
  return {
    type: "Feature",
    properties: {},
    geometry: { type: "Polygon", coordinates: [WORLD, ...holes] },
  };
}

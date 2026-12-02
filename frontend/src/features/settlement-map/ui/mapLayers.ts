import type { Feature, FeatureCollection, Geometry, Point } from "geojson";
import type { ExpressionSpecification, LayerSpecification } from "maplibre-gl";
import { RISK_COLORS, RISK_GROUPS } from "@/shared/assessment/assessment";
import { tileLayerSpec, type LayerKind } from "@/shared/map/layers";
import { riskGroupOf, type DistrictArea, type SettlementPoint } from "../domain/provinceMap";

/** İl haritasının kaynak ve katman tanımları (saf; harita nesnesine dokunmaz). */

export const SOURCES = {
  districts: "districts",
  outside: "outside",
  roads: "roads",
  settlements: "settlements",
} as const;

export const SETTLEMENT_LAYER = "settlement-points";
export const OUTSIDE_LAYER = "outside-province";

export interface SettlementProperties {
  readonly id: number;
  readonly riskGroup: string;
  readonly population: number;
  readonly selected: boolean;
}

export function settlementFeatures(
  points: readonly SettlementPoint[],
  selectedId: number | null,
): FeatureCollection<Point, SettlementProperties> {
  return {
    type: "FeatureCollection",
    features: points.map((point): Feature<Point, SettlementProperties> => ({
      type: "Feature",
      id: point.id,
      geometry: { type: "Point", coordinates: [point.lon, point.lat] },
      properties: {
        id: point.id,
        riskGroup: riskGroupOf(point),
        population: point.population ?? 0,
        selected: point.id === selectedId,
      },
    })),
  };
}

export function districtFeatures(
  districts: readonly DistrictArea[],
  selectedSlug: string | null,
): FeatureCollection<Geometry, { readonly slug: string; readonly selected: boolean }> {
  return {
    type: "FeatureCollection",
    features: districts.map((district) => ({
      type: "Feature",
      geometry: district.boundary,
      properties: { slug: district.slug, selected: district.slug === selectedSlug },
    })),
  };
}

const riskColor: ExpressionSpecification = [
  "match",
  ["get", "riskGroup"],
  ...RISK_GROUPS.flatMap((group) => [group, RISK_COLORS[group]]),
  RISK_COLORS.none,
] as unknown as ExpressionSpecification;

/** Haritanın sayfa temasından okunan renkleri (açık ve koyu temada aynı ton ailesi). */
export interface MapPalette {
  readonly land: string;
  readonly landSelected: string;
  /** İl dışının örtüsü (arka plan rengi). */
  readonly outside: string;
  readonly districtLine: string;
  readonly districtLineSelected: string;
  readonly road: string;
  readonly pointStroke: string;
  readonly selectedStroke: string;
}

export const LIGHT_PALETTE: MapPalette = {
  land: "#fbfcfa",
  landSelected: "#e3ece5",
  outside: "#e1e8e3",
  districtLine: "#9aa8a0",
  districtLineSelected: "#17483b",
  road: "#7c6f63",
  pointStroke: "#ffffff",
  selectedStroke: "#11231e",
};

/** Katman açıp kapatınca yumuşak solma (GPU'da çizilir, harita kasmaz). */
const FADE_MS = 300;

const DEFAULT_OPACITIES: Readonly<Record<LayerKind, number>> = { vegetation: 0.7, relief: 0.6 };
const APPEAR_MS = 450;

/** Ana yollar: sınıfa göre kalınlık ve koyuluk; yerleşim noktalarının altında kalır. */
const ROAD_STYLES: readonly (readonly [string, number, number])[] = [
  ["tertiary", 0.7, 0.45],
  ["secondary", 1.1, 0.6],
  ["primary", 1.5, 0.75],
  ["trunk", 2, 0.85],
  ["motorway", 2.4, 0.95],
];

/** Yol katmanları ve görünürken saydamlıkları (gizlemek için 0 yapılır). */
export const ROAD_LAYERS: readonly (readonly [string, number])[] = ROAD_STYLES.map(
  ([roadClass, , strength]) => [`road-${roadClass}`, strength],
);

export interface LayerOptions {
  readonly palette: MapPalette;
  /** Eklenmiş karo kaynakları (kabartma, orman; çizim sırasıyla); ilçe zemininin üstüne serilir. */
  readonly tiles?: readonly LayerKind[];
  /** Resim katmanlarının temadan okunan saydamlıkları. */
  readonly opacities?: Readonly<Record<LayerKind, number>>;
  /** Hareket azaltılmışsa (prefers-reduced-motion) geçişler anlıktır. */
  readonly animate?: boolean;
}

export function provinceLayers({
  palette,
  tiles = [],
  opacities = DEFAULT_OPACITIES,
  animate = true,
}: LayerOptions): LayerSpecification[] {
  const FADE = { duration: animate ? FADE_MS : 0, delay: 0 };
  const APPEAR = { duration: animate ? APPEAR_MS : 0, delay: animate ? 100 : 0 };
  const tileSpecs = tiles.map((kind) =>
    tileLayerSpec(kind, opacities[kind], animate ? FADE_MS : 0),
  );
  // Karolar Türkiye genelidir: il dışı arka plan rengiyle soluklaştırılır.
  const mask: LayerSpecification[] = tiles.length
    ? [
        {
          id: OUTSIDE_LAYER,
          type: "fill",
          source: SOURCES.outside,
          paint: { "fill-color": palette.outside, "fill-opacity": 0.78 },
        },
      ]
    : [];
  return [
    {
      id: "district-fill",
      type: "fill",
      source: SOURCES.districts,
      paint: {
        "fill-color": ["case", ["get", "selected"], palette.landSelected, palette.land],
        "fill-color-transition": FADE,
      },
    },
    ...tileSpecs,
    ...mask,
    ...ROAD_STYLES.map(([roadClass, width, strength]): LayerSpecification => ({
      id: `road-${roadClass}`,
      type: "line",
      source: SOURCES.roads,
      filter: ["==", ["get", "roadClass"], roadClass],
      layout: { "line-cap": "round", "line-join": "round" },
      paint: {
        "line-color": palette.road,
        "line-opacity": strength,
        "line-opacity-transition": FADE,
        "line-width": ["interpolate", ["linear"], ["zoom"], 8, width * 0.6, 13, width * 2],
      },
    })),
    {
      id: "district-line",
      type: "line",
      source: SOURCES.districts,
      paint: {
        "line-color": [
          "case",
          ["get", "selected"],
          palette.districtLineSelected,
          palette.districtLine,
        ],
        "line-width": ["case", ["get", "selected"], 2, 0.8],
      },
    },
    {
      id: SETTLEMENT_LAYER,
      type: "circle",
      source: SOURCES.settlements,
      paint: {
        "circle-color": riskColor,
        // Nüfusa göre büyür; mezralar (nüfus bilinmiyor) en küçük boydadır.
        "circle-radius": [
          "interpolate",
          ["linear"],
          ["zoom"],
          8,
          ["interpolate", ["linear"], ["get", "population"], 0, 2.5, 1000, 4, 10000, 7],
          13,
          ["interpolate", ["linear"], ["get", "population"], 0, 5, 1000, 8, 10000, 13],
        ],
        "circle-stroke-color": [
          "case",
          ["get", "selected"],
          palette.selectedStroke,
          palette.pointStroke,
        ],
        "circle-stroke-width": ["case", ["get", "selected"], 2.5, 1],
        // İlk açılışta noktalar bir kez belirir (tek bir geçiş; sürekli animasyon yok).
        "circle-opacity": 0,
        "circle-stroke-opacity": 0,
        "circle-opacity-transition": APPEAR,
        "circle-stroke-opacity-transition": APPEAR,
      },
    },
  ];
}

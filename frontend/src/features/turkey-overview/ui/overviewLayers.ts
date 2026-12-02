import type { FeatureCollection, Geometry } from "geojson";
import type { ExpressionSpecification, LayerSpecification } from "maplibre-gl";
import {
  METRIC_BREAKS,
  metricStep,
  metricValue,
  type OverviewMetric,
  type ProvinceOverview,
} from "../domain/overview";

/** Türkiye özet haritasının kaynak ve katman tanımları (saf; harita nesnesine dokunmaz). */

export const OVERVIEW_SOURCE = "provinces";
export const PROVINCE_FILL_LAYER = "province-fill";

/** Sarıdan koyu kırmızıya sıralı basamaklar: risk sınıflarının renk ailesi. */
export const STEP_COLORS = ["#f6e9bd", "#f2d16b", "#ec9a3c", "#d9532b", "#8f1d21"] as const;
export const NO_VALUE_COLOR = "#c9cfca";

export interface ProvinceProperties {
  readonly slug: string;
  /** Renk basamağı; değer yoksa -1. */
  readonly step: number;
}

export function provinceFeatures(
  provinces: readonly ProvinceOverview[],
  metric: OverviewMetric,
): FeatureCollection<Geometry, ProvinceProperties> {
  const breaks = METRIC_BREAKS[metric];
  return {
    type: "FeatureCollection",
    features: provinces.map((province, index) => ({
      type: "Feature",
      id: index,
      geometry: province.boundary,
      properties: {
        slug: province.slug,
        step: metricStep(metricValue(province, metric), breaks) ?? -1,
      },
    })),
  };
}

const stepColor: ExpressionSpecification = [
  "match",
  ["get", "step"],
  ...STEP_COLORS.flatMap((color, step) => [step, color]),
  NO_VALUE_COLOR,
] as unknown as ExpressionSpecification;

export function overviewLayers(outline = "#ffffff"): LayerSpecification[] {
  return [
    {
      id: PROVINCE_FILL_LAYER,
      type: "fill",
      source: OVERVIEW_SOURCE,
      paint: {
        "fill-color": stepColor,
        "fill-opacity": ["case", ["boolean", ["feature-state", "hover"], false], 1, 0.9],
      },
    },
    {
      id: "province-outline",
      type: "line",
      source: OVERVIEW_SOURCE,
      paint: {
        "line-color": ["case", ["boolean", ["feature-state", "hover"], false], "#11231e", outline],
        "line-width": ["case", ["boolean", ["feature-state", "hover"], false], 2.2, 0.8],
      },
    },
  ];
}

import type {
  FeatureCollection,
  Geometry,
  LineString,
  MultiLineString,
  MultiPoint,
  Point,
} from "geojson";
import type { AssessmentStatus, RiskClass } from "@/shared/assessment/assessment";

/** Yerleşim sayfasının içeriği (Şartname Bölüm 9). Saf TypeScript. */

export interface SettlementIdentity {
  readonly id: number;
  readonly name: string;
  readonly slug: string;
  readonly provinceName: string;
  readonly provinceSlug: string;
  readonly districtName: string;
  readonly districtSlug: string;
  readonly tuikCode: string | null;
  readonly matchStatus: string;
  readonly rural: boolean;
  readonly population: number | null;
  readonly households: number | null;
  readonly buildings: number | null;
  readonly lon: number;
  readonly lat: number;
  readonly footprint: Geometry | null;
}

export interface ExitRoute {
  readonly number: number;
  readonly lengthM: number;
  readonly forestRatio: number | null;
  /** Rotanın stabilize/toprak yol payı (0-1); bilinmiyorsa null. */
  readonly trackRatio: number | null;
  readonly geometry: LineString | MultiLineString;
}

export interface AccessResult {
  readonly safeZoneStatus: string;
  readonly edgeDisjointExits: number | null;
  readonly nodeDisjointExits: number | null;
  readonly worstSingleClosureExits: number | null;
  readonly bottleneckCapacityVph: number | null;
  readonly householdsPerExit: number | null;
  readonly popPerLane: number | null;
  readonly covaRequiredExits: number | null;
  readonly covaDeficit: boolean | null;
  readonly ucsbStyleExits: number | null;
  readonly exits: readonly ExitRoute[];
  readonly criticalNodes: MultiPoint | Point | null;
  readonly criticalEdges: MultiLineString | LineString | null;
  readonly computedAt: Date;
  readonly dataVersion: string;
  /** Noktanın çevresinde ne yol ne yapı izi var: konum doğrulanmalı (D-079). */
  readonly locationDoubt: boolean;
  /** Alanın içinden yol geçmiyor: çıkış en yakın yoldan sayıldı, daha fazla olabilir (D-108). */
  readonly roadsUnmapped: boolean;
}

/** Tahliye risk puanının blok dökümü; `null` blok = veri yok, 0 sayıldı (D-067). */
export interface RiskBreakdown {
  readonly exits: number;
  readonly exitForest: number | null;
  readonly capacity: number | null;
  readonly surroundings: number | null;
  readonly history: number | null;
}

export interface FireResult {
  readonly forestRatio1km: number | null;
  readonly forestNearEdge: boolean | null;
  readonly forestContact: boolean;
  readonly exitForestRatio: number | null;
  readonly forestExits: number | null;
  readonly nonForestExits: number | null;
  readonly popPerCapacity: number | null;
  readonly fires10yCount: number | null;
  readonly fires10yDensity: number | null;
  readonly burnedHa10y: number | null;
  readonly historyStart: string;
  readonly historyCutoff: string;
  readonly riskScore: number | null;
  readonly riskClass: RiskClass | null;
  readonly riskBreakdown: RiskBreakdown | null;
  readonly computedAt: Date;
  readonly dataVersion: string;
}

export interface FireProperties {
  readonly date: string;
  readonly source: string;
  readonly product: string | null;
}

export interface SettlementDetail {
  readonly settlement: SettlementIdentity;
  readonly status: AssessmentStatus;
  readonly access: AccessResult | null;
  readonly fire: FireResult | null;
  readonly nearbyFires: FeatureCollection<Geometry, FireProperties> | null;
}

/** Rotanın önemli bir kısmı stabilize/toprak yolsa (≥ %20) uyarı gösterilir. */
export const TRACK_WARNING_MIN = 0.2;

export function isMostlyTrack(exit: ExitRoute): boolean {
  return exit.trackRatio !== null && exit.trackRatio >= TRACK_WARNING_MIN;
}

export type DetailLoadFailure = "unreachable" | "invalid-response" | "not-found";

/** Tek çıkışlı yerleşim: tek bir kavşak ya da yol kapanınca bağlantı kopar. */
export function hasSingleExit(access: AccessResult | null): boolean {
  return access?.nodeDisjointExits === 1;
}

/** Yıllara göre geçmiş yangın tespiti sayısı (eskiden yeniye). */
export function firesByYear(detail: SettlementDetail): ReadonlyArray<readonly [number, number]> {
  const counts = new Map<number, number>();
  for (const feature of detail.nearbyFires?.features ?? []) {
    const year = Number(feature.properties.date.slice(0, 4));
    counts.set(year, (counts.get(year) ?? 0) + 1);
  }
  return [...counts.entries()].sort(([a], [b]) => a - b);
}

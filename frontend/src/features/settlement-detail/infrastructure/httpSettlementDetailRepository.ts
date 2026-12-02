import type {
  FeatureCollection,
  Geometry,
  LineString,
  MultiLineString,
  MultiPoint,
  Point,
} from "geojson";
import { z } from "zod";
import { ASSESSMENT_STATUSES, RISK_CLASSES } from "@/shared/assessment/assessment";
import { fetchJson, HttpError, type FetchLike } from "@/shared/http/fetchJson";
import { err, ok, type Result } from "@/shared/lib/result";
import type { SettlementDetailRepository } from "../application/ports";
import type {
  DetailLoadFailure,
  FireProperties,
  SettlementDetail,
} from "../domain/settlementDetail";

/** Backend API sözleşmesi: GET /api/v1/settlements/{il}/{ilce}/{ad}. */

/** Geometri türüyle doğrulanır; koordinatları harita kütüphanesi okur. */
function geometry<T extends Geometry>(...types: [T["type"], ...T["type"][]]) {
  return z
    .object({ type: z.enum(types), coordinates: z.array(z.unknown()) })
    .loose()
    .transform((value) => value as unknown as T);
}

const instant = z.iso.datetime({ offset: true }).transform((value) => new Date(value));

const DetailDto = z.object({
  settlement: z.object({
    id: z.number().int(),
    name: z.string().min(1),
    slug: z.string().min(1),
    provinceName: z.string().min(1),
    provinceSlug: z.string().min(1),
    districtName: z.string().min(1),
    districtSlug: z.string().min(1),
    tuikCode: z.string().nullable(),
    matchStatus: z.string(),
    rural: z.boolean(),
    population: z.number().int().nullable(),
    households: z.number().int().nullable(),
    buildings: z.number().int().nullable(),
    lon: z.number(),
    lat: z.number(),
    footprint: geometry<Geometry>("Polygon", "MultiPolygon").nullable(),
  }),
  status: z.enum(ASSESSMENT_STATUSES),
  access: z
    .object({
      safeZoneStatus: z.string(),
      edgeDisjointExits: z.number().int().nullable(),
      nodeDisjointExits: z.number().int().nullable(),
      worstSingleClosureExits: z.number().int().nullable(),
      bottleneckCapacityVph: z.number().int().nullable(),
      householdsPerExit: z.number().nullable(),
      popPerLane: z.number().nullable(),
      covaRequiredExits: z.number().int().nullable(),
      covaDeficit: z.boolean().nullable(),
      ucsbStyleExits: z.number().int().nullable(),
      exits: z.array(
        z.object({
          number: z.number().int().positive(),
          lengthM: z.number().positive(),
          forestRatio: z.number().min(0).max(1).nullable(),
          trackRatio: z.number().min(0).max(1).nullable(),
          geometry: geometry<LineString | MultiLineString>("LineString", "MultiLineString"),
        }),
      ),
      criticalNodes: geometry<MultiPoint | Point>("MultiPoint", "Point").nullable(),
      criticalEdges: geometry<MultiLineString | LineString>(
        "MultiLineString",
        "LineString",
      ).nullable(),
      computedAt: instant,
      dataVersion: z.string(),
      locationDoubt: z.boolean(),
      roadsUnmapped: z.boolean().default(false),
    })
    .nullable(),
  fire: z
    .object({
      forestRatio1km: z.number().nullable(),
      forestNearEdge: z.boolean().nullable(),
      forestContact: z.boolean(),
      exitForestRatio: z.number().nullable(),
      forestExits: z.number().int().nullable(),
      nonForestExits: z.number().int().nullable(),
      popPerCapacity: z.number().nullable(),
      fires10yCount: z.number().int().nullable(),
      fires10yDensity: z.number().nullable(),
      burnedHa10y: z.number().nullable(),
      historyStart: z.iso.date(),
      historyCutoff: z.iso.date(),
      riskScore: z.number().nullable(),
      riskClass: z.enum(RISK_CLASSES).nullable(),
      riskBreakdown: z
        .object({
          exits: z.number().min(0),
          exitForest: z.number().min(0).nullable(),
          capacity: z.number().min(0).nullable(),
          surroundings: z.number().min(0).nullable(),
          history: z.number().min(0).nullable(),
        })
        .nullable(),
      computedAt: instant,
      dataVersion: z.string(),
    })
    .nullable(),
  nearbyFires: z
    .object({
      type: z.literal("FeatureCollection"),
      features: z.array(
        z.object({
          type: z.literal("Feature"),
          geometry: geometry<Geometry>("Point", "Polygon", "MultiPolygon"),
          properties: z.object({
            date: z.iso.date(),
            source: z.string(),
            product: z.string().nullable(),
          }),
        }),
      ),
    })
    .transform((value) => value as unknown as FeatureCollection<Geometry, FireProperties>)
    .nullable(),
});

export const SETTLEMENTS_PATH = "/api/v1/settlements";

export interface HttpSettlementDetailRepositoryOptions {
  readonly baseUrl: string;
  readonly fetchImpl?: FetchLike;
  readonly timeoutMs?: number;
}

/** {@link SettlementDetailRepository} portunun REST API uygulaması. */
export function createHttpSettlementDetailRepository(
  options: HttpSettlementDetailRepositoryOptions,
): SettlementDetailRepository {
  const { baseUrl, ...fetchOptions } = options;
  return {
    async load(
      province,
      district,
      settlement,
    ): Promise<Result<SettlementDetail, DetailLoadFailure>> {
      const path = [province, district, settlement].map(encodeURIComponent).join("/");
      let body: unknown;
      try {
        body = await fetchJson(`${baseUrl}${SETTLEMENTS_PATH}/${path}`, fetchOptions);
      } catch (error) {
        if (error instanceof HttpError) {
          if (error.kind === "http" && error.status === 404) {
            return err("not-found");
          }
          return err(error.kind === "invalid-json" ? "invalid-response" : "unreachable");
        }
        throw error; // Programlama hatası: gizlenmez.
      }
      const parsed = DetailDto.safeParse(body);
      return parsed.success ? ok(parsed.data) : err("invalid-response");
    },
  };
}

import type { Geometry } from "geojson";
import { z } from "zod";
import { ASSESSMENT_STATUSES, RISK_CLASSES } from "@/shared/assessment/assessment";
import { fetchJson, HttpError, type FetchLike } from "@/shared/http/fetchJson";
import { err, ok, type Result } from "@/shared/lib/result";
import type { ProvinceMapRepository } from "../application/ports";
import type { MapLoadFailure, ProvinceMap, ProvinceSummary } from "../domain/provinceMap";

/** Backend API sözleşmesi: GET /api/v1/provinces ve /api/v1/provinces/{il}/map. */
const Bounds = z.object({
  west: z.number(),
  south: z.number(),
  east: z.number(),
  north: z.number(),
});

const Province = z.object({
  name: z.string().min(1),
  slug: z.string().min(1),
  settlementCount: z.number().int().nonnegative(),
  bounds: Bounds,
});

/** Geometri yalnızca türüyle doğrulanır; koordinatları harita kütüphanesi okur. */
const GeometryDto = z
  .object({ type: z.enum(["Polygon", "MultiPolygon"]) })
  .loose()
  .transform((value) => value as unknown as Geometry);

const MapDto = z.object({
  province: Province,
  districts: z.array(
    z.object({ name: z.string().min(1), slug: z.string().min(1), boundary: GeometryDto }),
  ),
  settlements: z.array(
    z.object({
      id: z.number().int(),
      name: z.string().min(1),
      slug: z.string().min(1),
      districtName: z.string().min(1),
      districtSlug: z.string().min(1),
      lon: z.number(),
      lat: z.number(),
      population: z.number().int().nullable(),
      nodeDisjointExits: z.number().int().nullable(),
      riskScore: z.number().nullable(),
      riskClass: z.enum(RISK_CLASSES).nullable(),
      status: z.enum(ASSESSMENT_STATUSES),
    }),
  ),
});

export const PROVINCES_PATH = "/api/v1/provinces";

export interface HttpProvinceMapRepositoryOptions {
  readonly baseUrl: string;
  readonly fetchImpl?: FetchLike;
  readonly timeoutMs?: number;
}

/** {@link ProvinceMapRepository} portunun REST API uygulaması. */
export function createHttpProvinceMapRepository(
  options: HttpProvinceMapRepositoryOptions,
): ProvinceMapRepository {
  const { baseUrl, ...fetchOptions } = options;

  async function get<T>(path: string, schema: z.ZodType<T>): Promise<Result<T, MapLoadFailure>> {
    let body: unknown;
    try {
      body = await fetchJson(`${baseUrl}${path}`, fetchOptions);
    } catch (error) {
      if (error instanceof HttpError) {
        return err(failureOf(error));
      }
      throw error; // Programlama hatası: gizlenmez.
    }
    const parsed = schema.safeParse(body);
    return parsed.success ? ok(parsed.data) : err("invalid-response");
  }

  return {
    listProvinces: (): Promise<Result<readonly ProvinceSummary[], MapLoadFailure>> =>
      get(PROVINCES_PATH, z.array(Province)),
    loadProvinceMap: (provinceSlug): Promise<Result<ProvinceMap, MapLoadFailure>> =>
      get(`${PROVINCES_PATH}/${encodeURIComponent(provinceSlug)}/map`, MapDto),
  };
}

function failureOf(error: HttpError): MapLoadFailure {
  if (error.kind === "http" && error.status === 404) {
    return "not-found";
  }
  return error.kind === "invalid-json" ? "invalid-response" : "unreachable";
}

/** Ana yol katmanının (GeoJSON) backend adresi. */
export function mainRoadsPath(provinceSlug: string): string {
  return `${PROVINCES_PATH}/${encodeURIComponent(provinceSlug)}/roads`;
}

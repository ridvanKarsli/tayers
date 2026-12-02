import type { Geometry } from "geojson";
import { z } from "zod";
import { fetchJson, HttpError, type FetchLike } from "@/shared/http/fetchJson";
import { err, ok } from "@/shared/lib/result";
import type { OverviewRepository } from "../application/ports";

/** Backend API sözleşmesi: GET /api/v1/provinces/overview. */
export const OVERVIEW_PATH = "/api/v1/provinces/overview";

const Count = z.number().int().nonnegative();

/** Geometri yalnızca türüyle doğrulanır; koordinatları harita kütüphanesi okur. */
const GeometryDto = z
  .object({ type: z.enum(["Polygon", "MultiPolygon"]) })
  .loose()
  .transform((value) => value as unknown as Geometry);

const OverviewDto = z.array(
  z.object({
    name: z.string().min(1),
    slug: z.string().min(1),
    settlementCount: Count,
    singleExit: Count,
    risk: z.object({ low: Count, medium: Count, high: Count, veryHigh: Count }),
    boundary: GeometryDto,
  }),
);

export interface HttpOverviewRepositoryOptions {
  readonly baseUrl: string;
  readonly fetchImpl?: FetchLike;
  readonly timeoutMs?: number;
}

/** {@link OverviewRepository} portunun REST API uygulaması. */
export function createHttpOverviewRepository(
  options: HttpOverviewRepositoryOptions,
): OverviewRepository {
  const { baseUrl, ...fetchOptions } = options;
  return {
    async loadOverview() {
      let body: unknown;
      try {
        body = await fetchJson(`${baseUrl}${OVERVIEW_PATH}`, fetchOptions);
      } catch (error) {
        if (error instanceof HttpError) {
          return err(error.kind === "invalid-json" ? "invalid-response" : "unreachable");
        }
        throw error; // Programlama hatası: gizlenmez.
      }
      const parsed = OverviewDto.safeParse(body);
      return parsed.success ? ok(parsed.data) : err("invalid-response");
    },
  };
}

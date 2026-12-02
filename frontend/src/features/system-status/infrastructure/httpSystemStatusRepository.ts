import { z } from "zod";
import { fetchJson, HttpError, type FetchLike } from "@/shared/http/fetchJson";
import { err, ok, type Result } from "@/shared/lib/result";
import type { SystemStatusRepository } from "../application/ports";
import type { SystemStatus, SystemStatusFailure } from "../domain/systemStatus";

/** Backend API sözleşmesi: GET /api/v1/system/status (backend SystemStatusResponse). */
const SystemStatusDto = z.object({
  schemaVersion: z.string().min(1),
  dataLoaded: z.boolean(),
  dataSources: z.array(
    z.object({
      source: z.string().min(1),
      downloadedAt: z.iso.datetime({ offset: true }),
      license: z.string().min(1),
    }),
  ),
  checkedAt: z.iso.datetime({ offset: true }),
});

type SystemStatusDto = z.infer<typeof SystemStatusDto>;

export const SYSTEM_STATUS_PATH = "/api/v1/system/status";

export interface HttpSystemStatusRepositoryOptions {
  readonly baseUrl: string;
  readonly fetchImpl?: FetchLike;
  readonly timeoutMs?: number;
}

/** {@link SystemStatusRepository} portunun REST API uygulaması. */
export function createHttpSystemStatusRepository(
  options: HttpSystemStatusRepositoryOptions,
): SystemStatusRepository {
  const { baseUrl, ...fetchOptions } = options;
  return {
    async fetchStatus(): Promise<Result<SystemStatus, SystemStatusFailure>> {
      let body: unknown;
      try {
        body = await fetchJson(`${baseUrl}${SYSTEM_STATUS_PATH}`, fetchOptions);
      } catch (error) {
        if (error instanceof HttpError) {
          return err(error.kind === "invalid-json" ? "invalid-response" : "unreachable");
        }
        throw error; // Programlama hatası: gizlenmez.
      }

      const parsed = SystemStatusDto.safeParse(body);
      return parsed.success ? ok(toDomain(parsed.data)) : err("invalid-response");
    },
  };
}

function toDomain(dto: SystemStatusDto): SystemStatus {
  return {
    schemaVersion: dto.schemaVersion,
    dataLoaded: dto.dataLoaded,
    dataSources: dto.dataSources.map((source) => ({
      source: source.source,
      downloadedAt: new Date(source.downloadedAt),
      license: source.license,
    })),
    checkedAt: new Date(dto.checkedAt),
  };
}

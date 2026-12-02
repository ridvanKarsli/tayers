import { describe, expect, it } from "vitest";
import type { FetchLike } from "@/shared/http/fetchJson";
import { createHttpOverviewRepository, OVERVIEW_PATH } from "./httpOverviewRepository";

const body = [
  {
    name: "Muğla",
    slug: "mugla",
    settlementCount: 617,
    singleExit: 73,
    risk: { low: 203, medium: 178, high: 160, veryHigh: 65 },
    boundary: { type: "MultiPolygon", coordinates: [] },
  },
];

function respond(status: number, json: unknown): { fetchImpl: FetchLike; urls: string[] } {
  const urls: string[] = [];
  const fetchImpl: FetchLike = (url) => {
    urls.push(url);
    return Promise.resolve(new Response(JSON.stringify(json), { status }));
  };
  return { fetchImpl, urls };
}

describe("httpOverviewRepository", () => {
  it("özeti backend'den okur", async () => {
    const { fetchImpl, urls } = respond(200, body);
    const result = await createHttpOverviewRepository({
      baseUrl: "http://b",
      fetchImpl,
    }).loadOverview();

    expect(urls).toEqual([`http://b${OVERVIEW_PATH}`]);
    expect(result.ok && result.value[0]?.risk.veryHigh).toBe(65);
  });

  it("beklenmeyen yanıtı ve ulaşılamayan backend'i ayırır", async () => {
    const invalid = respond(200, [{ name: "Muğla" }]);
    const down = respond(503, {});

    expect(
      await createHttpOverviewRepository({
        baseUrl: "",
        fetchImpl: invalid.fetchImpl,
      }).loadOverview(),
    ).toEqual({ ok: false, error: "invalid-response" });
    expect(
      await createHttpOverviewRepository({ baseUrl: "", fetchImpl: down.fetchImpl }).loadOverview(),
    ).toEqual({ ok: false, error: "unreachable" });
  });
});

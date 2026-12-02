import type { FetchLike } from "@/shared/http/fetchJson";
import {
  createHttpProvinceMapRepository,
  mainRoadsPath,
  PROVINCES_PATH,
} from "./httpProvinceMapRepository";

const BASE_URL = "http://backend:8080";

const province = {
  name: "Muğla",
  slug: "mugla",
  settlementCount: 617,
  bounds: { west: 27.2, south: 36.3, east: 29.7, north: 37.6 },
};

const mapBody = {
  province,
  districts: [
    {
      name: "Datça",
      slug: "datca",
      boundary: {
        type: "MultiPolygon",
        coordinates: [
          [
            [
              [27.3, 36.6],
              [27.9, 36.6],
              [27.3, 36.6],
            ],
          ],
        ],
      },
    },
  ],
  settlements: [
    {
      id: 4526,
      name: "İkizce",
      slug: "ikizce-4526",
      districtName: "Menteşe",
      districtSlug: "mentese",
      lon: 28.3,
      lat: 37.2,
      population: 300,
      nodeDisjointExits: 2,
      riskScore: 40.5,
      riskClass: "Orta",
      status: "SCORED",
    },
  ],
};

function respondWith(response: Response | Error): { fetchImpl: FetchLike; calls: string[] } {
  const calls: string[] = [];
  const fetchImpl: FetchLike = (url) => {
    calls.push(url);
    return response instanceof Error ? Promise.reject(response) : Promise.resolve(response);
  };
  return { fetchImpl, calls };
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("createHttpProvinceMapRepository", () => {
  it("lists provinces", async () => {
    const { fetchImpl, calls } = respondWith(json([province]));
    const result = await createHttpProvinceMapRepository({
      baseUrl: BASE_URL,
      fetchImpl,
    }).listProvinces();
    expect(calls).toEqual([`${BASE_URL}${PROVINCES_PATH}`]);
    expect(result).toEqual({ ok: true, value: [province] });
  });

  it("loads and validates a province map", async () => {
    const { fetchImpl, calls } = respondWith(json(mapBody));
    const result = await createHttpProvinceMapRepository({
      baseUrl: BASE_URL,
      fetchImpl,
    }).loadProvinceMap("muğla");
    expect(calls).toEqual([`${BASE_URL}${PROVINCES_PATH}/mu%C4%9Fla/map`]);
    expect(result.ok && result.value.settlements[0]?.slug).toBe("ikizce-4526");
  });

  it.each([
    [json({ title: "Bulunamadı" }, 404), "not-found"],
    [json({}, 500), "unreachable"],
    [new TypeError("fetch failed"), "unreachable"],
    [new Response("<html>", { status: 200 }), "invalid-response"],
    [json({ ...mapBody, settlements: [{ id: "x" }] }), "invalid-response"],
  ])("maps failures (%#)", async (response, failure) => {
    const { fetchImpl } = respondWith(response);
    const result = await createHttpProvinceMapRepository({
      baseUrl: BASE_URL,
      fetchImpl,
    }).loadProvinceMap("mugla");
    expect(result).toEqual({ ok: false, error: failure });
  });
});

describe("mainRoadsPath", () => {
  it("points at the roads endpoint", () => {
    expect(mainRoadsPath("mugla")).toBe("/api/v1/provinces/mugla/roads");
  });
});

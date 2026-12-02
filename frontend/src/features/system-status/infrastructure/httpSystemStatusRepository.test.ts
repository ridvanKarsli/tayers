import type { FetchLike } from "@/shared/http/fetchJson";
import { createHttpSystemStatusRepository, SYSTEM_STATUS_PATH } from "./httpSystemStatusRepository";

const BASE_URL = "http://backend:8080";

const validBody = {
  schemaVersion: "1",
  dataLoaded: true,
  dataSources: [{ source: "osm", downloadedAt: "2026-09-01T00:00:00Z", license: "ODbL" }],
  checkedAt: "2026-10-30T12:00:00Z",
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

describe("createHttpSystemStatusRepository", () => {
  it("calls the status endpoint and maps the response to the domain model", async () => {
    const { fetchImpl, calls } = respondWith(json(validBody));

    const result = await createHttpSystemStatusRepository({
      baseUrl: BASE_URL,
      fetchImpl,
    }).fetchStatus();

    expect(calls).toEqual([`${BASE_URL}${SYSTEM_STATUS_PATH}`]);
    expect(result).toEqual({
      ok: true,
      value: {
        schemaVersion: "1",
        dataLoaded: true,
        dataSources: [
          { source: "osm", downloadedAt: new Date("2026-09-01T00:00:00Z"), license: "ODbL" },
        ],
        checkedAt: new Date("2026-10-30T12:00:00Z"),
      },
    });
  });

  it.each([
    ["network failure", new TypeError("fetch failed")],
    ["server error", json({ title: "hata" }, 503)],
  ])("reports %s as unreachable", async (_, response) => {
    const { fetchImpl } = respondWith(response);

    const result = await createHttpSystemStatusRepository({
      baseUrl: BASE_URL,
      fetchImpl,
    }).fetchStatus();

    expect(result).toEqual({ ok: false, error: "unreachable" });
  });

  it.each([
    ["a contract violation", json({ ...validBody, schemaVersion: 1 })],
    ["a date without offset", json({ ...validBody, checkedAt: "2026-10-30 12:00" })],
    ["a body that is not JSON", new Response("<html>", { status: 200 })],
  ])("reports %s as an invalid response", async (_, response) => {
    const { fetchImpl } = respondWith(response);

    const result = await createHttpSystemStatusRepository({
      baseUrl: BASE_URL,
      fetchImpl,
    }).fetchStatus();

    expect(result).toEqual({ ok: false, error: "invalid-response" });
  });

  it("treats a fetch implementation that throws synchronously as unreachable", async () => {
    const fetchImpl: FetchLike = () => {
      throw new TypeError("geçersiz adres");
    };

    const result = await createHttpSystemStatusRepository({
      baseUrl: BASE_URL,
      fetchImpl,
    }).fetchStatus();

    expect(result).toEqual({ ok: false, error: "unreachable" });
  });
});

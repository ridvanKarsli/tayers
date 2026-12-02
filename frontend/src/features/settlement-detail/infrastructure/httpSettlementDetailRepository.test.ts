import type { FetchLike } from "@/shared/http/fetchJson";
import { settlementDetail } from "@/testing/fixtures";
import {
  createHttpSettlementDetailRepository,
  SETTLEMENTS_PATH,
} from "./httpSettlementDetailRepository";

const BASE_URL = "http://backend:8080";

/** Backend'in gönderdiği biçim: tarihler metin olarak gelir. */
function body() {
  const detail = settlementDetail();
  return JSON.parse(JSON.stringify(detail)) as Record<string, unknown>;
}

function respondWith(response: Response | Error): { fetchImpl: FetchLike; calls: string[] } {
  const calls: string[] = [];
  const fetchImpl: FetchLike = (url) => {
    calls.push(url);
    return response instanceof Error ? Promise.reject(response) : Promise.resolve(response);
  };
  return { fetchImpl, calls };
}

const json = (value: unknown, status = 200) =>
  new Response(JSON.stringify(value), { status, headers: { "Content-Type": "application/json" } });

const load = (fetchImpl: FetchLike) =>
  createHttpSettlementDetailRepository({ baseUrl: BASE_URL, fetchImpl }).load(
    "muğla",
    "datça",
    "mesudiye",
  );

describe("createHttpSettlementDetailRepository", () => {
  it("calls the encoded address and parses dates", async () => {
    const { fetchImpl, calls } = respondWith(json(body()));
    const result = await load(fetchImpl);
    expect(calls).toEqual([`${BASE_URL}${SETTLEMENTS_PATH}/mu%C4%9Fla/dat%C3%A7a/mesudiye`]);
    expect(result).toEqual({ ok: true, value: settlementDetail() });
  });

  it("accepts a settlement without results", async () => {
    const { fetchImpl } = respondWith(
      json({ ...body(), status: "NOT_COMPUTED", access: null, fire: null, nearbyFires: null }),
    );
    const result = await load(fetchImpl);
    expect(result.ok && result.value.access).toBeNull();
  });

  it.each([
    [json({ title: "Bulunamadı" }, 404), "not-found"],
    [json({}, 503), "unreachable"],
    [new TypeError("fetch failed"), "unreachable"],
    [new Response("not json", { status: 200 }), "invalid-response"],
    [json({ ...body(), status: "UNKNOWN" }), "invalid-response"],
  ])("maps failures (%#)", async (response, failure) => {
    const { fetchImpl } = respondWith(response);
    await expect(load(fetchImpl)).resolves.toEqual({ ok: false, error: failure });
  });
});

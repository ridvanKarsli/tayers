import { fetchJson, HttpError, type FetchLike } from "./fetchJson";

const URL = "http://backend:8080/api/v1/system/status";

async function captureError(promise: Promise<unknown>): Promise<HttpError> {
  try {
    await promise;
  } catch (error) {
    if (error instanceof HttpError) return error;
    throw error;
  }
  throw new Error("HttpError bekleniyordu");
}

describe("fetchJson", () => {
  it("returns the parsed body and asks for fresh JSON", async () => {
    let init: RequestInit | undefined;
    const fetchImpl: FetchLike = (_, requestInit) => {
      init = requestInit;
      return Promise.resolve(Response.json({ a: 1 }));
    };

    await expect(fetchJson(URL, { fetchImpl })).resolves.toEqual({ a: 1 });
    expect(init?.cache).toBe("no-store");
    expect(new Headers(init?.headers).get("Accept")).toBe("application/json");
    expect(init?.signal).toBeInstanceOf(AbortSignal);
  });

  it("classifies non-2xx responses as http errors with their status", async () => {
    const error = await captureError(
      fetchJson(URL, { fetchImpl: () => Promise.resolve(new Response("", { status: 503 })) }),
    );

    expect(error.kind).toBe("http");
    expect(error.status).toBe(503);
  });

  it("classifies rejected requests as network errors", async () => {
    const error = await captureError(
      fetchJson(URL, { fetchImpl: () => Promise.reject(new TypeError("fetch failed")) }),
    );

    expect(error.kind).toBe("network");
  });

  it("classifies timeouts separately", async () => {
    const neverAnswers: FetchLike = (_, init) =>
      new Promise((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () => reject(init.signal?.reason));
      });

    const error = await captureError(fetchJson(URL, { fetchImpl: neverAnswers, timeoutMs: 10 }));

    expect(error.kind).toBe("timeout");
  });

  it("classifies unparsable bodies as invalid json", async () => {
    const error = await captureError(
      fetchJson(URL, { fetchImpl: () => Promise.resolve(new Response("<html>", { status: 200 })) }),
    );

    expect(error.kind).toBe("invalid-json");
  });
});

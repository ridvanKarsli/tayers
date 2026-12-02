import { DEFAULT_API_BASE_URL, readApiBaseUrl } from "./serverEnv";

describe("readApiBaseUrl", () => {
  it("falls back to the local backend", () => {
    expect(readApiBaseUrl({})).toBe(DEFAULT_API_BASE_URL);
    expect(readApiBaseUrl({ TAYERS_API_BASE_URL: "  " })).toBe(DEFAULT_API_BASE_URL);
  });

  it("removes trailing slashes", () => {
    expect(readApiBaseUrl({ TAYERS_API_BASE_URL: "http://backend:8080/" })).toBe(
      "http://backend:8080",
    );
  });

  it.each(["backend:8080", "ftp://backend", "bozuk adres"])("rejects %s", (value) => {
    expect(() => readApiBaseUrl({ TAYERS_API_BASE_URL: value })).toThrow(/TAYERS_API_BASE_URL/);
  });
});

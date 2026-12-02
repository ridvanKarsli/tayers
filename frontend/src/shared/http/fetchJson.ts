/** Zaman aşımlı, tür güvenli JSON isteği. Ağ ayrıntılarını tek yerde toplar. */

export type HttpErrorKind = "network" | "timeout" | "http" | "invalid-json";

export class HttpError extends Error {
  constructor(
    readonly kind: HttpErrorKind,
    message: string,
    readonly status?: number,
  ) {
    super(message);
    this.name = "HttpError";
  }
}

export type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

export interface FetchJsonOptions {
  readonly fetchImpl?: FetchLike;
  readonly timeoutMs?: number;
}

const DEFAULT_TIMEOUT_MS = 5_000;

/**
 * `AbortSignal.timeout` bir "TimeoutError" fırlatır. `instanceof DOMException` farklı
 * çalışma ortamları (realm) arasında güvenilir olmadığı için ada bakılır.
 */
function isTimeout(cause: unknown): boolean {
  return (
    typeof cause === "object" && cause !== null && "name" in cause && cause.name === "TimeoutError"
  );
}

/**
 * GET isteği yapar ve gövdeyi doğrulanmamış (`unknown`) JSON olarak döndürür.
 * Doğrulama, veriyi kullanacak katmanın işidir.
 *
 * @throws HttpError ağ hatası, zaman aşımı, 2xx dışı durum ya da geçersiz JSON için
 */
export async function fetchJson(url: string, options: FetchJsonOptions = {}): Promise<unknown> {
  const { fetchImpl = fetch, timeoutMs = DEFAULT_TIMEOUT_MS } = options;

  let response: Response;
  try {
    response = await fetchImpl(url, {
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch (cause) {
    throw new HttpError(isTimeout(cause) ? "timeout" : "network", `İstek başarısız: ${url}`);
  }

  if (!response.ok) {
    throw new HttpError("http", `Beklenmeyen yanıt (${response.status}): ${url}`, response.status);
  }
  try {
    return await response.json();
  } catch {
    throw new HttpError("invalid-json", `Yanıt geçerli JSON değil: ${url}`, response.status);
  }
}

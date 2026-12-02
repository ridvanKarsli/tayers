/**
 * Sunucu tarafı ortam değişkenleri. Yalnızca sunucu bileşenlerinden çağrılır; tarayıcıya
 * gönderilmez (NEXT_PUBLIC_ öneki taşımaz).
 */

export const DEFAULT_API_BASE_URL = "http://localhost:8080";

/**
 * Backend API'sinin kök adresi (`TAYERS_API_BASE_URL`), sondaki "/" olmadan.
 *
 * @throws Error değer geçerli bir http(s) adresi değilse; yanlış ayarla sessizce çalışmak
 *   yerine açılışta hata vermek daha güvenlidir.
 */
export function readApiBaseUrl(
  env: Readonly<Record<string, string | undefined>> = process.env,
): string {
  const raw = env.TAYERS_API_BASE_URL?.trim() || DEFAULT_API_BASE_URL;
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    throw new Error(`TAYERS_API_BASE_URL geçerli bir adres değil: "${raw}"`);
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new Error(`TAYERS_API_BASE_URL http veya https olmalı: "${raw}"`);
  }
  return url.toString().replace(/\/+$/, "");
}

export const DEFAULT_TILES_DIR = "/tiles";

/**
 * Harita karo kümelerinin klasörü (`TAYERS_TILES_DIR`, D-104): analiz motorunun yazdığı
 * `orman.pmtiles` ve `arazi.pmtiles` dosyaları; ön yüz salt okunur bağlar.
 */
export function readTilesDir(
  env: Readonly<Record<string, string | undefined>> = process.env,
): string {
  return env.TAYERS_TILES_DIR?.trim() || DEFAULT_TILES_DIR;
}

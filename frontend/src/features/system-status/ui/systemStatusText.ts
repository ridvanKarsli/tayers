/**
 * Sistem durumu özelliğinin kullanıcıya görünen Türkçe metinleri.
 * Metin değişikliği ya da ileride çeviri yalnızca bu dosyayı etkiler; domain değişmez.
 */
import type { SystemStatus, SystemStatusFailure } from "../domain/systemStatus";

/** Bilinen veri kaynaklarının okunabilir adları (Şartname Bölüm 5). */
const SOURCE_NAMES: Readonly<Record<string, string>> = {
  osm: "OpenStreetMap",
  tuik: "TÜİK ADNKS",
  worldcover: "ESA WorldCover",
  copernicus_dem: "Copernicus DEM",
  firms: "NASA FIRMS",
  effis: "EFFIS",
  geoboundaries: "geoBoundaries",
  ghs_pop: "GHS-POP",
};

/** Kaynak kodunu okunabilir ada çevirir; bilinmeyen kod olduğu gibi gösterilir. */
export function describeSource(source: string): string {
  return SOURCE_NAMES[source] ?? source;
}

/** Durumu tek cümleyle özetler. */
export function summarize(status: SystemStatus): string {
  if (!status.dataLoaded) {
    return "Veri arşivi boş: henüz hiçbir kaynak indirilmedi.";
  }
  return `${status.dataSources.length} veri kaynağı yerel arşivde.`;
}

/** Hata nedenini kullanıcıya gösterilecek mesaja çevirir. */
export function describeFailure(failure: SystemStatusFailure): string {
  switch (failure) {
    case "unreachable":
      return "Sunucuya şu an ulaşılamıyor. Backend çalışıyor mu?";
    case "invalid-response":
      return "Sunucudan beklenmeyen bir yanıt geldi.";
  }
}

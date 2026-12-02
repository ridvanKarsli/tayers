import type { Geometry } from "geojson";
import {
  exitBucket,
  type AssessmentStatus,
  type ExitBucket,
  type RiskClass,
  type RiskGroup,
} from "@/shared/assessment/assessment";

/**
 * Bir ilin haritası: ilçe sınırları ve yerleşimler. Saf TypeScript; filtreleme ve arama kuralları
 * burada, gösterim `ui` katmanındadır.
 */

export interface Bounds {
  readonly west: number;
  readonly south: number;
  readonly east: number;
  readonly north: number;
}

export interface ProvinceSummary {
  readonly name: string;
  readonly slug: string;
  readonly settlementCount: number;
  readonly bounds: Bounds;
}

export interface DistrictArea {
  readonly name: string;
  readonly slug: string;
  readonly boundary: Geometry;
}

export interface SettlementPoint {
  readonly id: number;
  readonly name: string;
  readonly slug: string;
  readonly districtName: string;
  readonly districtSlug: string;
  readonly lon: number;
  readonly lat: number;
  readonly population: number | null;
  readonly nodeDisjointExits: number | null;
  readonly riskScore: number | null;
  readonly riskClass: RiskClass | null;
  readonly status: AssessmentStatus;
}

export interface ProvinceMap {
  readonly province: ProvinceSummary;
  readonly districts: readonly DistrictArea[];
  readonly settlements: readonly SettlementPoint[];
}

/** Haritanın beklenen yükleme hataları. */
export type MapLoadFailure = "unreachable" | "invalid-response" | "not-found";

/** Kullanıcının seçtiği süzgeç. Boş küme "hiçbiri" demektir. */
export interface MapFilter {
  readonly districtSlug: string | null;
  readonly riskGroups: ReadonlySet<RiskGroup>;
  readonly exitBuckets: ReadonlySet<ExitBucket>;
}

export function riskGroupOf(point: SettlementPoint): RiskGroup {
  return point.riskClass ?? "none";
}

export function matchesFilter(point: SettlementPoint, filter: MapFilter): boolean {
  return (
    (filter.districtSlug === null || point.districtSlug === filter.districtSlug) &&
    filter.riskGroups.has(riskGroupOf(point)) &&
    filter.exitBuckets.has(exitBucket(point.nodeDisjointExits))
  );
}

/**
 * Türkçe duyarlı, büyük-küçük harf ve aksan farkı gözetmeyen karşılaştırma biçimi:
 * "ÇAMLI", "çamlı" ve "camli" aynı aramaya düşer.
 */
export function foldForSearch(text: string): string {
  return text
    .toLocaleLowerCase("tr-TR")
    .replaceAll("ı", "i")
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim();
}

/**
 * Ada göre arama (ilk harften itibaren). Sıra: adı aranan metinle başlayanlar, adındaki bir
 * kelimesi aranan metinle başlayanlar ("kara" → "Tepecik (Karaova)"), sonra adın içinde
 * geçenler; her grup kendi içinde alfabetik. En çok `limit` sonuç.
 */
export function searchSettlements(
  points: readonly SettlementPoint[],
  query: string,
  limit = 10,
): SettlementPoint[] {
  const needle = foldForSearch(query);
  if (needle.length === 0) {
    return [];
  }
  const scored = points.flatMap((point) => {
    const name = foldForSearch(point.name);
    const rank = name.startsWith(needle)
      ? 0
      : name.includes(` ${needle}`)
        ? 1
        : name.includes(needle)
          ? 2
          : -1;
    return rank < 0 ? [] : [{ point, rank }];
  });
  return scored
    .sort((a, b) => a.rank - b.rank || a.point.name.localeCompare(b.point.name, "tr-TR"))
    .slice(0, limit)
    .map(({ point }) => point);
}

/** Yerleşim sayfasının adresi: `/yerlesim/{il}/{ilce}/{ad}` (Şartname Bölüm 9). */
export function settlementPath(provinceSlug: string, point: SettlementPoint): string {
  return `/yerlesim/${provinceSlug}/${point.districtSlug}/${point.slug}`;
}

/** Sınıf ve çıkış dağılımı (süzgeç panelindeki sayılar için). */
export function countBy<K extends string>(
  points: readonly SettlementPoint[],
  key: (point: SettlementPoint) => K,
): ReadonlyMap<K, number> {
  const counts = new Map<K, number>();
  for (const point of points) {
    const k = key(point);
    counts.set(k, (counts.get(k) ?? 0) + 1);
  }
  return counts;
}

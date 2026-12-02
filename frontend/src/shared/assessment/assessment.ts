/**
 * Değerlendirme sonuçlarının ortak sözlüğü: risk sınıfları, değerlendirme durumu ve çıkış sayısı
 * kümeleri. Harita ve yerleşim sayfası aynı kavramları aynı adla ve aynı renkle gösterir.
 */

/** Risk sınıfları, düşükten yükseğe (Şartname Bölüm 7.3/5). */
export const RISK_CLASSES = ["Düşük", "Orta", "Yüksek", "Çok yüksek"] as const;

export type RiskClass = (typeof RISK_CLASSES)[number];

export function isRiskClass(value: string): value is RiskClass {
  return (RISK_CLASSES as readonly string[]).includes(value);
}

/** Backend'in değerlendirme durumu. */
export const ASSESSMENT_STATUSES = [
  "SCORED",
  "NO_FOREST_CONTACT",
  "NOT_EVALUATED",
  "NOT_COMPUTED",
] as const;

export type AssessmentStatus = (typeof ASSESSMENT_STATUSES)[number];

/** Kullanıcıya gösterilen durum metni. */
export const STATUS_LABELS: Readonly<Record<AssessmentStatus, string>> = {
  SCORED: "Puanlandı",
  NO_FOREST_CONTACT: "Ormanla temaslı değil",
  NOT_EVALUATED: "Değerlendirilemedi",
  NOT_COMPUTED: "Henüz hesaplanmadı",
};

/** Haritada risk sınıfı olmayan yerleşimlerin kümesi. */
export type RiskGroup = RiskClass | "none";

export const RISK_GROUPS: readonly RiskGroup[] = [...RISK_CLASSES, "none"];

/**
 * Sınıf renkleri: sarıdan koyu kırmızıya sıralı; renk körlüğünde de açıklıktan ayırt edilir.
 * Renk tek başına anlam taşımaz: sınıf adı her yerde yazıyla da gösterilir.
 */
export const RISK_COLORS: Readonly<Record<RiskGroup, string>> = {
  Düşük: "#f2d16b",
  Orta: "#ec9a3c",
  Yüksek: "#d9532b",
  "Çok yüksek": "#8f1d21",
  none: "#9aa39d",
};

/**
 * Risk sınıflarının puan aralıkları (analysis/config/config.yaml → fire_risk.classes ile aynı).
 * Yerleşim sayfasındaki ölçekte puanın yerini göstermek için kullanılır.
 */
export const RISK_CLASS_RANGES: Readonly<Record<RiskClass, readonly [number, number]>> = {
  Düşük: [0, 20],
  Orta: [20, 40],
  Yüksek: [40, 65],
  "Çok yüksek": [65, 100],
};

export const RISK_GROUP_LABELS: Readonly<Record<RiskGroup, string>> = {
  Düşük: "Düşük",
  Orta: "Orta",
  Yüksek: "Yüksek",
  "Çok yüksek": "Çok yüksek",
  none: "Puan yok",
};

/** Bağımsız (düğüm-ayrık) çıkış sayısı kümeleri (Şartname Bölüm 9: 1, 2, 3+). */
export const EXIT_BUCKETS = ["1", "2", "3+", "none"] as const;

export type ExitBucket = (typeof EXIT_BUCKETS)[number];

export const EXIT_BUCKET_LABELS: Readonly<Record<ExitBucket, string>> = {
  "1": "Tek çıkış",
  "2": "2 çıkış",
  "3+": "3 ve üstü",
  none: "Hesaplanmadı / yol yok",
};

export function exitBucket(nodeDisjointExits: number | null): ExitBucket {
  if (nodeDisjointExits === null || nodeDisjointExits < 1) {
    return "none";
  }
  if (nodeDisjointExits === 1) {
    return "1";
  }
  return nodeDisjointExits === 2 ? "2" : "3+";
}

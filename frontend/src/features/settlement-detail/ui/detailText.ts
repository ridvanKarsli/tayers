import { STATUS_LABELS } from "@/shared/assessment/assessment";
import type {
  AccessResult,
  DetailLoadFailure,
  FireResult,
  RiskBreakdown,
  SettlementDetail,
} from "../domain/settlementDetail";

/** Yerleşim sayfasında kullanıcıya gösterilen metinler ve biçimler. */

const integer = new Intl.NumberFormat("tr-TR");
const oneDecimal = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 1 });
const dateFormat = new Intl.DateTimeFormat("tr-TR", {
  dateStyle: "long",
  timeZone: "Europe/Istanbul",
});

/** Çıkış renkleri: her yol haritada ve tabloda aynı renkte (Şartname Bölüm 9). */
export const EXIT_COLORS = [
  "#1f6fb2",
  "#7a4fb5",
  "#1a9a70",
  "#c05a1b",
  "#b8357a",
  "#5c8a1e",
  "#a07812",
  "#3b8fa8",
  "#6d6d6d",
  "#a0522d",
] as const;

/** Geçmiş yangın tespitlerinin rengi (harita, lejant ve yıl çubukları). */
export const FIRE_COLOR = "#f0480c";

export function exitColor(number: number): string {
  return EXIT_COLORS[(number - 1) % EXIT_COLORS.length] ?? EXIT_COLORS[0];
}

export function formatCount(value: number | null, unit = ""): string {
  return value === null ? "—" : `${integer.format(value)}${unit}`;
}

export function formatPercent(ratio: number | null): string {
  return ratio === null ? "—" : `%${integer.format(Math.round(ratio * 100))}`;
}

export function formatKm(meters: number): string {
  return `${oneDecimal.format(meters / 1000)} km`;
}

export function formatDate(value: Date | string): string {
  return dateFormat.format(typeof value === "string" ? new Date(`${value}T12:00:00Z`) : value);
}

export function statusLine(detail: SettlementDetail): string {
  const fire = detail.fire;
  if (detail.status === "SCORED" && fire?.riskClass && fire.riskScore !== null) {
    return `${fire.riskClass} tahliye riski · ${oneDecimal.format(fire.riskScore)}/100`;
  }
  return STATUS_LABELS[detail.status];
}

/** Bağımsız çıkış sayısının yorumu (sınıflama düğüm-ayrık sayıyla yapılır, Bölüm 7.2). */
export function exitsVerdict(access: AccessResult): string {
  const exits = access.nodeDisjointExits;
  if (exits === null) {
    return "Yol bağlantısı bulunamadığı için çıkış sayısı hesaplanamadı.";
  }
  if (exits === 0) {
    return "Güvenli bölgeye giden bir yol bulunamadı.";
  }
  if (exits === 1) {
    return "Tek bağımsız çıkış yolu var: tek bir kavşak ya da yol parçası kapanınca dış dünyayla bağlantı kesilir.";
  }
  return `${exits} bağımsız çıkış yolu var: hiçbiri aynı kavşaktan geçmez.`;
}

/**
 * Tek bir kavşak ya da yol kapanınca en kötü durumda kalan çıkış (Menger: düğüm-ayrık k yol
 * varsa tek kapanma en fazla birini keser).
 */
export function closureText(access: AccessResult): string {
  const exits = access.nodeDisjointExits;
  if (exits === null) {
    return "—";
  }
  if (exits === 0) {
    return "Yol yok";
  }
  return exits === 1 ? "Bağlantı kesilebilir" : `En az ${exits - 1} çıkış kalır`;
}

export function covaText(access: AccessResult): string {
  if (access.covaRequiredExits === null || access.covaDeficit === null) {
    return "Hane sayısı bilinmediği için değerlendirilemedi";
  }
  return access.covaDeficit
    ? `Yetersiz: hane sayısına göre en az ${access.covaRequiredExits} çıkış gerekir`
    : `Yeterli (gereken: ${access.covaRequiredExits})`;
}

export function forestContactText(fire: FireResult): string {
  if (!fire.forestContact) {
    return "Ormanla temaslı değil";
  }
  return fire.forestNearEdge
    ? "Ormanla temaslı (sınıra 200 m'den yakın orman var)"
    : "Ormanla temaslı (çevrede yoğun orman)";
}

/** Puan dökümündeki blokların adı, azami puanı ve kısa açıklaması (D-067). */
export const RISK_BLOCKS: ReadonlyArray<{
  readonly key: keyof RiskBreakdown;
  readonly label: string;
  readonly max: number;
  readonly hint: string;
}> = [
  {
    key: "exits",
    label: "Bağımsız çıkış sayısı",
    max: 55,
    hint: "0 çıkış 55, 1 çıkış 45, 2 çıkış 28, 3 çıkış 15, 4 çıkış 7, 5 ve üstü 0",
  },
  {
    key: "exitForest",
    label: "Çıkış yollarının ormandan geçmesi",
    max: 25,
    hint: "En az ormanlı çıkışın ilk 5 km'sindeki orman oranı",
  },
  {
    key: "capacity",
    label: "Hane sayısına göre çıkış yeterliliği",
    max: 10,
    hint: "Hane sayısına göre gereken çıkıştan azı varsa",
  },
  { key: "surroundings", label: "Çevredeki orman", max: 5, hint: "1 km çevredeki orman oranı" },
  {
    key: "history",
    label: "Geçmiş yangınlar",
    max: 5,
    hint: "Son 10 yılda 5 km çevredeki tespit; 30 ve üstünde tam puan",
  },
];

export function formatPoints(value: number | null): string {
  return value === null ? "veri yok" : oneDecimal.format(value);
}

export function describeDetailFailure(failure: DetailLoadFailure): string {
  switch (failure) {
    case "not-found":
      return "Bu adreste bir yerleşim bulunamadı.";
    case "invalid-response":
    case "unreachable":
      return "Bilgiler şu anda yüklenemiyor. Lütfen biraz sonra yeniden deneyin.";
  }
}

/** Elle kontrol (uydu görüntüsü) için dış harita bağlantıları; kullanıcı tıklarsa açılır. */
export function externalMapLinks(
  lat: number,
  lon: number,
): ReadonlyArray<readonly [string, string]> {
  const at = `${lat.toFixed(5)},${lon.toFixed(5)}`;
  return [
    ["Uydu görüntüsünde aç", `https://www.google.com/maps/@${at},1500m/data=!3m1!1e3`],
    [
      "Yol haritasında aç",
      `https://www.openstreetmap.org/#map=15/${lat.toFixed(5)}/${lon.toFixed(5)}`,
    ],
  ];
}

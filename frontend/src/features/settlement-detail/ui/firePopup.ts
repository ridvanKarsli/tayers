import { formatCount, formatDate } from "./detailText";

/** Yangın noktasının açılır penceresinde gösterilen bilgiler. */
export interface FireSpot {
  readonly date: string;
  /** Yerleşimin noktasına uzaklık (metre). */
  readonly distanceM: number;
  /** Aynı gün bu çevrede algılanan nokta sayısı (bu nokta dahil). */
  readonly sameDay: number;
}

const kmFormat = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 1 });

/** Aynı günün tespitleri büyük bir yangının parçalarıdır; ziyaretçiye bu bağ gösterilir. */
export function fireSpotLines(spot: FireSpot): string[] {
  const lines = [
    formatDate(spot.date),
    spot.distanceM < 1000
      ? "Yerleşime 1 km'den yakın"
      : `Yerleşime ${kmFormat.format(spot.distanceM / 1000)} km`,
  ];
  if (spot.sameDay > 1) {
    lines.push(`Aynı gün çevrede ${formatCount(spot.sameDay)} noktada yangın algılandı`);
  }
  return lines;
}

/**
 * Yangın noktasının açılır penceresi. Metinler `textContent` ile yazılır. Kaynak adı geçmez
 * (D-064); yalnızca ne olduğu anlatılır.
 */
export function firePopupContent(spot: FireSpot, doc: Document = document): HTMLElement {
  const root = doc.createElement("div");
  root.className = "tayers-popup";
  const title = doc.createElement("strong");
  title.textContent = "Geçmiş orman yangını";
  const facts = doc.createElement("ul");
  for (const text of fireSpotLines(spot)) {
    const item = doc.createElement("li");
    item.textContent = text;
    facts.append(item);
  }
  const note = doc.createElement("span");
  note.className = "tayers-popup-note";
  note.textContent =
    "Uydu bu noktada aktif yangın ısısı algıladı. Büyük bir yangın haritada birçok nokta olarak görünür.";
  root.append(title, facts, note);
  return root;
}

/** İki nokta arasındaki yer yüzeyi uzaklığı (metre, haversine). */
export function distanceM(a: readonly [number, number], b: readonly [number, number]): number {
  const rad = Math.PI / 180;
  const [lon1, lat1] = a;
  const [lon2, lat2] = b;
  const h =
    Math.sin(((lat2 - lat1) * rad) / 2) ** 2 +
    Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(((lon2 - lon1) * rad) / 2) ** 2;
  return 2 * 6_371_000 * Math.asin(Math.sqrt(h));
}

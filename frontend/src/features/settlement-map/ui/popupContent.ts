import { settlementPath, type SettlementPoint } from "../domain/provinceMap";
import { describeExits, describePopulation, describeRisk } from "./mapText";

/**
 * Açılır pencerenin içeriği. Metinler `textContent` ile yazılır: yerleşim adları kullanıcıya
 * HTML olarak yorumlatılmaz.
 */
export function popupContent(
  point: SettlementPoint,
  provinceSlug: string,
  doc: Document = document,
): HTMLElement {
  const root = doc.createElement("div");
  root.className = "tayers-popup";
  const title = doc.createElement("strong");
  title.textContent = point.name;
  const district = doc.createElement("span");
  district.textContent = point.districtName;
  const facts = doc.createElement("ul");
  for (const text of [describeRisk(point), describeExits(point), describePopulation(point)]) {
    const item = doc.createElement("li");
    item.textContent = text;
    facts.append(item);
  }
  const link = doc.createElement("a");
  link.href = settlementPath(provinceSlug, point);
  link.textContent = "Yerleşimin ayrıntıları";
  root.append(title, district, facts, link);
  return root;
}

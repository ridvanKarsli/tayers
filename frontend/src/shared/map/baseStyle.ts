import type { StyleSpecification } from "maplibre-gl";

/**
 * Altlıksız temel harita stili (Sürüm 1a, iç kullanım).
 *
 * Çalışma anında hiçbir dış servise bağlanılmaz (Şartname Bölüm 11): karo sunucusu, yazı tipi
 * (glyph) ya da simge sunucusu yoktur. Bu yüzden harita üzerinde yazı katmanı kullanılmaz; adlar
 * açılır pencerede ve sayfada HTML olarak gösterilir. Altlık (PMTiles) Sürüm 1b'de eklenecek.
 */
export const MAP_ATTRIBUTION =
  '<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">© OpenStreetMap katkıda bulunanlar</a>';

export function baseStyle(background = "#eef1ec"): StyleSpecification {
  return {
    version: 8,
    sources: {},
    layers: [{ id: "background", type: "background", paint: { "background-color": background } }],
  };
}

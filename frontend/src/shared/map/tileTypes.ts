/**
 * Haritanın resim karo kümeleri (D-104): yangına yatkın orman ve maki ile gölgeli arazi
 * kabartması. Analiz motoru Türkiye geneli için üretir; tarayıcı karoları bu uygulamanın kendi
 * adresinden alır (`/karolar/{küme}/{z}/{x}/{y}`). Saf türler; domain katmanları da kullanır.
 */

export type LayerKind = "vegetation" | "relief";

/** Bir karo kümesi: adresteki adı, veri sürümü (önbellek için), yakınlık aralığı ve alanı. */
export interface TileSet {
  readonly name: string;
  readonly version: string;
  readonly minZoom: number;
  readonly maxZoom: number;
  /** Batı, güney, doğu, kuzey (derece). */
  readonly bounds: readonly [number, number, number, number];
}

export type MapTiles = Readonly<Record<LayerKind, TileSet | null>>;

export const NO_TILES: MapTiles = { vegetation: null, relief: null };

/** Adresteki küme adları (dosya adlarıyla aynı). */
export const TILE_SET_NAMES: Readonly<Record<LayerKind, string>> = {
  vegetation: "orman",
  relief: "arazi",
};

import type * as MapLibre from "maplibre-gl";

/**
 * MapLibre'yi yalnızca tarayıcıda, ilk ihtiyaçta yükler (sunucu tarafı oluşturmada `window`
 * yoktur) ve worker adresini ayarlar. Worker dosyası derlemede `public/vendor/` altına kopyalanır
 * (scripts/copy-maplibre-worker.mjs).
 */
export const MAPLIBRE_WORKER_URL = "/vendor/maplibre-gl-worker.mjs";

type MapLibreModule = typeof MapLibre;

let loading: Promise<MapLibreModule> | null = null;

export function loadMaplibre(): Promise<MapLibreModule> {
  loading ??= import("maplibre-gl").then((maplibre) => {
    maplibre.setWorkerUrl(`${MAPLIBRE_WORKER_URL}?v=${maplibre.getVersion()}`);
    return maplibre;
  });
  return loading;
}

/** Kullanıcı hareketi azaltmayı seçtiyse (işletim sistemi ayarı) harita geçişleri anlık olur. */
export function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true
  );
}

/**
 * Harita kabının boyutu değişince (yerleşim düzeni, yazı tipi, ekran döndürme) çizim alanını
 * yeniler. MapLibre yalnızca pencere boyutunu izler; kap ilk çizimde henüz boyutlanmamış
 * olabilir. Gözlemciyi kaldıran fonksiyonu döndürür.
 */
export function followContainerSize(
  container: HTMLElement,
  map: { resize: () => unknown },
): () => void {
  if (typeof ResizeObserver === "undefined") {
    return () => undefined;
  }
  const observer = new ResizeObserver(() => map.resize());
  observer.observe(container);
  return () => observer.disconnect();
}

/**
 * MapLibre 6 web worker'ını `public/vendor/` altına kopyalar.
 *
 * Kütüphane worker dosyasını kendi modül adresine göre arar; Next.js paketlediğinde bu adres
 * `_next/static/chunks/` olur ve dosya orada yoktur. Worker bu yüzden sabit bir adresten sunulur
 * (bkz. `src/shared/map/maplibre.ts`). Dış servis yoktur: dosya node_modules'tan gelir.
 */
import { copyFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const require = createRequire(import.meta.url);
const packageDir = dirname(require.resolve("maplibre-gl/package.json"));
const target = join(root, "public", "vendor");

mkdirSync(target, { recursive: true });
copyFileSync(
  join(packageDir, "dist", "maplibre-gl-worker.mjs"),
  join(target, "maplibre-gl-worker.mjs"),
);

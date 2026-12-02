import { readTile } from "@/shared/map/tileArchive";

/**
 * Harita karosu (D-104): `/karolar/{orman|arazi}/{z}/{x}/{y}`. Karo yoksa (deniz, ormansız
 * alan) 204 döner; harita bunu boş karo sayar. Adres kümenin sürümünü (`?v=`) taşır; sürüm
 * değişince adres de değişir, bu yüzden karo uzun süre önbelleklenir.
 */
export async function GET(
  request: Request,
  { params }: { params: Promise<{ kume: string; z: string; x: string; y: string }> },
): Promise<Response> {
  const { kume, z, x, y } = await params;
  const zoom = Number(z);
  const column = Number(x);
  const row = Number(y.replace(/\.png$/, ""));
  const valid = [zoom, column, row].every((n) => Number.isInteger(n) && n >= 0);
  if (!valid || zoom > 22) {
    return new Response(null, { status: 400 });
  }
  const tile = await readTile(kume, zoom, column, row);
  const versioned = new URL(request.url).searchParams.has("v");
  const cache = versioned ? "public, max-age=2592000, immutable" : "public, max-age=300";
  if (!tile) {
    return new Response(null, { status: 204, headers: { "cache-control": cache } });
  }
  return new Response(tile as BodyInit, {
    status: 200,
    headers: { "content-type": "image/png", "cache-control": cache },
  });
}

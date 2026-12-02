import { open, stat, type FileHandle } from "node:fs/promises";
import path from "node:path";
import { PMTiles, type RangeResponse, type Source } from "pmtiles";
import { readTilesDir } from "@/shared/config/serverEnv";
import { NO_TILES, TILE_SET_NAMES, type LayerKind, type MapTiles, type TileSet } from "./tileTypes";

/**
 * Karo kümelerini (PMTiles) sunucuda okur (D-104). Yalnızca sunucu kodundan çağrılır. Dosya
 * analiz motoru tarafından yenilenince (değişme zamanı) yeniden açılır.
 */

const NAMES = new Set(Object.values(TILE_SET_NAMES));

class FileSource implements Source {
  private handle: Promise<FileHandle> | null = null;

  constructor(private readonly file: string) {}

  getKey(): string {
    return this.file;
  }

  async getBytes(offset: number, length: number): Promise<RangeResponse> {
    this.handle ??= open(this.file, "r");
    const handle = await this.handle;
    const buffer = Buffer.alloc(length);
    const { bytesRead } = await handle.read(buffer, 0, length, offset);
    const data = buffer.buffer.slice(buffer.byteOffset, buffer.byteOffset + bytesRead);
    return { data: data as ArrayBuffer };
  }

  async close(): Promise<void> {
    if (this.handle) {
      await (await this.handle).close();
    }
  }
}

interface OpenArchive {
  readonly modified: number;
  readonly source: FileSource;
  readonly archive: PMTiles;
}

const opened = new Map<string, OpenArchive>();

async function archiveFor(name: string): Promise<PMTiles | null> {
  if (!NAMES.has(name)) {
    return null;
  }
  const file = path.join(readTilesDir(), `${name}.pmtiles`);
  let modified: number;
  try {
    modified = (await stat(file)).mtimeMs;
  } catch {
    return null; // Küme henüz üretilmedi.
  }
  const current = opened.get(name);
  if (current?.modified === modified) {
    return current.archive;
  }
  void current?.source.close();
  const source = new FileSource(file);
  const archive = new PMTiles(source);
  opened.set(name, { modified, source, archive });
  return archive;
}

/** Karonun PNG baytları; küme ya da karo yoksa `null` (boş karo). */
export async function readTile(
  name: string,
  z: number,
  x: number,
  y: number,
): Promise<Uint8Array | null> {
  const archive = await archiveFor(name);
  const tile = await archive?.getZxy(z, x, y);
  return tile ? new Uint8Array(tile.data) : null;
}

async function tileSet(kind: LayerKind): Promise<TileSet | null> {
  const name = TILE_SET_NAMES[kind];
  try {
    const archive = await archiveFor(name);
    if (!archive) {
      return null;
    }
    const [header, metadata] = await Promise.all([archive.getHeader(), archive.getMetadata()]);
    const version = (metadata as { version?: unknown } | null)?.version;
    return {
      name,
      version: typeof version === "string" ? version : String(header.etag ?? "0"),
      minZoom: header.minZoom,
      maxZoom: header.maxZoom,
      bounds: [header.minLon, header.minLat, header.maxLon, header.maxLat],
    };
  } catch {
    return null; // Okunamayan küme gösterilmez; harita katmansız açılır.
  }
}

/** Sayfaya verilecek karo kümeleri (üretilmemiş olan `null`). */
export async function loadMapTiles(): Promise<MapTiles> {
  const [vegetation, relief] = await Promise.all([tileSet("vegetation"), tileSet("relief")]);
  return vegetation || relief ? { vegetation, relief } : NO_TILES;
}

import { copyFile, mkdtemp } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { GET } from "@/app/karolar/[kume]/[z]/[x]/[y]/route";
import { loadMapTiles, readTile } from "./tileArchive";

/** `testing/data/tiles.pmtiles`: z12 2355/1606 ve z13 4710/3212 karoları, sürüm "test-v1". */
const FIXTURE = path.join(__dirname, "../../testing/data/tiles.pmtiles");

async function tilesDir(names: readonly string[]): Promise<string> {
  const dir = await mkdtemp(path.join(tmpdir(), "karolar-"));
  for (const name of names) {
    await copyFile(FIXTURE, path.join(dir, `${name}.pmtiles`));
  }
  vi.stubEnv("TAYERS_TILES_DIR", dir);
  return dir;
}

function request(url: string, params: Record<string, string>) {
  return GET(new Request(`http://localhost${url}`), { params: Promise.resolve(params) } as never);
}

describe("tile archive", () => {
  afterEach(() => vi.unstubAllEnvs());

  it("lists the tile sets that exist with their version and zooms", async () => {
    await tilesDir(["orman"]);
    const tiles = await loadMapTiles();
    expect(tiles.vegetation).toEqual({
      name: "orman",
      version: "test-v1",
      minZoom: 12,
      maxZoom: 13,
      bounds: [27, 36, 28, 37],
    });
    expect(tiles.relief).toBeNull();
  });

  it("reads tiles and answers missing ones as empty", async () => {
    await tilesDir(["orman", "arazi"]);
    expect((await readTile("arazi", 13, 4710, 3212))?.slice(1, 4)).toEqual(
      new Uint8Array([0x50, 0x4e, 0x47]), // "PNG"
    );
    expect(await readTile("arazi", 13, 1, 1)).toBeNull();
    expect(await readTile("uydu", 13, 4710, 3212)).toBeNull(); // bilinmeyen küme
  });

  it("serves tiles over http with long caching for versioned addresses", async () => {
    await tilesDir(["orman"]);
    const tile = await request("/karolar/orman/13/4710/3212?v=test-v1", {
      kume: "orman",
      z: "13",
      x: "4710",
      y: "3212",
    });
    expect(tile.status).toBe(200);
    expect(tile.headers.get("content-type")).toBe("image/png");
    expect(tile.headers.get("cache-control")).toContain("immutable");
    const empty = await request("/karolar/orman/13/1/1", {
      kume: "orman",
      z: "13",
      x: "1",
      y: "1",
    });
    expect(empty.status).toBe(204);
    const bad = await request("/karolar/orman/x/1/1", { kume: "orman", z: "x", x: "1", y: "1" });
    expect(bad.status).toBe(400);
  });
});

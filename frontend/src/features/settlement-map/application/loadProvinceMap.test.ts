import { ok } from "@/shared/lib/result";
import { provinceMap } from "@/testing/fixtures";
import { listProvinces, loadProvinceMap } from "./loadProvinceMap";
import type { ProvinceMapRepository } from "./ports";

describe("province map use cases", () => {
  const map = provinceMap();
  const repository: ProvinceMapRepository = {
    listProvinces: vi.fn(() => Promise.resolve(ok([map.province]))),
    loadProvinceMap: vi.fn(() => Promise.resolve(ok(map))),
  };

  it("lists provinces through the port", async () => {
    await expect(listProvinces(repository)).resolves.toEqual(ok([map.province]));
  });

  it("loads one province by slug", async () => {
    await expect(loadProvinceMap(repository, "mugla")).resolves.toEqual(ok(map));
    expect(repository.loadProvinceMap).toHaveBeenCalledWith("mugla");
  });
});

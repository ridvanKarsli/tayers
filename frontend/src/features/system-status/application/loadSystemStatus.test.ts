import { err } from "@/shared/lib/result";
import { loadSystemStatus } from "./loadSystemStatus";
import type { SystemStatusRepository } from "./ports";

describe("loadSystemStatus", () => {
  it("returns what the repository provides", async () => {
    const repository: SystemStatusRepository = {
      fetchStatus: () => Promise.resolve(err("unreachable")),
    };

    await expect(loadSystemStatus(repository)).resolves.toEqual({
      ok: false,
      error: "unreachable",
    });
  });
});

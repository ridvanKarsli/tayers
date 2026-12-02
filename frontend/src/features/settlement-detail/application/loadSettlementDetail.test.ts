import { ok } from "@/shared/lib/result";
import { settlementDetail } from "@/testing/fixtures";
import { loadSettlementDetail } from "./loadSettlementDetail";

describe("loadSettlementDetail", () => {
  it("loads the settlement at the given address", async () => {
    const detail = settlementDetail();
    const load = vi.fn(() => Promise.resolve(ok(detail)));
    await expect(
      loadSettlementDetail(
        { load },
        { province: "mugla", district: "datca", settlement: "mesudiye" },
      ),
    ).resolves.toEqual(ok(detail));
    expect(load).toHaveBeenCalledWith("mugla", "datca", "mesudiye");
  });
});

import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import {
  fakeMaplibreModule,
  lastMap,
  resetFakeMaplibre,
  type FakeSource,
} from "@/testing/fakeMaplibre";
import type { ProvinceOverview } from "../domain/overview";
import { OVERVIEW_SOURCE, PROVINCE_FILL_LAYER } from "./overviewLayers";
import { TurkeyOverview } from "./TurkeyOverview";

vi.mock("maplibre-gl", () => fakeMaplibreModule);

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

const provinces: ProvinceOverview[] = [
  {
    name: "Muğla",
    slug: "mugla",
    settlementCount: 617,
    singleExit: 73,
    risk: { low: 186, medium: 177, high: 125, veryHigh: 35 },
    boundary: { type: "MultiPolygon", coordinates: [] },
  },
  {
    name: "Rize",
    slug: "rize",
    settlementCount: 640,
    singleExit: 188,
    risk: { low: 77, medium: 141, high: 219, veryHigh: 159 },
    boundary: { type: "MultiPolygon", coordinates: [] },
  },
];

type Steps = { features: { properties: { slug: string; step: number } }[] };

async function renderOverview() {
  resetFakeMaplibre();
  push.mockClear();
  render(<TurkeyOverview provinces={provinces} />);
  await waitFor(() => expect(lastMap()).toBeDefined());
  const map = lastMap();
  act(() => map.fire("load"));
  const source = (): FakeSource => map.getSource(OVERVIEW_SOURCE)!;
  return { map, steps: () => (source().data as Steps).features.map((f) => f.properties.step) };
}

describe("TurkeyOverview", () => {
  it("ülke toplamlarını gösterir ve illeri risk oranına göre boyar", async () => {
    const { steps } = await renderOverview();

    expect(screen.getByText("1.257")).toBeInTheDocument();
    expect(screen.getByText("194")).toBeInTheDocument();
    // Pay bütün yerleşimler içinde: Muğla 160/617 = %26 → 3. basamak; Rize 378/640 = %59 → 4.
    await waitFor(() => expect(steps()).toEqual([3, 4]));
  });

  it("kap boyutlanınca Türkiye'yi yeniden sığdırır", async () => {
    const { map } = await renderOverview();
    map.fitBounds.mockClear();

    act(() => map.fire("resize"));

    expect(map.fitBounds).toHaveBeenCalledWith([25.6, 35.8, 44.9, 42.2], expect.anything());
  });

  it("ölçü değişince harita yeniden boyanır", async () => {
    const { steps } = await renderOverview();

    fireEvent.click(screen.getByRole("button", { name: "Tek çıkışlı yerleşimler" }));

    expect(screen.getByRole("button", { name: "Tek çıkışlı yerleşimler" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByText("Tek çıkışlı yerleşim oranı")).toBeInTheDocument();
    // Muğla %12 → 1; Rize %29 → 3.
    await waitFor(() => expect(steps()).toEqual([1, 3]));
  });

  it("üzerine gelinen ili yazar, tıklanan ilin haritasını açar", async () => {
    const { map } = await renderOverview();

    act(() => map.fire(`mousemove:${PROVINCE_FILL_LAYER}`, { features: [{ id: 1 }] }));
    expect(screen.getByText(/Rize · yerleşim: 640 · .*: 378 \(%59\)/)).toBeInTheDocument();

    act(() =>
      map.fire(`click:${PROVINCE_FILL_LAYER}`, { features: [{ properties: { slug: "rize" } }] }),
    );
    expect(push).toHaveBeenCalledWith("/harita/rize");
  });
});

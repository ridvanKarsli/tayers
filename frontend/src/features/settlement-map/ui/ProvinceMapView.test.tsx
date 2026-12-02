import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { fakeMaplibreModule, FakePopup, lastMap, resetFakeMaplibre } from "@/testing/fakeMaplibre";
import { NO_TILES } from "@/shared/map/layers";
import { mapTiles, point, provinceMap } from "@/testing/fixtures";
import { ProvinceMapView } from "./ProvinceMapView";

vi.mock("maplibre-gl", () => fakeMaplibreModule);

const settlements = [
  point({ id: 1, name: "Mesudiye" }),
  point({
    id: 2,
    name: "Bitez",
    districtName: "Bodrum",
    districtSlug: "bodrum",
    riskClass: "Düşük",
    riskScore: 10,
    nodeDisjointExits: 3,
  }),
  point({
    id: 3,
    name: "Mezra",
    riskClass: null,
    riskScore: null,
    status: "NOT_EVALUATED",
    nodeDisjointExits: null,
    population: null,
  }),
];

async function renderView(layers = true) {
  render(
    <ProvinceMapView
      map={provinceMap(settlements)}
      roadsUrl="/harita-veri/mugla/yollar"
      tiles={layers ? mapTiles() : NO_TILES}
    />,
  );
  await waitFor(() => expect(lastMap()).toBeDefined());
  const map = lastMap();
  act(() => map.fire("load"));
  return map;
}

function suggestions(): HTMLElement[] {
  return within(screen.getByRole("listbox")).getAllByRole("option");
}

function shownIds(map: ReturnType<typeof lastMap>): number[] {
  const data = map.getSource("settlements")?.data as { features: { properties: { id: number } }[] };
  return data.features.map((f) => f.properties.id);
}

describe("ProvinceMapView", () => {
  beforeEach(resetFakeMaplibre);

  it("sets up sources and layers, with roads read from the given url", async () => {
    const map = await renderView();
    expect(map.options["bounds"]).toEqual([27.2, 36.3, 29.7, 37.6]);
    expect(map.getSource("roads")?.data).toBe("/harita-veri/mugla/yollar");
    expect(map.layers.length).toBeGreaterThan(5);
    expect(shownIds(map)).toEqual([1, 2, 3]);
    expect(screen.getByText("3 / 3 yerleşim gösteriliyor")).toBeInTheDocument();
  });

  it("lays the forest and relief tiles on the map and fades them out when switched off", async () => {
    const map = await renderView();
    expect(map.getSource("vegetation")?.data).toEqual(["/karolar/orman/{z}/{x}/{y}?v=orman-v1"]);
    expect(map.getSource("relief")?.data).toEqual(["/karolar/arazi/{z}/{x}/{y}?v=arazi-v1"]);
    const outside = map.getSource("outside")?.data as { geometry: { coordinates: unknown[] } };
    expect(outside.geometry.coordinates).toHaveLength(3); // dünya + iki ilçe deliği
    expect(map.layers.map((l) => l.id)).toEqual(expect.arrayContaining(["relief", "vegetation"]));

    fireEvent.click(screen.getByRole("checkbox", { name: "Dağlar ve ovalar" }));
    expect(map.paint.get("relief.raster-opacity")).toBe(0);

    fireEvent.click(screen.getByRole("checkbox", { name: "Orman ve maki" }));
    expect(map.paint.get("vegetation.raster-opacity")).toBe(0);
    fireEvent.click(screen.getByRole("checkbox", { name: "Ana yollar" }));
    expect(map.paint.get("road-motorway.line-opacity")).toBe(0);
    fireEvent.click(screen.getByRole("checkbox", { name: "Orman ve maki" }));
    expect(map.paint.get("vegetation.raster-opacity")).toEqual(
      expect.arrayContaining(["interpolate"]),
    );
  });

  it("has no layer switches when the province has no layers yet", async () => {
    const map = await renderView(false);
    expect(map.getSource("vegetation")).toBeUndefined();
    expect(screen.queryByRole("checkbox", { name: "Orman ve maki" })).toBeNull();
    expect(screen.queryByRole("checkbox", { name: "Dağlar ve ovalar" })).toBeNull();
  });

  it("filters by district and fits the map to it", async () => {
    const map = await renderView();
    fireEvent.change(screen.getByLabelText("İlçe"), { target: { value: "bodrum" } });
    expect(shownIds(map)).toEqual([2]);
    expect(map.fitBounds).toHaveBeenLastCalledWith([27.2, 37, 27.6, 37.2], expect.anything());
    expect(screen.getByText("1 / 3 yerleşim gösteriliyor")).toBeInTheDocument();
  });

  it("filters by risk group and exit bucket, and resets", async () => {
    const map = await renderView();
    fireEvent.click(screen.getByRole("checkbox", { name: /Puan yok/ }));
    expect(shownIds(map)).toEqual([1, 2]);
    fireEvent.click(screen.getByRole("checkbox", { name: /Tek çıkış/ }));
    expect(shownIds(map)).toEqual([2]);
    fireEvent.click(screen.getByRole("checkbox", { name: /Tek çıkış/ }));
    expect(shownIds(map)).toEqual([1, 2]);
    fireEvent.click(screen.getByRole("button", { name: "Süzgeçleri temizle" }));
    expect(shownIds(map)).toEqual([1, 2, 3]);
  });

  it("suggests from the first letter and selects by click", async () => {
    const map = await renderView();
    const box = screen.getByRole("combobox", { name: "Yerleşim ara" });
    fireEvent.change(box, { target: { value: "b" } });
    expect(box).toHaveAttribute("aria-expanded", "true");
    fireEvent.mouseDown(screen.getByRole("option", { name: /Bitez/ }));
    fireEvent.click(screen.getByRole("option", { name: /Bitez/ }));

    const popup = FakePopup.instances[0]!;
    expect(popup.map).toBe(map);
    expect(popup.content?.textContent).toContain("Bitez");
    expect(map.easeTo).toHaveBeenCalledWith(expect.objectContaining({ zoom: 12 }));
    expect(box).toHaveValue("Bitez");
    expect(screen.queryByRole("listbox")).toBeNull();
    // Seçim bir süzgeç değildir: bütün noktalar haritada kalır.
    expect(shownIds(map)).toEqual([1, 2, 3]);

    act(() => popup.handlers.get("close")?.());
    expect(popup.remove).toHaveBeenCalled();
    expect(box).toHaveValue("");
  });

  it("moves with the arrow keys and selects with Enter", async () => {
    await renderView();
    const box = screen.getByRole("combobox", { name: "Yerleşim ara" });
    fireEvent.change(box, { target: { value: "e" } });
    const options = suggestions();
    expect(options[0]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(box, { key: "ArrowDown" });
    expect(suggestions()[1]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(box, { key: "ArrowUp" });
    fireEvent.keyDown(box, { key: "ArrowUp" });
    expect(suggestions().at(-1)).toHaveAttribute("aria-selected", "true");
    fireEvent.mouseEnter(suggestions()[0]!);
    fireEvent.keyDown(box, { key: "Enter" });
    expect(box).toHaveValue(options[0]!.querySelector("strong")!.textContent);
    expect(FakePopup.instances[0]?.map).not.toBeNull();
  });

  it("closes with Escape or blur and clears with the button", async () => {
    const map = await renderView();
    const box = screen.getByRole("combobox", { name: "Yerleşim ara" });
    fireEvent.change(box, { target: { value: "mes" } });
    fireEvent.keyDown(box, { key: "Escape" });
    expect(screen.queryByRole("listbox")).toBeNull();
    fireEvent.change(box, { target: { value: "mes" } });
    fireEvent.keyDown(box, { key: "x" });
    fireEvent.blur(box);
    expect(screen.queryByRole("listbox")).toBeNull();

    act(() => map.fire("click:settlement-points", { features: [{ properties: { id: 1 } }] }));
    expect(box).toHaveValue("Mesudiye");
    fireEvent.focus(box);
    fireEvent.click(screen.getByRole("button", { name: "Aramayı temizle" }));
    expect(box).toHaveValue("");
    expect(FakePopup.instances[0]?.remove).toHaveBeenCalled();
  });

  it("says when no settlement has the name", async () => {
    await renderView();
    fireEvent.change(screen.getByRole("combobox", { name: "Yerleşim ara" }), {
      target: { value: "zzz" },
    });
    expect(screen.getByText("Bu adla yerleşim yok")).toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("combobox", { name: "Yerleşim ara" }), { key: "ArrowDown" });
    fireEvent.keyDown(screen.getByRole("combobox", { name: "Yerleşim ara" }), { key: "Enter" });
  });

  it("selects a settlement clicked on the map and changes the cursor", async () => {
    const map = await renderView();
    act(() => map.fire("click:settlement-points", { features: [{ properties: { id: 1 } }] }));
    expect(FakePopup.instances[0]?.content?.textContent).toContain("Mesudiye");
    act(() => map.fire("click:settlement-points", { features: [] }));
    map.fire("mouseenter:settlement-points");
    expect(map.canvas.style.cursor).toBe("pointer");
    map.fire("mouseleave:settlement-points");
    expect(map.canvas.style.cursor).toBe("");
  });

  it("removes the map on unmount", async () => {
    const { unmount } = render(<ProvinceMapView map={provinceMap(settlements)} roadsUrl="/r" />);
    await waitFor(() => expect(lastMap()).toBeDefined());
    const map = lastMap();
    unmount();
    expect(map.remove).toHaveBeenCalled();
  });
});

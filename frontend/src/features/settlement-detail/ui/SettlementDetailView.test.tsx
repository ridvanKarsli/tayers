import { act, render, screen, waitFor } from "@testing-library/react";
import { fakeMaplibreModule, FakePopup, lastMap, resetFakeMaplibre } from "@/testing/fakeMaplibre";
import { mapTiles, settlementDetail } from "@/testing/fixtures";
import { SettlementDetailView } from "./SettlementDetailView";

vi.mock("maplibre-gl", () => fakeMaplibreModule);

describe("SettlementDetailView", () => {
  beforeEach(resetFakeMaplibre);

  it("shows the estimate note, facts, exits and fire history", () => {
    render(<SettlementDetailView detail={settlementDetail()} />);
    expect(screen.getByRole("heading", { level: 1, name: "Mesudiye" })).toBeInTheDocument();
    expect(screen.getByText(/Bu bir tahmindir/)).toBeInTheDocument();
    expect(screen.getByText("Çok yüksek tahliye riski · 85,3/100")).toBeInTheDocument();
    const score = screen.getByRole("region", { name: "Tahliye riski puanı" });
    expect(score).toHaveTextContent("85/100");
    expect(score).toHaveTextContent(/Çok yüksek/);
    expect(screen.getByRole("heading", { name: "Puan nereden geliyor?" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: /Bağımsız çıkış sayısı/ })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "22,5" })).toBeInTheDocument();
    expect(screen.getByText(/kritik kesittir/)).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "12,4 km" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "%90" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "%10" })).toBeInTheDocument();
    expect(screen.queryByText(/stabilize ya da toprak/)).toBeNull();
    expect(screen.queryByText(/Yanmış alan/)).toBeNull();
    expect(screen.queryByRole("note")).toBeNull(); // Konum doğrulanmış.
    expect(screen.getByText(/uydunun gördüğü yangın \(3 nokta/)).toBeInTheDocument();
    expect(screen.getByText("Son hesaplama: 21 Ekim 2026")).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/OpenStreetMap|TÜİK|FIRMS|MODIS|EFFIS|Cova|UCSB/);
    expect(screen.getByText("2021")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Muğla" })).toHaveAttribute("href", "/harita/mugla");
    expect(screen.getByRole("link", { name: /Uydu görüntüsünde aç/ })).toHaveAttribute(
      "rel",
      "noopener noreferrer",
    );
  });

  it("warns when an exit runs mostly on tracks", () => {
    const base = settlementDetail();
    render(
      <SettlementDetailView
        detail={{
          ...base,
          access: {
            ...base.access!,
            exits: [{ ...base.access!.exits[0]!, trackRatio: 0.6 }],
          },
        }}
      />,
    );
    expect(screen.getByText(/stabilize ya da toprak/)).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "%60" })).toBeInTheDocument();
  });

  it("warns when the settlement location could not be verified", () => {
    const base = settlementDetail();
    render(
      <SettlementDetailView
        detail={{ ...base, access: { ...base.access!, locationDoubt: true } }}
      />,
    );
    expect(screen.getByRole("note")).toHaveTextContent(/yeri doğrulanamadı/);
    expect(screen.getByRole("note")).toHaveTextContent(/gerçek yeri farklıysa/);
  });

  it("says when exits were counted from the nearest road", () => {
    const base = settlementDetail();
    render(
      <SettlementDetailView
        detail={{ ...base, access: { ...base.access!, roadsUnmapped: true } }}
      />,
    );
    expect(screen.getByRole("note")).toHaveTextContent(/yollar haritada çizili değil/);
  });

  it("handles a settlement without results", () => {
    render(
      <SettlementDetailView
        detail={settlementDetail({
          status: "NOT_COMPUTED",
          access: null,
          fire: null,
          nearbyFires: null,
          settlement: { ...settlementDetail().settlement, tuikCode: null },
        })}
      />,
    );
    expect(screen.getByText("Henüz hesaplanmadı")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Çıkış yolları" })).toBeNull();
    expect(screen.queryByRole("region", { name: /haritası/ })).toBeNull();
    expect(screen.queryByText(/Son hesaplama/)).toBeNull();
  });

  it("omits the critical note and exit table when not applicable", () => {
    const base = settlementDetail();
    render(
      <SettlementDetailView
        detail={{
          ...base,
          access: { ...base.access!, nodeDisjointExits: 0, exits: [] },
          fire: {
            ...base.fire!,
            riskScore: null,
            riskClass: null,
            riskBreakdown: null,
            burnedHa10y: 12.6,
          },
          nearbyFires: { type: "FeatureCollection", features: [] },
        }}
      />,
    );
    expect(screen.queryByText(/kritik kesittir/)).toBeNull();
    expect(screen.queryByRole("heading", { name: "Puan nereden geliyor?" })).toBeNull();
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.getByText("13 ha")).toBeInTheDocument();
    expect(screen.getByText("Bu dönemde yangın tespiti yok.")).toBeInTheDocument();
    expect(screen.queryByText(/Kritik kavşak/)).toBeNull();
    expect(screen.queryByText(/uydunun gördüğü yangın/)).toBeNull();
  });

  it("draws footprint, coloured exits, critical cut and fires on the map", async () => {
    const { unmount } = render(
      <SettlementDetailView detail={settlementDetail()} tiles={mapTiles()} />,
    );
    await waitFor(() => expect(lastMap()).toBeDefined());
    const map = lastMap();
    act(() => map.fire("load"));

    expect(map.options["bounds"]).toEqual([27.61, 36.71, 27.7, 36.75]);
    const exits = map.getSource("exit-1")?.data as {
      features: { properties: { color: string } }[];
    };
    expect(exits.features[0]?.properties.color).toBe("#1f6fb2");
    // Çıkış yolu açılışta çizilir: animasyon karesinde boyası güncellenir.
    await waitFor(() => expect(map.paint.get("exit-1.line-gradient")).toBeDefined());
    const fires = map.getSource("fires")?.data as { features: unknown[] };
    expect(fires.features).toHaveLength(3);
    expect(map.layers.map((layer) => layer.id)).toEqual(
      expect.arrayContaining(["critical-nodes", "fires-halo", "fires"]),
    );

    act(() =>
      map.fire("click:fires", {
        features: [
          {
            geometry: { type: "Point", coordinates: [27.6, 36.7] },
            properties: { date: "2021-08-02" },
          },
        ],
      }),
    );
    const popup = FakePopup.instances.at(-1)!;
    expect(popup.content?.textContent).toContain("Geçmiş orman yangını");
    expect(popup.content?.textContent).toContain("2 Ağustos 2021");
    expect(popup.content?.textContent).toContain("Aynı gün çevrede 2 noktada");
    expect(map.getSource("vegetation")?.data).toEqual(["/karolar/orman/{z}/{x}/{y}?v=orman-v1"]);
    expect(popup.lngLat).toEqual([27.6, 36.7]);
    act(() => map.fire("click:fires", { features: [] }));
    map.fire("mouseenter:fires");
    expect(map.canvas.style.cursor).toBe("pointer");
    map.fire("mouseleave:fires");
    expect(map.canvas.style.cursor).toBe("");
    unmount();
    expect(map.remove).toHaveBeenCalled();
  });

  it("draws empty layers when there is nothing to highlight", async () => {
    const base = settlementDetail();
    render(
      <SettlementDetailView
        detail={{
          ...base,
          access: { ...base.access!, criticalEdges: null, criticalNodes: null },
          nearbyFires: null,
        }}
      />,
    );
    await waitFor(() => expect(lastMap()).toBeDefined());
    const map = lastMap();
    act(() => map.fire("load"));
    expect((map.getSource("critical-edges")?.data as { features: unknown[] }).features).toEqual([]);
    expect((map.getSource("fires")?.data as { features: unknown[] }).features).toEqual([]);
  });
});

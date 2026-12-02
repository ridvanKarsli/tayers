import { render, screen, within } from "@testing-library/react";
import { err, ok } from "@/shared/lib/result";
import type { SystemStatus } from "../domain/systemStatus";
import { SystemStatusPanel } from "./SystemStatusPanel";

const checkedAt = new Date("2026-10-30T12:00:00Z");

const status = (overrides: Partial<SystemStatus> = {}): SystemStatus => ({
  schemaVersion: "1",
  dataLoaded: true,
  dataSources: [
    { source: "osm", downloadedAt: new Date("2026-09-01T00:00:00Z"), license: "ODbL" },
    { source: "tuik", downloadedAt: new Date("2026-02-15T09:30:00Z"), license: "Kamu verisi" },
  ],
  checkedAt,
  ...overrides,
});

describe("SystemStatusPanel", () => {
  it("shows schema version, check time in Istanbul time and each data source", () => {
    render(<SystemStatusPanel result={ok(status())} />);

    expect(screen.getByRole("heading", { name: "Sistem durumu" })).toBeInTheDocument();
    expect(screen.getByText("Bağlı")).toBeInTheDocument();
    expect(screen.getByText("1")).toBeInTheDocument();
    expect(screen.getByText(/30 Ekim 2026 15:00/)).toBeInTheDocument();

    const rows = within(screen.getByRole("table")).getAllByRole("row");
    expect(rows).toHaveLength(3);
    expect(within(rows[1]!).getByRole("rowheader")).toHaveTextContent("OpenStreetMap");
    expect(within(rows[2]!).getByRole("rowheader")).toHaveTextContent("TÜİK ADNKS");
  });

  it("explains an empty archive without rendering a table", () => {
    render(<SystemStatusPanel result={ok(status({ dataLoaded: false, dataSources: [] }))} />);

    expect(screen.getByText(/Veri arşivi boş/)).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("announces an unreachable backend as an alert, with text and not only colour", () => {
    render(<SystemStatusPanel result={err("unreachable")} />);

    expect(screen.getByRole("alert")).toHaveTextContent("Sunucuya şu an ulaşılamıyor");
    expect(screen.getByText("Bağlantı yok")).toBeInTheDocument();
  });
});

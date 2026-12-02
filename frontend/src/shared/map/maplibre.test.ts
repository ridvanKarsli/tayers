import { fakeMaplibreModule } from "@/testing/fakeMaplibre";
import { followContainerSize, loadMaplibre, MAPLIBRE_WORKER_URL } from "./maplibre";

vi.mock("maplibre-gl", () => fakeMaplibreModule);

describe("loadMaplibre", () => {
  it("points the library at the self-hosted worker once", async () => {
    const first = await loadMaplibre();
    const second = await loadMaplibre();
    expect(second).toBe(first);
    expect(fakeMaplibreModule.setWorkerUrl).toHaveBeenCalledTimes(1);
    expect(fakeMaplibreModule.setWorkerUrl).toHaveBeenCalledWith(`${MAPLIBRE_WORKER_URL}?v=test`);
  });
});

describe("followContainerSize", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("resizes the map when the container changes and stops on cleanup", () => {
    let notify = (): void => undefined;
    const disconnect = vi.fn();
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(callback: () => void) {
          notify = callback;
        }
        observe = vi.fn();
        disconnect = disconnect;
      },
    );
    const map = { resize: vi.fn() };
    const stop = followContainerSize(document.createElement("div"), map);
    notify();
    expect(map.resize).toHaveBeenCalledTimes(1);
    stop();
    expect(disconnect).toHaveBeenCalled();
  });

  it("does nothing where ResizeObserver is missing", () => {
    vi.stubGlobal("ResizeObserver", undefined);
    expect(() =>
      followContainerSize(document.createElement("div"), { resize: vi.fn() })(),
    ).not.toThrow();
  });
});

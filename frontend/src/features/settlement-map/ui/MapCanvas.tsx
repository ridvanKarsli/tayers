"use client";

import type {
  GeoJSONSource,
  Map as MapLibreMap,
  PaddingOptions,
  Popup as MapLibrePopup,
} from "maplibre-gl";
import { useEffect, useRef, useState } from "react";
import { followContainerSize, loadMaplibre, prefersReducedMotion } from "@/shared/map/maplibre";
import { baseStyle, MAP_ATTRIBUTION } from "@/shared/map/baseStyle";
import { boundsOf } from "@/shared/map/geometry";
import {
  layerOpacities,
  layerOpacity,
  outsideMask,
  presentLayers,
  tileSource,
  type LayerKind,
  type MapTiles,
} from "@/shared/map/layers";
import type { Bounds, DistrictArea, SettlementPoint } from "../domain/provinceMap";
import {
  districtFeatures,
  LIGHT_PALETTE,
  provinceLayers,
  ROAD_LAYERS,
  SETTLEMENT_LAYER,
  settlementFeatures,
  SOURCES,
  type MapPalette,
} from "./mapLayers";
import { popupContent } from "./popupContent";
import styles from "./ProvinceMapView.module.css";

/** Seçilen yerleşimin köy ölçeğinde görüneceği yakınlık. */
const SELECTED_ZOOM = 12;

/**
 * ProvinceMapView.module.css ile aynı ölçüler: geniş ekranda panel haritanın solunda durur
 * (1rem boşluk + 22rem panel); harita il sınırını panelin sağındaki alana sığdırır.
 */
const PANEL_BREAKPOINT_PX = 832;
const PANEL_SPACE_PX = 16 + 352 + 24;

export interface MapCanvasProps {
  readonly provinceSlug: string;
  readonly bounds: Bounds;
  readonly districts: readonly DistrictArea[];
  readonly selectedDistrict: string | null;
  readonly points: readonly SettlementPoint[];
  readonly roadsUrl: string;
  /** Türkiye geneli karo kümeleri (orman, kabartma); üretilmemiş olan `null`. */
  readonly tiles: MapTiles;
  /** Görünen karo katmanları; listede olmayan sönük (saydamlık 0). */
  readonly visibleLayers: ReadonlySet<LayerKind>;
  readonly showRoads: boolean;
  readonly selected: SettlementPoint | null;
  readonly onSelect: (id: number | null) => void;
}

function padding(element: HTMLElement): PaddingOptions {
  const wide = element.clientWidth >= PANEL_BREAKPOINT_PX;
  return { top: 24, right: 56, bottom: 40, left: wide ? PANEL_SPACE_PX : 24 };
}

/** Harita renkleri sayfanın belirteçlerinden okunur: açık ve koyu temada aynı ton ailesi. */
function readPalette(element: HTMLElement): { background: string; palette: MapPalette } {
  const style = getComputedStyle(element);
  const token = (name: string, fallback: string): string =>
    style.getPropertyValue(name).trim() || fallback;
  return {
    background: token("--map-bg", "#e7ece8"),
    palette: {
      land: token("--map-land", LIGHT_PALETTE.land),
      landSelected: token("--map-land-selected", LIGHT_PALETTE.landSelected),
      outside: token("--map-bg", LIGHT_PALETTE.outside),
      districtLine: token("--map-line", LIGHT_PALETTE.districtLine),
      districtLineSelected: token("--map-line-selected", LIGHT_PALETTE.districtLineSelected),
      road: token("--map-road", LIGHT_PALETTE.road),
      pointStroke: token("--map-point-stroke", LIGHT_PALETTE.pointStroke),
      selectedStroke: token("--map-selected-stroke", LIGHT_PALETTE.selectedStroke),
    },
  };
}

/**
 * MapLibre haritası. Kütüphane yalnızca tarayıcıda, dinamik olarak yüklenir (sunucu tarafı
 * oluşturmada `window` yoktur). Veri değişince yalnızca kaynaklar güncellenir; harita yeniden
 * kurulmaz. Katmanlar açılıp kapanırken saydamlıkları değişir (GPU geçişi; yeniden çizim yok).
 */
export function MapCanvas(props: MapCanvasProps) {
  const { provinceSlug, bounds, districts, selectedDistrict, points, roadsUrl, selected } = props;
  const { tiles, visibleLayers, showRoads } = props;
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const popupRef = useRef<MapLibrePopup | null>(null);
  const onSelect = useRef(props.onSelect);
  const motion = useRef(true);
  const opacities = useRef<Readonly<Record<LayerKind, number>>>({ vegetation: 0.7, relief: 0.6 });
  const [ready, setReady] = useState(false);

  useEffect(() => {
    onSelect.current = props.onSelect;
  }, [props.onSelect]);

  useEffect(() => {
    let cancelled = false;
    let unobserve = (): void => undefined;
    void loadMaplibre().then((maplibre) => {
      if (cancelled || !container.current) {
        return;
      }
      motion.current = !prefersReducedMotion();
      const { background, palette } = readPalette(container.current);
      opacities.current = layerOpacities(container.current);
      const map = new maplibre.Map({
        container: container.current,
        style: baseStyle(background),
        bounds: [bounds.west, bounds.south, bounds.east, bounds.north],
        fitBoundsOptions: { padding: padding(container.current) },
        attributionControl: false,
        dragRotate: false,
      });
      map.touchZoomRotate.disableRotation();
      map.addControl(new maplibre.NavigationControl({ showCompass: false }), "top-right");
      map.addControl(new maplibre.ScaleControl({ unit: "metric" }), "bottom-right");
      map.addControl(
        new maplibre.AttributionControl({ compact: true, customAttribution: MAP_ATTRIBUTION }),
        "bottom-right",
      );
      popupRef.current = new maplibre.Popup({ closeButton: true, maxWidth: "280px", offset: 10 });
      popupRef.current.on("close", () => onSelect.current(null));
      map.on("load", () => {
        map.addSource(SOURCES.districts, { type: "geojson", data: districtFeatures([], null) });
        const kinds = presentLayers(tiles);
        for (const kind of kinds) {
          const set = tiles[kind];
          if (set) {
            map.addSource(kind, tileSource(set));
          }
        }
        map.addSource(SOURCES.outside, { type: "geojson", data: outsideMask([]) });
        map.addSource(SOURCES.roads, { type: "geojson", data: roadsUrl });
        map.addSource(SOURCES.settlements, {
          type: "geojson",
          data: settlementFeatures([], null),
        });
        const layers = provinceLayers({
          palette,
          tiles: kinds,
          opacities: opacities.current,
          animate: motion.current,
        });
        for (const layer of layers) {
          map.addLayer(layer);
        }
        setReady(true);
      });
      map.on("click", SETTLEMENT_LAYER, (event) => {
        const id = event.features?.[0]?.properties?.["id"];
        if (typeof id === "number") {
          onSelect.current(id);
        }
      });
      map.on("mouseenter", SETTLEMENT_LAYER, () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", SETTLEMENT_LAYER, () => {
        map.getCanvas().style.cursor = "";
      });
      unobserve = followContainerSize(container.current, map);
      mapRef.current = map;
    });
    return () => {
      cancelled = true;
      unobserve();
      popupRef.current?.remove();
      mapRef.current?.remove();
      mapRef.current = null;
    };
    // Harita bir kez kurulur; sonraki değişiklikler aşağıdaki efektlerle kaynaklara yazılır.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) {
      return;
    }
    source(map, SOURCES.settlements)?.setData(settlementFeatures(points, selected?.id ?? null));
    // Noktalar ilk veriyle bir kez belirir (katmandaki geçiş süresiyle).
    map.setPaintProperty(SETTLEMENT_LAYER, "circle-opacity", 0.95);
    map.setPaintProperty(SETTLEMENT_LAYER, "circle-stroke-opacity", 1);
  }, [ready, points, selected]);

  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) {
      return;
    }
    for (const kind of presentLayers(tiles)) {
      const shown = visibleLayers.has(kind);
      map.setPaintProperty(
        kind,
        "raster-opacity",
        shown ? layerOpacity(kind, opacities.current[kind]) : 0,
      );
    }
    for (const [layer, strength] of ROAD_LAYERS) {
      map.setPaintProperty(layer, "line-opacity", showRoads ? strength : 0);
    }
  }, [ready, tiles, visibleLayers, showRoads]);

  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) {
      return;
    }
    source(map, SOURCES.districts)?.setData(districtFeatures(districts, selectedDistrict));
    source(map, SOURCES.outside)?.setData(outsideMask(districts.map((d) => d.boundary)));
    const area = districts.find((d) => d.slug === selectedDistrict);
    const box = area ? boundsOf([area.boundary]) : null;
    map.fitBounds(box ?? [bounds.west, bounds.south, bounds.east, bounds.north], {
      padding: padding(map.getContainer()),
      duration: motion.current ? 600 : 0,
    });
  }, [ready, districts, selectedDistrict, bounds]);

  useEffect(() => {
    const map = mapRef.current;
    const popup = popupRef.current;
    if (!ready || !map || !popup) {
      return;
    }
    if (!selected) {
      popup.remove();
      return;
    }
    popup
      .setLngLat([selected.lon, selected.lat])
      .setDOMContent(popupContent(selected, provinceSlug))
      .addTo(map);
    // Seçilen yerleşime yaklaşılır; kullanıcı zaten yakındaysa yakınlık korunur.
    map.easeTo({
      center: [selected.lon, selected.lat],
      zoom: Math.max(map.getZoom(), SELECTED_ZOOM),
      duration: motion.current ? 700 : 0,
    });
  }, [ready, selected, provinceSlug]);

  return (
    <div
      ref={container}
      className={styles.canvas}
      role="region"
      aria-label="Yerleşimlerin risk haritası"
    />
  );
}

function source(map: MapLibreMap, id: string): GeoJSONSource | undefined {
  return map.getSource<GeoJSONSource>(id);
}

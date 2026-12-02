"use client";

import type { GeoJSONSource, Map as MapLibreMap } from "maplibre-gl";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { followContainerSize, loadMaplibre } from "@/shared/map/maplibre";
import { baseStyle } from "@/shared/map/baseStyle";
import type { OverviewMetric, ProvinceOverview } from "../domain/overview";
import {
  OVERVIEW_SOURCE,
  overviewLayers,
  PROVINCE_FILL_LAYER,
  provinceFeatures,
} from "./overviewLayers";
import styles from "./TurkeyOverview.module.css";

/** Masaüstünde panel haritanın solunu örter; Türkiye panelin sağına sığdırılır. */
// TurkeyOverview.module.css ile aynı ölçüler: panel 72rem'lik sayfa sütununun soluna oturur.
const PANEL_BREAKPOINT_PX = 832;
const PAGE_COLUMN_PX = 1152;
const GUTTER_PX = 24;
const PANEL_WIDTH_PX = 416;

function fitPadding(element: HTMLElement): {
  top: number;
  right: number;
  bottom: number;
  left: number;
} {
  const width = element.clientWidth;
  if (width < PANEL_BREAKPOINT_PX) {
    return { top: 16, right: 16, bottom: 44, left: 16 };
  }
  const panelLeft = Math.max(GUTTER_PX, (width - PAGE_COLUMN_PX) / 2 + GUTTER_PX);
  return { top: 32, right: 32, bottom: 56, left: panelLeft + PANEL_WIDTH_PX + GUTTER_PX };
}

/** Harita renkleri sayfanın belirteçlerinden okunur: açık ve koyu temada aynı ton ailesi. */
function mapPalette(element: HTMLElement): { background: string; outline: string } {
  const style = getComputedStyle(element);
  return {
    background: style.getPropertyValue("--surface-sunken").trim() || "#e7ece8",
    outline: style.getPropertyValue("--surface").trim() || "#ffffff",
  };
}

/** Türkiye'nin kutusu (batı, güney, doğu, kuzey). */
const TURKEY: [number, number, number, number] = [25.6, 35.8, 44.9, 42.2];

export interface OverviewMapProps {
  readonly provinces: readonly ProvinceOverview[];
  readonly metric: OverviewMetric;
  readonly onHover: (slug: string | null) => void;
}

/**
 * İllerin seçilen ölçüye göre boyandığı harita. İle tıklamak il haritasını açar. Klavyeyle
 * kullananlar için aynı bağlantılar sayfadaki il listesinde de vardır.
 */
export function OverviewMap({ provinces, metric, onHover }: OverviewMapProps) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const router = useRouter();
  const latest = useRef({ provinces, onHover, router });
  const [ready, setReady] = useState(false);

  useEffect(() => {
    latest.current = { provinces, onHover, router };
  }, [provinces, onHover, router]);

  useEffect(() => {
    let cancelled = false;
    let unobserve = (): void => undefined;
    let hovered: number | null = null;
    void loadMaplibre().then((maplibre) => {
      if (cancelled || !container.current) {
        return;
      }
      const palette = mapPalette(container.current);
      const map = new maplibre.Map({
        container: container.current,
        style: baseStyle(palette.background),
        bounds: TURKEY,
        fitBoundsOptions: { padding: fitPadding(container.current) },
        attributionControl: false,
        dragRotate: false,
        renderWorldCopies: false,
      });
      map.touchZoomRotate.disableRotation();
      // Kap ilk çizimde henüz boyutlanmamış olabilir; boyut değişince Türkiye yeniden sığdırılır.
      const fit = (): void => {
        map.fitBounds(TURKEY, { padding: fitPadding(map.getContainer()), animate: false });
      };
      map.on("resize", fit);
      map.on("load", () => {
        fit();
        map.addSource(OVERVIEW_SOURCE, { type: "geojson", data: provinceFeatures([], metric) });
        for (const layer of overviewLayers(palette.outline)) {
          map.addLayer(layer);
        }
        setReady(true);
      });
      const setHover = (id: number | null): void => {
        if (hovered !== null) {
          map.setFeatureState({ source: OVERVIEW_SOURCE, id: hovered }, { hover: false });
        }
        hovered = id;
        if (id !== null) {
          map.setFeatureState({ source: OVERVIEW_SOURCE, id }, { hover: true });
        }
        const province = id === null ? undefined : latest.current.provinces[id];
        latest.current.onHover(province?.slug ?? null);
        map.getCanvas().style.cursor = id === null ? "" : "pointer";
      };
      map.on("mousemove", PROVINCE_FILL_LAYER, (event) => {
        const id = event.features?.[0]?.id;
        setHover(typeof id === "number" ? id : null);
      });
      map.on("mouseleave", PROVINCE_FILL_LAYER, () => setHover(null));
      map.on("click", PROVINCE_FILL_LAYER, (event) => {
        const slug = event.features?.[0]?.properties?.["slug"];
        if (typeof slug === "string") {
          latest.current.router.push(`/harita/${slug}`);
        }
      });
      unobserve = followContainerSize(container.current, map);
      mapRef.current = map;
    });
    return () => {
      cancelled = true;
      unobserve();
      mapRef.current?.remove();
      mapRef.current = null;
    };
    // Harita bir kez kurulur; ölçü ve veri aşağıdaki efektle kaynağa yazılır.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) {
      return;
    }
    map.getSource<GeoJSONSource>(OVERVIEW_SOURCE)?.setData(provinceFeatures(provinces, metric));
  }, [ready, provinces, metric]);

  return (
    <div
      ref={container}
      className={styles.canvas}
      role="region"
      aria-label="İllerin özet haritası"
    />
  );
}

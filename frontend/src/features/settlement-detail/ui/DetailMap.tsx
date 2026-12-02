"use client";

import type { FeatureCollection, Geometry } from "geojson";
import type { ExpressionSpecification } from "maplibre-gl";
import { useEffect, useRef } from "react";
import { followContainerSize, loadMaplibre, prefersReducedMotion } from "@/shared/map/maplibre";
import { baseStyle, MAP_ATTRIBUTION } from "@/shared/map/baseStyle";
import { boundsOf } from "@/shared/map/geometry";
import type { SettlementDetail } from "../domain/settlementDetail";
import {
  layerOpacities,
  NO_TILES,
  presentLayers,
  tileLayerSpec,
  tileSource,
  type MapTiles,
} from "@/shared/map/layers";
import { exitColor, FIRE_COLOR } from "./detailText";
import { distanceM, firePopupContent } from "./firePopup";
import styles from "./SettlementDetailView.module.css";

export interface DetailMapProps {
  readonly detail: SettlementDetail;
  /** Türkiye geneli karo kümeleri (orman, kabartma). */
  readonly tiles?: MapTiles;
}

const FIRE_LAYER = "fires";

const EMPTY: FeatureCollection = { type: "FeatureCollection", features: [] };

/** Çıkış yolları açılışta yerleşimden dışarı doğru bir kez çizilir. */
const DRAW_MS = 1400;

/** Yolun baştan `progress` oranına kadar olan kısmı görünür (0–1). */
function drawnUpTo(color: string, progress: number): ExpressionSpecification {
  return ["step", ["line-progress"], color, Math.max(progress, 0.0001), "rgba(0, 0, 0, 0)"];
}

const easeOut = (t: number): number => 1 - (1 - t) ** 3;

function collection(
  geometries: readonly (Geometry | null)[],
  properties: object[] = [],
): FeatureCollection {
  return {
    type: "FeatureCollection",
    features: geometries.flatMap((geometry, index) =>
      geometry ? [{ type: "Feature", geometry, properties: properties[index] ?? {} }] : [],
    ),
  };
}

/**
 * Yerleşimin haritası: alanı, her çıkış yolu ayrı renkte, kritik kesit ve geçmiş yangınlar.
 * Çıkış yolları açılışta yerleşimden güvenli bölgeye doğru bir kez çizilir (hareket azaltılmışsa
 * hemen tam görünür).
 */
export function DetailMap({ detail, tiles = NO_TILES }: DetailMapProps) {
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    let remove: (() => void) | null = null;
    let frame = 0;
    const { settlement, access } = detail;
    const exits = access?.exits ?? [];
    const point: Geometry = { type: "Point", coordinates: [settlement.lon, settlement.lat] };
    const box =
      boundsOf([settlement.footprint, ...exits.map((exit) => exit.geometry), point]) ?? null;

    void loadMaplibre().then((maplibre) => {
      if (cancelled || !container.current || !box) {
        return;
      }
      const map = new maplibre.Map({
        container: container.current,
        style: baseStyle(
          getComputedStyle(container.current).getPropertyValue("--map-land").trim() || undefined,
        ),
        bounds: box,
        fitBoundsOptions: { padding: 40, maxZoom: 14 },
        attributionControl: false,
      });
      map.addControl(new maplibre.NavigationControl({ showCompass: false }), "top-right");
      map.addControl(new maplibre.ScaleControl({ unit: "metric" }), "bottom-left");
      map.addControl(
        new maplibre.AttributionControl({ compact: true, customAttribution: MAP_ATTRIBUTION }),
      );
      const opacities = layerOpacities(container.current);
      map.on("load", () => {
        // Altlık: arazi kabartması ve orman/maki karoları (il haritasıyla aynı kümeler).
        for (const kind of presentLayers(tiles)) {
          const set = tiles[kind];
          if (set) {
            map.addSource(kind, tileSource(set));
            map.addLayer(tileLayerSpec(kind, opacities[kind], 0));
          }
        }
        map.addSource("footprint", { type: "geojson", data: collection([settlement.footprint]) });
        // Her çıkış ayrı kaynak: çizim animasyonu yolun uzunluk oranını (line-progress) kullanır.
        for (const exit of exits) {
          map.addSource(`exit-${exit.number}`, {
            type: "geojson",
            lineMetrics: true,
            data: collection([exit.geometry], [{ color: exitColor(exit.number) }]),
          });
        }
        map.addSource("critical-edges", {
          type: "geojson",
          data: collection([access?.criticalEdges ?? null]),
        });
        map.addSource("critical-nodes", {
          type: "geojson",
          data: collection([access?.criticalNodes ?? null]),
        });
        map.addSource("fires", { type: "geojson", data: detail.nearbyFires ?? EMPTY });
        map.addSource("settlement", { type: "geojson", data: collection([point]) });
        map.addLayer({
          id: "footprint",
          type: "fill",
          source: "footprint",
          paint: { "fill-color": "#2f5d50", "fill-opacity": 0.18 },
        });
        map.addLayer({
          id: "footprint-line",
          type: "line",
          source: "footprint",
          paint: { "line-color": "#2f5d50", "line-width": 1.2 },
        });
        const animate = !prefersReducedMotion();
        for (const exit of exits) {
          map.addLayer({
            id: `exit-${exit.number}`,
            type: "line",
            source: `exit-${exit.number}`,
            layout: { "line-cap": "round", "line-join": "round" },
            paint: {
              "line-width": 4,
              "line-opacity": 0.9,
              "line-gradient": drawnUpTo(exitColor(exit.number), animate ? 0 : 1),
            },
          });
        }
        map.addLayer({
          id: "critical-edges",
          type: "line",
          source: "critical-edges",
          paint: { "line-color": "#c0151b", "line-width": 7, "line-opacity": 0.45 },
        });
        // Geçmiş yangınlar: geniş, yarı saydam bir hale ve üstünde belirgin bir çekirdek.
        map.addLayer({
          id: "fires-halo",
          type: "circle",
          source: "fires",
          paint: {
            "circle-color": FIRE_COLOR,
            "circle-opacity": 0.22,
            "circle-blur": 0.5,
            "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 9, 15, 22],
          },
        });
        map.addLayer({
          id: FIRE_LAYER,
          type: "circle",
          source: "fires",
          paint: {
            "circle-color": FIRE_COLOR,
            "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 4.5, 15, 8],
            "circle-stroke-color": "#ffffff",
            "circle-stroke-width": 1.5,
          },
        });
        map.addLayer({
          id: "critical-nodes",
          type: "circle",
          source: "critical-nodes",
          paint: {
            "circle-color": "#ffffff",
            "circle-radius": 6,
            "circle-stroke-color": "#c0151b",
            "circle-stroke-width": 3,
          },
        });
        map.addLayer({
          id: "settlement",
          type: "circle",
          source: "settlement",
          paint: {
            "circle-color": "#111111",
            "circle-radius": 5,
            "circle-stroke-color": "#ffffff",
            "circle-stroke-width": 2,
          },
        });
        if (animate && exits.length > 0) {
          // Tek seferlik çizim: yalnızca çıkış katmanlarının boyası değişir, harita yeniden
          // kurulmaz; ~1,4 sn sonra durur.
          const start = performance.now();
          const step = (now: number): void => {
            const progress = easeOut(Math.min(1, (now - start) / DRAW_MS));
            for (const exit of exits) {
              map.setPaintProperty(
                `exit-${exit.number}`,
                "line-gradient",
                drawnUpTo(exitColor(exit.number), progress),
              );
            }
            if (progress < 1) {
              frame = requestAnimationFrame(step);
            }
          };
          frame = requestAnimationFrame(step);
        }
      });
      const unobserve = followContainerSize(container.current, map);
      const popup = new maplibre.Popup({ closeButton: true, offset: 10, maxWidth: "260px" });
      const fireDates = (detail.nearbyFires?.features ?? []).map((f) => f.properties.date);
      map.on("click", FIRE_LAYER, (event) => {
        const feature = event.features?.[0];
        const date = feature?.properties?.["date"];
        if (feature?.geometry.type === "Point" && typeof date === "string") {
          const [lon = 0, lat = 0] = feature.geometry.coordinates;
          const spot = {
            date,
            distanceM: distanceM([lon, lat], [settlement.lon, settlement.lat]),
            sameDay: fireDates.filter((day) => day === date).length,
          };
          popup.setLngLat([lon, lat]).setDOMContent(firePopupContent(spot)).addTo(map);
        }
      });
      map.on("mouseenter", FIRE_LAYER, () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", FIRE_LAYER, () => {
        map.getCanvas().style.cursor = "";
      });
      remove = () => {
        cancelAnimationFrame(frame);
        popup.remove();
        unobserve();
        map.remove();
      };
    });
    return () => {
      cancelled = true;
      remove?.();
    };
  }, [detail, tiles]);

  return (
    <div
      ref={container}
      className={styles.map}
      role="region"
      aria-label={`${detail.settlement.name} çıkış yolları haritası`}
    />
  );
}

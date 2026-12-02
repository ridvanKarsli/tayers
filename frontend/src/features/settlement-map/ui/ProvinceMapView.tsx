"use client";

import Link from "next/link";
import { useCallback, useMemo, useState } from "react";
import { EXIT_BUCKETS, RISK_GROUPS } from "@/shared/assessment/assessment";
import { NO_TILES, type LayerKind, type MapTiles } from "@/shared/map/layers";
import { matchesFilter, type MapFilter, type ProvinceMap } from "../domain/provinceMap";
import { FilterPanel } from "./FilterPanel";
import { MapCanvas } from "./MapCanvas";
import { SearchBox } from "./SearchBox";
import styles from "./ProvinceMapView.module.css";

export interface ProvinceMapViewProps {
  readonly map: ProvinceMap;
  /** Ana yol katmanının (GeoJSON) adresi; tarayıcı bu adresten okur. */
  readonly roadsUrl: string;
  /** Türkiye geneli karo kümeleri (orman, kabartma); üretilmemişse katman gösterilmez. */
  readonly tiles?: MapTiles;
}

const ALL: MapFilter = {
  districtSlug: null,
  riskGroups: new Set(RISK_GROUPS),
  exitBuckets: new Set(EXIT_BUCKETS),
};

function isFiltered(filter: MapFilter): boolean {
  return (
    filter.districtSlug !== null ||
    filter.riskGroups.size !== RISK_GROUPS.length ||
    filter.exitBuckets.size !== EXIT_BUCKETS.length
  );
}

/** İl haritası sayfası: tam genişlik harita, solda arama, süzgeçler ve katmanlar. */
export function ProvinceMapView({ map, roadsUrl, tiles = NO_TILES }: ProvinceMapViewProps) {
  const [filter, setFilter] = useState<MapFilter>(ALL);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [visibleLayers, setVisibleLayers] = useState<ReadonlySet<LayerKind>>(
    () => new Set<LayerKind>(["vegetation", "relief"]),
  );
  const [showRoads, setShowRoads] = useState(true);

  const visible = useMemo(
    () => map.settlements.filter((point) => matchesFilter(point, filter)),
    [map.settlements, filter],
  );
  const selected = useMemo(
    () => map.settlements.find((point) => point.id === selectedId) ?? null,
    [map.settlements, selectedId],
  );
  const toggleLayer = (kind: LayerKind): void =>
    setVisibleLayers((shown) => {
      const next = new Set(shown);
      if (!next.delete(kind)) {
        next.add(kind);
      }
      return next;
    });
  const has = (kind: LayerKind): boolean => tiles[kind] !== null;
  const select = useCallback((id: number | null) => setSelectedId(id), []);

  return (
    <div className={styles.layout}>
      <MapCanvas
        provinceSlug={map.province.slug}
        bounds={map.province.bounds}
        districts={map.districts}
        selectedDistrict={filter.districtSlug}
        points={visible}
        roadsUrl={roadsUrl}
        tiles={tiles}
        visibleLayers={visibleLayers}
        showRoads={showRoads}
        selected={selected}
        onSelect={select}
      />
      <aside className={styles.panel} aria-label="Arama, süzgeçler ve katmanlar">
        <header className={styles.head}>
          <Link href="/" className={styles.back}>
            <svg aria-hidden="true" viewBox="0 0 16 16" width="14" height="14">
              <path d="M10 3 5 8l5 5" fill="none" stroke="currentColor" strokeWidth="1.8" />
            </svg>
            Türkiye haritası
          </Link>
          <h1 className={styles.title}>{map.province.name}</h1>
          <p className={styles.summary}>
            {visible.length} / {map.settlements.length} yerleşim gösteriliyor
          </p>
        </header>

        <SearchBox
          settlements={map.settlements}
          selected={selected}
          onPick={(point) => select(point?.id ?? null)}
        />
        <FilterPanel
          districts={map.districts}
          settlements={map.settlements}
          filter={filter}
          onChange={setFilter}
        />
        {isFiltered(filter) ? (
          <button type="button" className={styles.reset} onClick={() => setFilter(ALL)}>
            Süzgeçleri temizle
          </button>
        ) : null}

        <fieldset className={styles.group}>
          <legend>Haritada</legend>
          {has("vegetation") ? (
            <label className={styles.switch}>
              <input
                type="checkbox"
                checked={visibleLayers.has("vegetation")}
                onChange={() => toggleLayer("vegetation")}
              />
              <span aria-hidden="true" className={styles.vegetationKey} />
              <span>Orman ve maki</span>
            </label>
          ) : null}
          {has("relief") ? (
            <label className={styles.switch}>
              <input
                type="checkbox"
                checked={visibleLayers.has("relief")}
                onChange={() => toggleLayer("relief")}
              />
              <span aria-hidden="true" className={styles.reliefKey} />
              <span>Dağlar ve ovalar</span>
            </label>
          ) : null}
          <label className={styles.switch}>
            <input
              type="checkbox"
              checked={showRoads}
              onChange={() => setShowRoads((shown) => !shown)}
            />
            <span aria-hidden="true" className={styles.roadKey} />
            <span>Ana yollar</span>
          </label>
        </fieldset>

        <p className={styles.note}>
          Nokta büyüklüğü nüfusu, rengi yangın anındaki tahliye riskini gösterir.
          {has("vegetation")
            ? " Yeşil alanlar yangına yatkın orman ve makidir; koyulaştıkça sıklaşır."
            : null}
          {has("relief")
            ? " Gölgeler dağları ve vadileri, düz kalan yerler ovaları gösterir."
            : null}{" "}
          Bu bir tahmindir; afet anında AFAD ve 112&apos;nin talimatları önceliklidir.
        </p>
      </aside>
    </div>
  );
}

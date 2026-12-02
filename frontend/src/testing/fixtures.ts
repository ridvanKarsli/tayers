import type { MapTiles } from "@/shared/map/tileTypes";
import type { SettlementDetail } from "@/features/settlement-detail";
import type { ProvinceMap, SettlementPoint } from "@/features/settlement-map";

/** Testlerde ortak kullanılan örnek veriler (Muğla'dan kısaltılmış). */

export function point(overrides: Partial<SettlementPoint> = {}): SettlementPoint {
  return {
    id: 1,
    name: "Mesudiye",
    slug: "mesudiye",
    districtName: "Datça",
    districtSlug: "datca",
    lon: 27.62,
    lat: 36.72,
    population: 512,
    nodeDisjointExits: 1,
    riskScore: 82.96,
    riskClass: "Çok yüksek",
    status: "SCORED",
    ...overrides,
  };
}

export function provinceMap(settlements: readonly SettlementPoint[] = [point()]): ProvinceMap {
  return {
    province: {
      name: "Muğla",
      slug: "mugla",
      settlementCount: settlements.length,
      bounds: { west: 27.2, south: 36.3, east: 29.7, north: 37.6 },
    },
    districts: [
      {
        name: "Datça",
        slug: "datca",
        boundary: {
          type: "Polygon",
          coordinates: [
            [
              [27.3, 36.6],
              [27.9, 36.6],
              [27.9, 36.8],
              [27.3, 36.6],
            ],
          ],
        },
      },
      {
        name: "Bodrum",
        slug: "bodrum",
        boundary: {
          type: "Polygon",
          coordinates: [
            [
              [27.2, 37.0],
              [27.6, 37.0],
              [27.6, 37.2],
              [27.2, 37.0],
            ],
          ],
        },
      },
    ],
    settlements,
  };
}

export function settlementDetail(overrides: Partial<SettlementDetail> = {}): SettlementDetail {
  return {
    settlement: {
      id: 1,
      name: "Mesudiye",
      slug: "mesudiye",
      provinceName: "Muğla",
      provinceSlug: "mugla",
      districtName: "Datça",
      districtSlug: "datca",
      tuikCode: "60140",
      matchStatus: "matched",
      rural: true,
      population: 512,
      households: 190,
      buildings: 240,
      lon: 27.62,
      lat: 36.72,
      footprint: {
        type: "Polygon",
        coordinates: [
          [
            [27.61, 36.71],
            [27.63, 36.71],
            [27.63, 36.73],
            [27.61, 36.71],
          ],
        ],
      },
    },
    status: "SCORED",
    access: {
      safeZoneStatus: "found",
      edgeDisjointExits: 1,
      nodeDisjointExits: 1,
      worstSingleClosureExits: 0,
      bottleneckCapacityVph: 900,
      householdsPerExit: 190,
      popPerLane: 256,
      covaRequiredExits: 2,
      covaDeficit: true,
      ucsbStyleExits: 2,
      exits: [
        {
          number: 1,
          lengthM: 12_400,
          forestRatio: 0.9,
          trackRatio: 0.1,
          geometry: {
            type: "LineString",
            coordinates: [
              [27.62, 36.72],
              [27.7, 36.75],
            ],
          },
        },
      ],
      criticalNodes: { type: "MultiPoint", coordinates: [[27.65, 36.73]] },
      criticalEdges: {
        type: "MultiLineString",
        coordinates: [
          [
            [27.64, 36.72],
            [27.66, 36.74],
          ],
        ],
      },
      computedAt: new Date("2026-10-20T10:00:00Z"),
      dataVersion: "osm-2026-10-15",
      locationDoubt: false,
      roadsUnmapped: false,
    },
    fire: {
      forestRatio1km: 0.62,
      forestNearEdge: true,
      forestContact: true,
      exitForestRatio: 0.9,
      forestExits: 1,
      nonForestExits: 0,
      popPerCapacity: 0.57,
      fires10yCount: 3,
      fires10yDensity: 0.04,
      burnedHa10y: null,
      historyStart: "2016-10-01",
      historyCutoff: "2026-09-30",
      riskScore: 85.28,
      riskClass: "Çok yüksek",
      riskBreakdown: {
        exits: 45,
        exitForest: 22.5,
        capacity: 10,
        surroundings: 4.45,
        history: 3.33,
      },
      computedAt: new Date("2026-10-21T10:00:00Z"),
      dataVersion: "worldcover-2021",
    },
    nearbyFires: {
      type: "FeatureCollection",
      features: [fireFeature("2021-08-02"), fireFeature("2021-08-02"), fireFeature("2019-07-10")],
    },
    ...overrides,
  };
}

function fireFeature(date: string) {
  return {
    type: "Feature" as const,
    geometry: { type: "Point" as const, coordinates: [27.6, 36.7] },
    properties: { date, source: "firms", product: "MODIS_SP" },
  };
}

/** Türkiye geneli karo kümeleri (D-104). */
export function mapTiles(): MapTiles {
  const set = (name: string, maxZoom: number) => ({
    name,
    version: `${name}-v1`,
    minZoom: 6,
    maxZoom,
    bounds: [25.6, 35.8, 44.9, 42.2] as const,
  });
  return { vegetation: set("orman", 13), relief: set("arazi", 12) };
}

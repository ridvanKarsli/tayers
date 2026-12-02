-- Uçtan uca API testi için küçük bir Muğla örneği: Datça'da sonuçları olan "Mesudiye" ve
-- sonucu olmayan "Yaka". Analiz motorunun yazdığı tabloların gerçek kısıtlarıyla yüklenir.
INSERT INTO admin_areas (level, name, parent_id, geom)
VALUES ('province', 'Muğla', NULL, ST_Multi(ST_MakeEnvelope(27.0, 36.5, 28.5, 37.5, 4326)));

INSERT INTO admin_areas (level, name, parent_id, geom)
SELECT 'district', 'Datça', id, ST_Multi(ST_MakeEnvelope(27.3, 36.6, 27.9, 36.9, 4326))
  FROM admin_areas WHERE level = 'province' AND name = 'Muğla';

INSERT INTO settlements (name, province_id, district_id, osm_id, tuik_code, tuik_kind, match_status,
                         is_rural, point, footprint, pop_registered, households_est, buildings_count)
SELECT v.name, p.id, d.id, v.osm_id, v.tuik_code, 'mahalle', 'exact', TRUE,
       ST_SetSRID(ST_MakePoint(v.lon, v.lat), 4326),
       ST_Multi(ST_Buffer(ST_SetSRID(ST_MakePoint(v.lon, v.lat), 4326), 0.003)),
       v.population, v.households, 10
  FROM admin_areas p
  JOIN admin_areas d ON d.parent_id = p.id AND d.name = 'Datça'
 CROSS JOIN (VALUES ('Mesudiye', 1001::bigint, '176305', 27.57, 36.70, 991, 367),
                    ('Yaka', 1002::bigint, '176307', 27.75, 36.75, 120, 45))
       AS v(name, osm_id, tuik_code, lon, lat, population, households)
 WHERE p.level = 'province' AND p.name = 'Muğla';

INSERT INTO road_nodes (province_id, id, geom, is_safe_zone, safe_zone_tier)
SELECT p.id, n.id, n.geom, n.safe, n.tier
  FROM admin_areas p, (VALUES
    (11, ST_SetSRID(ST_MakePoint(27.57, 36.70), 4326), FALSE, NULL),
    (12, ST_SetSRID(ST_MakePoint(27.60, 36.70), 4326), FALSE, NULL),
    (13, ST_SetSRID(ST_MakePoint(27.65, 36.71), 4326), TRUE, 'strict')) AS n(id, geom, safe, tier)
 WHERE p.level = 'province' AND p.name = 'Muğla';

INSERT INTO road_edges (province_id, id, osm_id, from_node, to_node, road_class, length_m, lanes,
                        lanes_assumed, capacity_vph, is_track, geom)
SELECT p.id, e.id, e.osm_id, e.from_node, e.to_node, e.road_class, e.length_m, e.lanes,
       e.lanes_assumed, e.capacity_vph, e.is_track, e.geom
  FROM admin_areas p, (VALUES
    (1, 9001, 11, 12, 'primary', 2700, 1, TRUE, 900, FALSE,
     ST_SetSRID(ST_MakeLine(ST_MakePoint(27.57, 36.70), ST_MakePoint(27.60, 36.70)), 4326)),
    -- Kayıtlı yönü yolun yönüne ters: birleştirme yine tek çizgi vermeli.
    (2, 9002, 13, 12, 'secondary', 4500, 1, TRUE, 900, FALSE,
     ST_SetSRID(ST_MakeLine(ST_MakePoint(27.65, 36.71), ST_MakePoint(27.60, 36.70)), 4326)),
    (3, 9003, 12, 13, 'residential', 500, 1, TRUE, 300, FALSE,
     ST_SetSRID(ST_MakeLine(ST_MakePoint(27.60, 36.70), ST_MakePoint(27.65, 36.71)), 4326)))
    AS e(id, osm_id, from_node, to_node, road_class, length_m, lanes, lanes_assumed, capacity_vph, is_track, geom)
 WHERE p.level = 'province' AND p.name = 'Muğla';

INSERT INTO settlement_access (settlement_id, data_version, config_version, safe_zone_status,
        edge_disjoint_exits, node_disjoint_exits, ucsb_style_exits, worst_single_closure_exits,
        critical_edge_ids, critical_node_ids, best_path_ids, bottleneck_capacity_vph,
        households_per_exit, pop_per_lane, cova_required_exits, cova_deficit, location_doubt, computed_at)
SELECT id, 'erisim-v1', 'c1', 'strict', 1, 1, 8, 1, '{1}', '{12}', '{1,2}', 900, 367, 991, 3, TRUE, TRUE,
       '2026-10-31T03:00:00Z'
  FROM settlements WHERE name = 'Mesudiye';

INSERT INTO settlement_exit_paths (settlement_id, data_version, config_version, exit_no, edge_ids, length_m, track_ratio)
SELECT id, 'erisim-v1', 'c1', 1, '{1,2}', 7200, 0.25 FROM settlements WHERE name = 'Mesudiye';

INSERT INTO fire_exposure (settlement_id, data_version, config_version, forest_ratio_1km, forest_contact,
        forest_near_edge, exit_forest_ratio, forest_exits, non_forest_exits, pop_per_capacity,
        fires_10y_count, fires_10y_density, burned_ha_10y, exit_forest_ratios, history_cutoff,
        risk_score, risk_class, risk_components, computed_at)
SELECT id, 'yangin-v1', 'c1', 0.89, TRUE, TRUE, 0.9, 1, 0, 1.1, 1, 0.01, NULL, '{0.9}', '2026-10-31',
       82.78, 'Çok yüksek',
       '{"exits": 45, "exit_forest": 22.5, "capacity": 10, "surroundings": 4.45, "history": 0.83}',
       '2026-10-31T06:00:00Z'
  FROM settlements WHERE name = 'Mesudiye';

INSERT INTO historical_fires (source, product, date, geom) VALUES
    ('firms', 'MODIS_SP', '2022-07-13', ST_SetSRID(ST_MakePoint(27.58, 36.70), 4326)),
    -- Puana girmeyen ürün, pencere dışı tarih ve uzak tespit gösterilmez.
    ('firms', 'VIIRS_SNPP_SP', '2022-07-13', ST_SetSRID(ST_MakePoint(27.58, 36.70), 4326)),
    ('firms', 'MODIS_SP', '2015-07-01', ST_SetSRID(ST_MakePoint(27.58, 36.70), 4326)),
    ('firms', 'MODIS_SP', '2022-07-13', ST_SetSRID(ST_MakePoint(28.40, 37.30), 4326));

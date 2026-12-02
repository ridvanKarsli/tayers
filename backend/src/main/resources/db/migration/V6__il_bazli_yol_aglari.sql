-- Yol ağı tabloları il bazlı tutulur (DECISIONS D-074): Türkiye genelinde her il kendi ağını
-- yazar, başka bir ilin sonuçlarını bozmaz. Kenar kimliği = il_id * 2^32 + yerel kimlik.
--
-- Mevcut sonuçlar tek ilin (son hesaplananın) ağına bağlıdır ve kimlikleri değişeceği için
-- silinir; `compute-access` ve `compute-fire` yeniden çalıştırılmalıdır.
TRUNCATE settlement_exit_paths, settlement_access, fire_exposure, road_edges, road_nodes;

ALTER TABLE road_nodes
    ADD COLUMN province_id BIGINT NOT NULL REFERENCES admin_areas (id);
ALTER TABLE road_edges
    DROP CONSTRAINT road_edges_from_node_fkey,
    DROP CONSTRAINT road_edges_to_node_fkey;
ALTER TABLE road_nodes
    DROP CONSTRAINT road_nodes_pkey,
    ADD PRIMARY KEY (province_id, id);

ALTER TABLE road_edges
    ADD COLUMN province_id BIGINT NOT NULL REFERENCES admin_areas (id),
    ALTER COLUMN id DROP IDENTITY,
    ADD CONSTRAINT road_edges_from_node_fkey
        FOREIGN KEY (province_id, from_node) REFERENCES road_nodes (province_id, id),
    ADD CONSTRAINT road_edges_to_node_fkey
        FOREIGN KEY (province_id, to_node) REFERENCES road_nodes (province_id, id);
DROP INDEX ix_road_edges_from;
DROP INDEX ix_road_edges_to;
CREATE INDEX ix_road_edges_from ON road_edges (province_id, from_node);
CREATE INDEX ix_road_edges_to   ON road_edges (province_id, to_node);
CREATE INDEX ix_road_edges_province ON road_edges (province_id);

COMMENT ON COLUMN road_nodes.province_id IS 'Ağın hesaplandığı il (admin_areas, level=province)';
COMMENT ON COLUMN road_edges.province_id IS 'Ağın hesaplandığı il; id = province_id * 2^32 + yerel kimlik';

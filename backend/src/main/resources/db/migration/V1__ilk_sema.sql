-- =============================================================================
-- V1: TAYERS ilk şema (Sürüm 1a)
-- -----------------------------------------------------------------------------
-- Kurallar (Şartname Bölüm 6.1):
--   * Şemanın tek sahibi Flyway'dir; Python yalnızca veri yazar.
--   * Çalışmış bir migration dosyası ASLA düzenlenmez; düzeltme = yeni dosya.
--   * Geometriler EPSG:4326'da saklanır; uzunluk/alan hesapları UTM'de yapılır.
--   * Sonuç tabloları hangi veri ve ayar sürümünden üretildiklerini
--     (data_version, config_version) kaydeder; eski sonuçlar silinmez.
--   * Sürüm 1b alanları burada NULL olabilir olarak yer alır (DECISIONS D-010);
--     yalnızca 1b'ye ait tablolar sonraki migration'larda eklenir.
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS postgis;

-- -----------------------------------------------------------------------------
-- Veri arşivi kaydı: indirilen her ham dosya (Şartname Bölüm 11)
-- -----------------------------------------------------------------------------
CREATE TABLE data_versions (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source         TEXT        NOT NULL,
    file_path      TEXT        NOT NULL,
    downloaded_at  TIMESTAMPTZ NOT NULL,
    checksum       TEXT        NOT NULL,
    license        TEXT        NOT NULL,
    CONSTRAINT uq_data_versions_source_checksum UNIQUE (source, checksum)
);
COMMENT ON TABLE data_versions IS 'Yerel arşive indirilen her ham veri dosyasının kaydı.';

-- -----------------------------------------------------------------------------
-- Hesaplama işleri kaydı (izleme)
-- -----------------------------------------------------------------------------
CREATE TABLE job_runs (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_name     TEXT        NOT NULL,
    province_id  BIGINT,
    started_at   TIMESTAMPTZ NOT NULL,
    finished_at  TIMESTAMPTZ,
    status       TEXT        NOT NULL,
    items        INTEGER     NOT NULL DEFAULT 0,
    error        TEXT,
    CONSTRAINT ck_job_runs_status CHECK (status IN ('running', 'succeeded', 'failed')),
    CONSTRAINT ck_job_runs_items  CHECK (items >= 0),
    CONSTRAINT ck_job_runs_finish CHECK (finished_at IS NULL OR finished_at >= started_at)
);
CREATE INDEX ix_job_runs_job_started ON job_runs (job_name, started_at DESC);

-- -----------------------------------------------------------------------------
-- İl ve ilçe sınırları
-- -----------------------------------------------------------------------------
CREATE TABLE admin_areas (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    level      TEXT   NOT NULL,
    name       TEXT   NOT NULL,
    parent_id  BIGINT REFERENCES admin_areas (id),
    geom       geometry(MultiPolygon, 4326) NOT NULL,
    CONSTRAINT ck_admin_areas_level  CHECK (level IN ('province', 'district')),
    CONSTRAINT ck_admin_areas_parent CHECK (
        (level = 'province' AND parent_id IS NULL) OR
        (level = 'district' AND parent_id IS NOT NULL)
    ),
    CONSTRAINT uq_admin_areas_name UNIQUE NULLS NOT DISTINCT (level, parent_id, name)
);
CREATE INDEX ix_admin_areas_geom ON admin_areas USING GIST (geom);

ALTER TABLE job_runs
    ADD CONSTRAINT fk_job_runs_province FOREIGN KEY (province_id) REFERENCES admin_areas (id);

-- -----------------------------------------------------------------------------
-- Yerleşimler: köy, mahalle, mezra (Şartname Bölüm 7.1)
-- -----------------------------------------------------------------------------
CREATE TABLE settlements (
    id                    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name                  TEXT    NOT NULL,
    province_id           BIGINT  NOT NULL REFERENCES admin_areas (id),
    district_id           BIGINT  NOT NULL REFERENCES admin_areas (id),
    osm_id                BIGINT,
    tuik_code             TEXT,
    match_status          TEXT    NOT NULL,
    is_rural              BOOLEAN NOT NULL,
    point                 geometry(Point, 4326) NOT NULL,
    footprint             geometry(MultiPolygon, 4326),
    pop_registered        INTEGER,
    households_est        INTEGER,
    buildings_count       INTEGER,
    -- Sürüm 1b
    pop_summer_est        INTEGER,
    missing_road_warning  BOOLEAN,
    CONSTRAINT ck_settlements_match_status CHECK (match_status IN ('exact', 'fuzzy', 'unmatched')),
    CONSTRAINT ck_settlements_counts CHECK (
        COALESCE(pop_registered, 0)  >= 0 AND
        COALESCE(households_est, 0)  >= 0 AND
        COALESCE(buildings_count, 0) >= 0 AND
        COALESCE(pop_summer_est, 0)  >= 0
    ),
    CONSTRAINT uq_settlements_osm  UNIQUE (osm_id),
    CONSTRAINT uq_settlements_tuik UNIQUE (tuik_code)
);
CREATE INDEX ix_settlements_point     ON settlements USING GIST (point);
CREATE INDEX ix_settlements_footprint ON settlements USING GIST (footprint);
CREATE INDEX ix_settlements_district  ON settlements (district_id);
COMMENT ON COLUMN settlements.pop_registered IS 'TÜİK ADNKS kayıtlı nüfus; mezralarda NULL (nüfus bilinmiyor).';

-- -----------------------------------------------------------------------------
-- Yol ağı (Şartname Bölüm 7.2/1-2)
-- -----------------------------------------------------------------------------
CREATE TABLE road_nodes (
    id              BIGINT PRIMARY KEY,                 -- OSM düğüm kimliği
    geom            geometry(Point, 4326) NOT NULL,
    is_safe_zone    BOOLEAN NOT NULL DEFAULT FALSE,
    safe_zone_tier  TEXT,
    CONSTRAINT ck_road_nodes_tier CHECK (
        (is_safe_zone = FALSE AND safe_zone_tier IS NULL) OR
        -- IS NOT NULL açıkça yazılır: NULL IN (...) sonucu NULL'dur ve CHECK'i geçer.
        (is_safe_zone = TRUE  AND safe_zone_tier IS NOT NULL
                              AND safe_zone_tier IN ('strict', 'relaxed', 'district'))
    )
);
CREATE INDEX ix_road_nodes_geom ON road_nodes USING GIST (geom);

CREATE TABLE road_edges (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    osm_id         BIGINT  NOT NULL,                    -- OSM yol (way) kimliği
    from_node      BIGINT  NOT NULL REFERENCES road_nodes (id),
    to_node        BIGINT  NOT NULL REFERENCES road_nodes (id),
    road_class     TEXT    NOT NULL,
    length_m       DOUBLE PRECISION NOT NULL,
    lanes          SMALLINT NOT NULL,
    lanes_assumed  BOOLEAN  NOT NULL,                   -- TRUE: yol sınıfından varsayıldı
    capacity_vph   INTEGER  NOT NULL,
    is_track       BOOLEAN  NOT NULL,
    forest_ratio   DOUBLE PRECISION,
    geom           geometry(LineString, 4326) NOT NULL,
    CONSTRAINT ck_road_edges_length   CHECK (length_m > 0),
    CONSTRAINT ck_road_edges_lanes    CHECK (lanes > 0),
    CONSTRAINT ck_road_edges_capacity CHECK (capacity_vph > 0),
    CONSTRAINT ck_road_edges_forest   CHECK (forest_ratio IS NULL OR forest_ratio BETWEEN 0 AND 1),
    CONSTRAINT ck_road_edges_not_loop CHECK (from_node <> to_node)
);
CREATE INDEX ix_road_edges_geom ON road_edges USING GIST (geom);
CREATE INDEX ix_road_edges_from ON road_edges (from_node);
CREATE INDEX ix_road_edges_to   ON road_edges (to_node);

-- -----------------------------------------------------------------------------
-- Çekirdek motor sonuçları (afetten bağımsız) — Şartname Bölüm 7.2
-- -----------------------------------------------------------------------------
CREATE TABLE settlement_access (
    settlement_id               BIGINT NOT NULL REFERENCES settlements (id),
    data_version                TEXT   NOT NULL,
    config_version              TEXT   NOT NULL,
    safe_zone_status            TEXT   NOT NULL,
    edge_disjoint_exits         SMALLINT,
    node_disjoint_exits         SMALLINT,
    forest_exits                SMALLINT,
    ucsb_style_exits            SMALLINT,
    worst_single_closure_exits  SMALLINT,
    critical_edge_ids           BIGINT[] NOT NULL DEFAULT '{}',
    critical_node_ids           BIGINT[] NOT NULL DEFAULT '{}',
    best_path_ids               BIGINT[] NOT NULL DEFAULT '{}',
    bottleneck_capacity_vph     INTEGER,
    households_per_exit         DOUBLE PRECISION,
    pop_per_lane                DOUBLE PRECISION,
    cova_required_exits         SMALLINT,
    cova_deficit                BOOLEAN,
    -- Sürüm 1b
    evac_time_min_low           DOUBLE PRECISION,
    evac_time_min_likely        DOUBLE PRECISION,
    evac_time_min_high          DOUBLE PRECISION,
    computed_at                 TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (settlement_id, data_version, config_version),
    CONSTRAINT ck_access_safe_zone CHECK (safe_zone_status IN ('strict', 'relaxed', 'district', 'none')),
    -- Güvenli bölge yoksa yerleşim puanlanmaz (Şartname Bölüm 7.2/5).
    CONSTRAINT ck_access_unscored_when_no_safe_zone CHECK (
        safe_zone_status <> 'none' OR (edge_disjoint_exits IS NULL AND node_disjoint_exits IS NULL)
    ),
    -- Düğüm-ayrık yol sayısı kenar-ayrık sayıyı aşamaz.
    CONSTRAINT ck_access_disjoint_order CHECK (
        node_disjoint_exits IS NULL OR edge_disjoint_exits IS NULL OR node_disjoint_exits <= edge_disjoint_exits
    ),
    CONSTRAINT ck_access_forest_exits CHECK (
        forest_exits IS NULL OR edge_disjoint_exits IS NULL OR forest_exits <= edge_disjoint_exits
    ),
    CONSTRAINT ck_access_evac_order CHECK (
        evac_time_min_low IS NULL OR evac_time_min_likely IS NULL OR evac_time_min_high IS NULL OR
        (evac_time_min_low <= evac_time_min_likely AND evac_time_min_likely <= evac_time_min_high)
    )
);
CREATE INDEX ix_settlement_access_latest ON settlement_access (settlement_id, computed_at DESC);

-- -----------------------------------------------------------------------------
-- Yangın modülü statik sonuçları — Şartname Bölüm 7.3
-- -----------------------------------------------------------------------------
CREATE TABLE fire_exposure (
    settlement_id      BIGINT NOT NULL REFERENCES settlements (id),
    data_version       TEXT   NOT NULL,
    config_version     TEXT   NOT NULL,
    forest_ratio_1km   DOUBLE PRECISION,
    forest_contact     BOOLEAN NOT NULL,
    exit_forest_ratio  DOUBLE PRECISION,
    fires_10y_count    INTEGER,
    burned_ha_10y      DOUBLE PRECISION,
    history_cutoff     DATE   NOT NULL,                 -- Zamansal ayırma (Bölüm 10.2/4)
    risk_score         DOUBLE PRECISION,
    risk_class         TEXT,
    -- Sürüm 1b
    uncertain          BOOLEAN,
    class_change_rate  DOUBLE PRECISION,
    computed_at        TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (settlement_id, data_version, config_version),
    CONSTRAINT ck_fire_ratios CHECK (
        (forest_ratio_1km  IS NULL OR forest_ratio_1km  BETWEEN 0 AND 1) AND
        (exit_forest_ratio IS NULL OR exit_forest_ratio BETWEEN 0 AND 1) AND
        (class_change_rate IS NULL OR class_change_rate BETWEEN 0 AND 1)
    ),
    CONSTRAINT ck_fire_counts CHECK (
        COALESCE(fires_10y_count, 0) >= 0 AND COALESCE(burned_ha_10y, 0) >= 0
    ),
    CONSTRAINT ck_fire_score CHECK (risk_score IS NULL OR risk_score BETWEEN 0 AND 100),
    CONSTRAINT ck_fire_class CHECK (risk_class IS NULL OR risk_class IN ('Düşük', 'Orta', 'Yüksek', 'Çok yüksek'))
);
CREATE INDEX ix_fire_exposure_latest ON fire_exposure (settlement_id, computed_at DESC);

-- -----------------------------------------------------------------------------
-- Geçmiş yangınlar (FIRMS noktaları, EFFIS yanmış alanları)
-- -----------------------------------------------------------------------------
CREATE TABLE historical_fires (
    id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source   TEXT NOT NULL,
    date     DATE NOT NULL,
    geom     geometry(Geometry, 4326) NOT NULL,
    area_ha  DOUBLE PRECISION,
    CONSTRAINT ck_fires_source CHECK (source IN ('firms', 'effis')),
    CONSTRAINT ck_fires_geom_type CHECK (
        (source = 'firms' AND GeometryType(geom) = 'POINT') OR
        (source = 'effis' AND GeometryType(geom) IN ('POLYGON', 'MULTIPOLYGON'))
    ),
    CONSTRAINT ck_fires_area CHECK (area_ha IS NULL OR area_ha >= 0)
);
CREATE INDEX ix_historical_fires_geom ON historical_fires USING GIST (geom);
CREATE INDEX ix_historical_fires_date ON historical_fires (date);

-- =============================================================================
-- TAYERS V2 – Yangın modülü (statik, Sürüm 1a Adım 5; Şartname Bölüm 7.3)
--
-- 1. Bağımsız çıkış yolları saklanır: yangın modülü her çıkışın ilk 5 km'sindeki orman
--    oranını yol grafını yeniden kurmadan hesaplar. Çekirdek motor afetten bağımsız kalır.
-- 2. Risk puanının beş bileşeni fire_exposure'a yazılır: puan, tablodan yeniden üretilebilir.
-- 3. FIRMS kayıtları hangi üründen geldiğini taşır (MODIS ve VIIRS aynı yangını iki kez görür).
-- 4. settlement_access.forest_exits kaldırılır: hiç doldurulmadı; ormanlı çıkış afete özgü bir
--    ölçüttür ve fire_exposure'a taşınır.
-- =============================================================================

-- 1. Çıkış yolları ---------------------------------------------------------------------------
CREATE TABLE settlement_exit_paths (
    settlement_id   BIGINT   NOT NULL,
    data_version    TEXT     NOT NULL,
    config_version  TEXT     NOT NULL,
    exit_no         SMALLINT NOT NULL,                 -- 1'den başlar
    edge_ids        BIGINT[] NOT NULL,                 -- road_edges.id, yerleşimden dışarı sırayla
    length_m        DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (settlement_id, data_version, config_version, exit_no),
    FOREIGN KEY (settlement_id, data_version, config_version)
        REFERENCES settlement_access (settlement_id, data_version, config_version) ON DELETE CASCADE,
    CONSTRAINT ck_exit_paths_no     CHECK (exit_no > 0),
    CONSTRAINT ck_exit_paths_edges  CHECK (cardinality(edge_ids) > 0),
    CONSTRAINT ck_exit_paths_length CHECK (length_m > 0)
);
COMMENT ON TABLE settlement_exit_paths IS
    'Düğüm-ayrık çıkış yolları (Bölüm 7.2). Kenar kimlikleri aynı hesaptaki road_edges ağına aittir.';

-- 2. Risk bileşenleri ------------------------------------------------------------------------
ALTER TABLE fire_exposure
    ADD COLUMN forest_near_edge    BOOLEAN,            -- Sınıra 200 m'den yakın orman var mı
    ADD COLUMN forest_exits        SMALLINT,           -- Koridoru ormanlı sayılan çıkış
    ADD COLUMN non_forest_exits    SMALLINT,           -- Bileşen 1 (ağırlık 0,35)
    ADD COLUMN pop_per_capacity    DOUBLE PRECISION,   -- Bileşen 3: nüfus ÷ darboğaz (araç/saat)
    ADD COLUMN fires_10y_density   DOUBLE PRECISION,   -- Bileşen 5: tespit / km² (5 km tampon)
    ADD CONSTRAINT ck_fire_exits CHECK (
        (forest_exits     IS NULL OR forest_exits     >= 0) AND
        (non_forest_exits IS NULL OR non_forest_exits >= 0)
    ),
    ADD CONSTRAINT ck_fire_components CHECK (
        (pop_per_capacity  IS NULL OR pop_per_capacity  >= 0) AND
        (fires_10y_density IS NULL OR fires_10y_density >= 0)
    ),
    -- Puan yalnızca ormanla temaslı yerleşimlere verilir (Bölüm 7.3/1).
    ADD CONSTRAINT ck_fire_scored_only_with_contact CHECK (
        forest_contact OR (risk_score IS NULL AND risk_class IS NULL)
    );

-- 3. FIRMS ürünü -----------------------------------------------------------------------------
ALTER TABLE historical_fires
    ADD COLUMN product TEXT,
    ADD CONSTRAINT ck_fires_product CHECK ((source = 'firms') = (product IS NOT NULL));
CREATE INDEX ix_historical_fires_product_date ON historical_fires (product, date);

-- 4. Kullanılmayan sütun -----------------------------------------------------------------------
ALTER TABLE settlement_access DROP CONSTRAINT ck_access_forest_exits;
ALTER TABLE settlement_access DROP COLUMN forest_exits;

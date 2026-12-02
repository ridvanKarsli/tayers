-- Kaynak tabloları (DECISIONS D-080): arşivdeki ham dosyaların Türkiye geneli, sorgulanabilir
-- kopyası. Analiz motoru eşleştirme ve hesaplarda sınırları ve TÜİK kayıtlarını dosyadan değil
-- buradan okur. Her tablo hangi dosyalardan yüklendiğini source_loads'a yazar (SHA-256 özetleri);
-- arşive yeni dosya gelince motor tabloyu kendiliğinden yeniler. Büyük raster veriler (orman,
-- yükseklik) dosya olarak kalır.

CREATE TABLE source_loads (
    source     TEXT        PRIMARY KEY,
    checksums  TEXT[]      NOT NULL,
    row_count  INTEGER     NOT NULL CHECK (row_count >= 0),
    loaded_at  TIMESTAMPTZ NOT NULL
);
COMMENT ON TABLE source_loads IS 'Kaynak tablosunun son yüklendiği arşiv dosyaları (data_versions.checksum)';

CREATE TABLE source_boundaries (
    level     TEXT NOT NULL CHECK (level IN ('province', 'district')),
    province  TEXT NOT NULL,
    name      TEXT NOT NULL,
    geom      geometry(MultiPolygon, 4326) NOT NULL,
    PRIMARY KEY (level, province, name),
    CONSTRAINT ck_source_boundaries_province_row CHECK (level <> 'province' OR province = name)
);
CREATE INDEX ix_source_boundaries_province ON source_boundaries (province);
CREATE INDEX ix_source_boundaries_geom ON source_boundaries USING gist (geom);
COMMENT ON TABLE source_boundaries IS 'geoBoundaries il (ADM1) ve ilçe (ADM2) sınırları, Türkiye geneli';

CREATE TABLE source_tuik_settlements (
    year        SMALLINT NOT NULL CHECK (year BETWEEN 2000 AND 2100),
    tuik_code   TEXT     NOT NULL CHECK (tuik_code ~ '^[0-9]+$'),
    province    TEXT     NOT NULL,
    district    TEXT     NOT NULL,
    name        TEXT     NOT NULL,
    kind        TEXT     NOT NULL CHECK (kind IN ('köy', 'mahalle')),
    population  INTEGER  NOT NULL CHECK (population >= 0),
    PRIMARY KEY (year, tuik_code)
);
CREATE INDEX ix_source_tuik_province_year ON source_tuik_settlements (province, year);
COMMENT ON TABLE source_tuik_settlements IS 'TÜİK ADNKS köy ve mahalle nüfusları, bütün yıllar ve iller';

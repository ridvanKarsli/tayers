-- İl haritası katmanları (DECISIONS D-101). İlk katman: yangına yatkın bitki örtüsü. Analiz
-- motoru orman ızgarasını (D-100) il sınırıyla kırpıp PNG olarak yazar; arka uç resmi ve
-- köşelerini harita sayfasına verir. Dış uydu ya da karo servisi kullanılmaz (Şartname Bölüm 11).
-- Resim Web Mercator'a göre çizilmiştir: satırlar Mercator'da eşit aralıklıdır.
CREATE TABLE map_layers (
    province      TEXT             NOT NULL,
    kind          TEXT             NOT NULL CHECK (kind IN ('vegetation')),
    west          DOUBLE PRECISION NOT NULL,
    south         DOUBLE PRECISION NOT NULL,
    east          DOUBLE PRECISION NOT NULL,
    north         DOUBLE PRECISION NOT NULL,
    image         BYTEA            NOT NULL,
    data_version  TEXT             NOT NULL,
    created_at    TIMESTAMPTZ      NOT NULL DEFAULT now(),
    PRIMARY KEY (province, kind),
    CONSTRAINT ck_map_layers_bounds CHECK (west < east AND south < north)
);
COMMENT ON TABLE map_layers IS
    'İl haritası katmanları (PNG, Web Mercator satırları); il adı admin_areas.name ile aynıdır';

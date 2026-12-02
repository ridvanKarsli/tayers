-- Otomatik güncelleme 2. aşama (DECISIONS D-084).
--
-- 1. Arşiv saklama: her gün yeniden indirilen büyük dosyaların (OSM Türkiye, ~650 MB) yalnızca son
--    birkaç kopyası diskte tutulur. Eski kopyanın dosyası silinir; kaydı (özet, tarih, lisans)
--    kaynağın izi olarak kalır ve removed_at ile işaretlenir.
ALTER TABLE data_versions ADD COLUMN removed_at TIMESTAMPTZ;
ALTER TABLE data_versions
    ADD CONSTRAINT ck_data_versions_removed CHECK (removed_at IS NULL OR removed_at >= downloaded_at);
COMMENT ON COLUMN data_versions.removed_at IS
    'Dosya saklama kuralıyla diskten silindiyse zamanı; kayıt iz olarak kalır';

-- 2. İl sonuçlarının hangi girdilerden üretildiği. Eşleştirmenin (settlements) kendi veri sürümü
--    sütunu yoktur; otomatik güncelleme "bu ilin eşleştirmesi güncel mi" sorusunu buradan yanıtlar.
CREATE TABLE province_results (
    stage       TEXT        NOT NULL CHECK (stage IN ('settlements')),
    province    TEXT        NOT NULL,
    version     TEXT        NOT NULL,
    row_count   INTEGER     NOT NULL CHECK (row_count >= 0),
    updated_at  TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (stage, province)
);
COMMENT ON TABLE province_results IS
    'İl başına sonuç aşamasının girdi sürümü (arşiv dosyaları + ayarların özeti)';

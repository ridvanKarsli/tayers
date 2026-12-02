-- =============================================================================
-- TAYERS V3 – Çıkış başına orman oranı (Sürüm 1a Adım 6, yerleşim sayfası)
--
-- Şartname Bölüm 9: yerleşim sayfası her çıkış yolunun ormandan geçen oranını gösterir.
-- V2 yalnızca en iyi çıkışın oranını (exit_forest_ratio) saklıyordu. Dizi, çıkış numarası
-- sırasıyladır (settlement_exit_paths.exit_no = indis + 1); orman verisi olmayan koridor NULL.
-- =============================================================================

ALTER TABLE fire_exposure
    ADD COLUMN exit_forest_ratios DOUBLE PRECISION[],
    ADD CONSTRAINT ck_fire_exit_ratios CHECK (
        exit_forest_ratios IS NULL
        OR 0 <= ALL (array_replace(exit_forest_ratios, NULL, 0))
           AND 1 >= ALL (array_replace(exit_forest_ratios, NULL, 0))
    );
COMMENT ON COLUMN fire_exposure.exit_forest_ratios IS
    'Her çıkış koridorunun (ilk 5 km, 100 m) orman oranı; çıkış numarası sırasıyla.';

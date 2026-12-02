-- Her çıkış yolunun stabilize/toprak (is_track) yol üzerindeki uzunluk payı (DECISIONS D-072).
-- Çıkış rotası artık o yöndeki en kısa yoldur (D-071); eski satırlar yeniden hesapta yenilenir.
ALTER TABLE settlement_exit_paths
    ADD COLUMN track_ratio DOUBLE PRECISION,
    ADD CONSTRAINT ck_exit_paths_track_ratio CHECK (
        track_ratio IS NULL OR (track_ratio >= 0 AND track_ratio <= 1)
    );

COMMENT ON COLUMN settlement_exit_paths.track_ratio IS
    'Rotanın uzunluk olarak stabilize/toprak (is_track) yol payı, 0-1';

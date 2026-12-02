-- Yerleşim alanının içinden yol geçmiyor mu (DECISIONS D-108). Bağımsız denetim alanı kesen
-- hiçbir yol bulamazsa çıkış 1 km'deki en yakın yoldan sayılmıştır (D-069); sayfa bunu söyler.
-- Mevcut satırlar yanlış (false) başlar; bir sonraki compute-access çalıştırması doğru değeri yazar.
ALTER TABLE settlement_access
    ADD COLUMN roads_unmapped BOOLEAN NOT NULL DEFAULT FALSE;

COMMENT ON COLUMN settlement_access.roads_unmapped IS
    'Alanın içinden yol geçmiyor; çıkış en yakın yoldan sayıldı (bağımsız denetim, OSM_YOL_YOK)';

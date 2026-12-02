-- Yerleşim noktasının konumu kuşkulu mu (DECISIONS D-078, D-079). Bağımsız denetim merkezin
-- 300 m çevresinde ne yol (toprak yol dahil) ne yapı izi bulursa doğru olur; sayfa bu yerleşimde
-- "konum doğrulanmalı" notu gösterir. Mevcut satırlar yanlış (false) başlar; bir sonraki
-- compute-access çalıştırması doğru değeri yazar.
ALTER TABLE settlement_access
    ADD COLUMN location_doubt BOOLEAN NOT NULL DEFAULT FALSE;

COMMENT ON COLUMN settlement_access.location_doubt IS
    'Merkez noktasının çevresinde ne yol ne yapı izi var (bağımsız denetim, KONUM_KUSKULU)';

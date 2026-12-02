-- İl başına ortalama hanehalkı büyüklüğü (DECISIONS D-091). TÜİK Veri Portalı tablosu
-- (DF_ADNKS_T25) yıl yıl, il il; hane tahmini kayıtlı nüfusun en son yılın değerine bölünmesidir.
-- Analiz motoru tabloyu arşivdeki dosyadan yükler ve source_loads'a 'households' olarak işler.
CREATE TABLE source_household_sizes (
    year          SMALLINT         NOT NULL CHECK (year BETWEEN 2000 AND 2100),
    province      TEXT             NOT NULL,
    average_size  DOUBLE PRECISION NOT NULL CHECK (average_size > 0),
    PRIMARY KEY (year, province)
);
COMMENT ON TABLE source_household_sizes IS
    'TÜİK ADNKS il başına ortalama hanehalkı büyüklüğü (kişi/hane)';

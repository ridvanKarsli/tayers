-- TÜİK kimliği tür + koddur (DECISIONS D-082). TÜİK köyleri ve mahalleleri ayrı numaralandırır:
-- 675 numaralı köy ile 675 numaralı mahalle farklı yerlerdir (Türkiye genelinde 2.731 kod iki
-- türde de geçer, 187'si aynı ilde). Yalnızca koda göre tekillik kayıt kaybettirir.
--
-- Kaynak tablosu ve yerleşimler bu sürümde boşaltılır; analiz motoru bir sonraki çalıştırmada
-- kaynak tablolarını kendiliğinden yeniden yükler, ardından match-settlements, compute-access ve
-- compute-fire yeniden çalıştırılır (yerleşime bağlı bütün sonuçlar silinir).

TRUNCATE source_tuik_settlements;
DELETE FROM source_loads WHERE source = 'tuik';
ALTER TABLE source_tuik_settlements DROP CONSTRAINT source_tuik_settlements_pkey;
ALTER TABLE source_tuik_settlements ADD PRIMARY KEY (year, kind, tuik_code);

TRUNCATE settlements CASCADE;
ALTER TABLE settlements DROP CONSTRAINT uq_settlements_tuik;
ALTER TABLE settlements
    ADD COLUMN tuik_kind TEXT,
    ADD CONSTRAINT ck_settlements_tuik_kind CHECK (tuik_kind IN ('köy', 'mahalle')),
    ADD CONSTRAINT ck_settlements_tuik_identity CHECK ((tuik_code IS NULL) = (tuik_kind IS NULL)),
    ADD CONSTRAINT uq_settlements_tuik UNIQUE (tuik_kind, tuik_code);

COMMENT ON COLUMN settlements.tuik_kind IS 'TÜİK birim türü (köy, mahalle); kodla birlikte kimlik';

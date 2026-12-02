-- İl haritasının ikinci katmanı: arazi kabartması (DECISIONS D-103). Yükseklik verisinden
-- gölgelendirilmiş dağ, vadi ve ova resmi; bitki örtüsüyle aynı tabloda, aynı biçimde.
ALTER TABLE map_layers DROP CONSTRAINT map_layers_kind_check;
ALTER TABLE map_layers ADD CONSTRAINT ck_map_layers_kind CHECK (kind IN ('vegetation', 'relief'));

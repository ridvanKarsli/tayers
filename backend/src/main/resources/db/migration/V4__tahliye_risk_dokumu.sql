-- Tahliye risk puanının blok dökümü (DECISIONS D-067). Puan artık mutlak ölçektir; döküm,
-- yerleşim sayfasında puanın nereden geldiğini gösterir.
ALTER TABLE fire_exposure ADD COLUMN risk_components JSONB;

-- Eski formülle (yüzdelik sıra) verilmiş puanlar yeni ölçekle kıyaslanamaz: silinir.
-- `compute-fire` aynı ölçümlerden yeni puanları yazar.
UPDATE fire_exposure SET risk_score = NULL, risk_class = NULL;

ALTER TABLE fire_exposure
    ADD CONSTRAINT ck_fire_components_json CHECK (
        risk_components IS NULL
        OR (jsonb_typeof(risk_components) = 'object' AND risk_components ? 'exits')
    ),
    ADD CONSTRAINT ck_fire_components_with_score CHECK (
        (risk_score IS NULL) = (risk_components IS NULL)
    );

COMMENT ON COLUMN fire_exposure.risk_components IS
    'Puan blokları: exits, exit_forest, capacity, surroundings, history (null = o blok için veri yok)';

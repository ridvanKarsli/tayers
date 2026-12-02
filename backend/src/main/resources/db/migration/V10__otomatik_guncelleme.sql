-- Otomatik güncelleme (DECISIONS D-083). Zamanlayıcının ürettiği sonuç kalite kapısını geçemezse
-- yayımlanmaz, eski sonuç kalır ve iş 'held' (bekletildi) olarak kapanır; gerekçe error
-- sütunundadır. Zamanlayıcı bir işin vaktini bu tablodan hesaplar (son başarılı ve son deneme).
ALTER TABLE job_runs DROP CONSTRAINT ck_job_runs_status;
ALTER TABLE job_runs
    ADD CONSTRAINT ck_job_runs_status CHECK (status IN ('running', 'succeeded', 'failed', 'held'));

COMMENT ON COLUMN job_runs.error IS 'Hata ya da bekletme gerekçesi';

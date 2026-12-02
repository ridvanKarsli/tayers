-- İl resmi katmanları (V13, V14; D-101, D-103) Türkiye geneli harita karolarıyla değiştirildi
-- (DECISIONS D-104). Karolar veritabanında değil, analiz motorunun yazdığı PMTiles dosyalarındadır;
-- ön yüz onları kendi adresinden verir. Tablo artık kullanılmıyor.
DROP TABLE IF EXISTS map_layers;

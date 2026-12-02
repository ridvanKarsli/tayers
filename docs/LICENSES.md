# Veri lisansları ve atıflar

Şartname Bölüm 12.3. Hangi tablonun hangi lisansa tabi olduğu burada tutulur.
Lisans yorumu yayından önce bir avukata teyit ettirilecektir.

## Kaynaklar

| Kaynak | Lisans | Atıf | Kullanım |
| --- | --- | --- | --- |
| OpenStreetMap (Geofabrik) | ODbL 1.0 | © OpenStreetMap katkıcıları | Yollar, yerleşim noktaları, binalar |
| geoBoundaries | CC BY 4.0 | geoBoundaries | İl ve ilçe sınırları |
| TÜİK ADNKS | Kamu verisi | TÜİK | Kayıtlı nüfus |
| ESA WorldCover 2021 | CC BY 4.0 | © ESA WorldCover project 2021 | Arazi örtüsü |
| Copernicus DEM GLO-30/90 | Copernicus lisansı | Copernicus DEM, ESA / Avrupa Birliği Copernicus Programı (tam atıf metni indirme sırasında lisans belgesinden alınacak) | Yükseklik, eğim |
| NASA FIRMS | NASA açık veri | NASA FIRMS | Geçmiş yangın noktaları |
| EFFIS | CC BY 4.0 | European Forest Fire Information System | Yanmış alan sınırları |
| GHS-POP (JRC) | CC BY 4.0 | European Commission, JRC | Nüfus dağılımı (Sürüm 1b) |
| Microsoft Road Detections | ODbL 1.0 | Microsoft | Yalnızca eksik yol uyarısı; grafa girmez (Sürüm 1b) |

## Tablolar

| Tablo | OSM türevi mi? | Not |
| --- | --- | --- |
| `road_nodes`, `road_edges` | Evet | ODbL türetilmiş veritabanı |
| `settlements` | Kısmen | Noktalar OSM, nüfus TÜİK |
| `settlement_access` | Evet | Yol ağından hesaplanır |
| `fire_exposure` | Kısmen | Orman WorldCover, yol koridoru OSM |
| `historical_fires` | Hayır | FIRMS / EFFIS |
| `admin_areas` | Kaynağa göre | geoBoundaries kullanılırsa hayır |

## ODbL'nin pratik sonucu

- Harita, PDF rapor ve görseller **üretilmiş eser**dir: atıf yeterlidir. Alan kişi, kullanılan
  türetilmiş veritabanının kopyasını isteyebilir ve bu verilmek zorundadır.
- API, CSV ya da veritabanı dökümü gibi verinin kendisini çıkarmaya yarayan ürünler
  **türetilmiş veritabanı**dır ve halka açık kullanıldığında ODbL ile paylaşılmak zorundadır.
- Bu yüzden ticari ürün veri değil; rapor, analiz ve hizmettir (Şartname Bölüm 13).

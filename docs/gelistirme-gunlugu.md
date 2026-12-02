# TAYERS geliştirme rehberi (Türkçe)

Kurulum, analiz komutları ve adım adım geliştirme notları. Genel tanıtım için [ana sayfa](../README.md).

Türkiye'deki her köy ve mahallenin bir afette dış dünyaya kaç bağımsız yolla bağlı olduğunu, bu
yolların kapanma riskini ve kaçış için kalan süreyi hesaplayıp haritada gösteren karar destek
sistemi. İlk modül orman yangınıdır.

- Mimari: [docs/architecture.md](architecture.md)
- Kararlar: [docs/DECISIONS.md](DECISIONS.md) · Lisanslar: [docs/LICENSES.md](LICENSES.md)

## Durum

**Sürüm 1a · Adım 1 (iskelet), 2 (veri arşivi), 3 (TÜİK–OSM eşleştirmesi), 4 (çekirdek motor:
bağımsız çıkış sayısı, kritik nokta, güvenli bölge, Cova) ve 5 (yangın modülü: ormanla temas, çıkış
koridorları, geçmiş yangınlar, risk puanı) ve 6 (iç kullanım haritası ve yerleşim sayfası)
tamamlandı.** Sıradaki: 30 yerleşimin uydu görüntüsüyle elle kontrolü (Sürüm 1a kabulü).

## Depo düzeni

Kökte yalnızca üç proje ve onları birlikte çalıştıran dosyalar vardır. Her proje kendi
klasöründe tek başına derlenir, test edilir ve kendi Dockerfile'ına sahiptir.

```
TAYERS/
├── analysis/            Python analiz motoru (toplu iş; veritabanına yazar)
│   ├── config/          config.yaml – tüm eşik ve katsayılar
│   ├── data/            yerel veri arşivi (depoya girmez)
│   ├── reports/         analiz raporları (depoya girmez)
│   ├── src/tayers_analysis/
│   └── tests/
├── backend/             Spring Boot REST API (veritabanını okur; şemanın sahibi)
│   ├── src/main/java/tr/tayers/
│   │   ├── domain/          model/, repository/ (arayüzler)
│   │   ├── application/     service/, dto/
│   │   ├── infrastructure/  persistence/ (repository uygulamaları), config/
│   │   └── presentation/    controller/, exception/, config/
│   ├── src/main/resources/db/migration/   Flyway migration'ları
│   └── docker/db/       PostgreSQL 16 + PostGIS imajı
├── frontend/            Next.js (React) web sitesi (yalnızca REST API'yi çağırır)
├── docs/                mimari, kararlar, lisanslar
├── docker-compose.yml   üç projeyi ve veritabanını birlikte çalıştırır
└── .github/workflows/   CI: her proje ayrı iş
```

| Proje | Teknoloji | Görevi |
| --- | --- | --- |
| `analysis/` | Python 3.12, pydantic, psycopg, scipy, shapely, osmium | Veriyi indirir, arşivler, hesaplar ve sonuçları tablolara yazar |
| `backend/` | Java 21, Spring Boot 4.1, Maven, Flyway, JdbcClient | Şemayı Flyway migration'larıyla kurar; sonuçları REST API olarak sunar |
| `frontend/` | Next.js 16, React 19, TypeScript | Sonuçları haritada ve tablolarda gösterir |

## Hızlı başlangıç (Docker)

Gerekenler: Docker (Mac'te Docker Desktop ya da Colima).

```bash
cp .env.example .env
docker compose up --build
```

Zamanlayıcı (`scheduler`) da açılır ve yangın verisini kendiliğinden güncel tutar
(bkz. [Otomatik güncelleme](#otomatik-güncelleme-d-083)).

- Site: http://localhost:13000
- API: http://localhost:18080/api/v1/system/status
- Sağlık: http://localhost:18080/actuator/health

Portlar bilerek yaygın olmayan numaralardır (13000, 18080), bilgisayarda çalışan başka projelerle
çakışmasın diye; `.env` içinden değiştirilebilir. Veritabanı hiç port açmaz.

Backend açılırken Flyway veritabanı şemasını kurar. Analiz motorunun şemayla uyumunu doğrulamak için:

```bash
docker compose run --rm analysis check-schema
```

## Veri indirme ve arşiv (Adım 2)

Tüm veriler önceden indirilir ve `analysis/data/raw/{kaynak}/{tarih}/` altında değiştirilmeden saklanır;
her dosya SHA-256 özetiyle `data_versions` tablosuna kaydedilir. Çalışma anında hiçbir dış
servise bağlanılmaz (Şartname Bölüm 11). Komutlar sistem çalışırken (`docker compose up`)
**ikinci bir terminalde** verilir:

```bash
docker compose run --rm analysis sources            # kaynakları ve nasıl alındıklarını listeler
docker compose run --rm analysis fetch geoboundaries worldcover copernicus_dem
docker compose run --rm analysis fetch osm          # ~600 MB, en uzun süren
docker compose run --rm analysis fetch firms        # TAYERS_FIRMS_MAP_KEY gerekir (.env)
```

| Kaynak | Ne | Nasıl doğrulanır |
| --- | --- | --- |
| `osm` | OpenStreetMap Türkiye (.osm.pbf) | Adres Geofabrik kataloğundan çözülür; MD5 kontrol edilir |
| `geoboundaries` | İl (ADM1) ve ilçe (ADM2) sınırları | Adres geoBoundaries API'sinden alınır |
| `worldcover` | ESA WorldCover 2021, 10 m arazi örtüsü | Çalışma alanını kesen 3° karolar |
| `copernicus_dem` | Yükseklik (GLO-30, yoksa GLO-90) | Çalışma alanını kesen 1° karolar; deniz karoları "eksik" |
| `firms` | NASA FIRMS yangın noktaları, **Türkiye geneli** (MODIS 2011+, VIIRS 2012+) | Yıl başına 73 istek tek CSV'de birleşir; parça parça devam eder |

- İndirme kesilirse aynı komut **kaldığı yerden devam eder**; tamamlanan dosya yeniden indirilmez.
- İçeriği değişmemiş bir dosya ikinci kez saklanmaz; yayımlandıktan sonra değişmeyen dosyalar
  (WorldCover, DEM karoları, kapanmış FIRMS yılları) bir kez indirilir.
- Bir kaynak alınamazsa diğerleri devam eder; sonunda alınamayanlar listelenir.
- Raster karolarının alanı `analysis/config/config.yaml` → `data_sources.study_bbox` (Sürüm 1a: Muğla ve çevresi);
  OSM, sınırlar ve FIRMS Türkiye genelidir (DECISIONS D-031, D-032).

Elle indirilen kaynaklar (programla alınamaz). TÜİK köy ve mahalle nüfusları MEDAS'tan iki
ayrı `.xls` olarak indirilir (büyükşehirlerde eski köyler "mahalle" dosyasındadır):

TÜİK'in bu tablolar için indirme adresi ya da API'si yoktur. İki dosyayı
`analysis/data/inbox/tuik/` klasörüne bırakmak yeterlidir: zamanlayıcı (`tuik-update`, günde bir)
arşive alır, veritabanına yükler, dosyayı `islendi/` altına taşır; `osm-update` illeri yeni
nüfuslarla yeniden eşleştirir (D-087). Sonuçlar her yıl şubat başında yayımlanır; 15 Şubat'tan
sonra yeni yıl girilmemişse `tayers jobs` bunu "hatalı" olarak, nereden indirileceğiyle gösterir.

```bash
cp ~/Downloads/<köy dosyası>.xls ~/Downloads/<mahalle dosyası>.xls analysis/data/inbox/tuik/
```

Elle içe aktarmak da mümkündür: `docker compose run --rm analysis import tuik /workspace/data/<dosya>.xls`.

`tayers sources` komutu TÜİK ve EFFIS dosyalarının nereden ve nasıl indirileceğini yazar.

İl/ilçe sınırları ve TÜİK kayıtları arşivden veritabanındaki kaynak tablolarına yüklenir (D-080).
Eşleştirme ve hesap komutları bunu kendiliğinden yapar: arşive yeni bir dosya gelince ilk komutta
tablo yenilenir. Elle görmek ya da zorlamak için:

```bash
docker compose run --rm analysis load-sources            # gerekirse yükler
docker compose run --rm analysis load-sources --force    # her durumda yeniden yükler
```

Sınır dosyasının TÜİK'ten farklı yazdığı il/ilçe adları yüklemede TÜİK adına çevrilir ("Adıyaman
merkez" → "Merkez"; özel durumlar `config.yaml → data_sources.geoboundaries.district_aliases`).
Kalan fark varsa komut uyarır ve hangi adın eşlenmesi gerektiğini yazar (D-081).

## Yerleşim eşleştirmesi (Adım 3)

TÜİK'teki her köy/mahalle, OpenStreetMap'teki konumuyla eşleştirilir; nüfus, hane tahmini ve
yerleşim alanıyla birlikte `settlements` tablosuna yazılır (Şartname Bölüm 7.1).

```bash
docker compose build analysis                         # ilk kez ya da kod değişince
docker compose run --rm analysis match-settlements    # config.yaml → study_area.provinces
```

İlk çalıştırmada Türkiye OSM dosyasından il kesilir (`analysis/data/processed/osm/`); sonraki çalıştırmalar
saniyeler sürer. Raporlar `analysis/reports/` altındadır:

| Dosya | İçerik |
| --- | --- |
| `matching_{il}.json` | Sayımlar, kabul durumu, kullanılan girdi dosyalarının özetleri |
| `unmatched_{il}.csv` | OSM'de bulunamayan TÜİK kayıtları |
| `fuzzy_review_{il}.csv` | Elle kontrol örneği: `dogru_mu` sütununa E/H yazın (kabul: hata < %5) |
| `unmatched_osm_{il}.csv` | TÜİK karşılığı olmayan OSM yerleri (inceleme için) |
| `urban_{il}.csv` | Kentsel sayılan mahalleler (OSM'de semt olarak işaretli eski köyler buradan ayıklanır) |

Komut, kırsal eşleşme oranı eşiğin (%90) altındaysa 20 koduyla çıkar.

## Çekirdek motor (Adım 4)

Her yerleşim için yol ağı üzerinden güvenli bölgeye kaç **bağımsız** çıkış olduğu (kenar- ve
düğüm-ayrık), tek kapanmayla yolu kesen kritik nokta ve kesimler, darboğaz kapasitesi ve Cova
tablosuna uygunluk hesaplanır; sonuç `settlement_access` tablosuna yazılır (Şartname Bölüm 7.2–7.4).

```bash
docker compose run --rm analysis compute-access   # önce match-settlements çalışmış olmalı
```

Raporlar: `analysis/reports/access_{il}.csv` (yerleşim başına), `access_{il}.json` (özet) ve
`access_check_{il}.csv` (bağımsız denetim, D-075: ham OSM'den sayılan sınır kesişimleriyle
karşılaştırma; "tutarsız" satırlar motor hatası demektir, "elle bakılmalı" satırlar uydu kontrolü
ister). Aynı dosyada `KONUM_KUSKULU` bayrağı merkezinde ne yol ne yapı izi olan noktaları (D-078), `kritik_yol`
sütunu da tek çıkışlı yerleşimi koparan yol parçasının OSM kimliğini ve koordinatını gösterir (D-077).
OSM noktası eski yerde kalmış yerleşimler `config.yaml → settlement_matching.location_overrides`
ile, gerekçe ve kaynak yazılarak düzeltilir (D-076). Yol ağı il bazlı saklanır (D-074); her il
yalnızca kendi sonuçlarını yeniler.
Muğla için yaklaşık 1,5 dakika sürer.

## Yangın modülü (Adım 5)

Her yerleşim için ormanla temas (1 km çevrede orman oranı ≥ %30 ya da sınıra 200 m'den yakın
orman), her bağımsız çıkışın ilk 5 km'sindeki 100 m'lik koridorun orman oranı, nüfus ÷ darboğaz
kapasitesi ve son 10 yıldaki FIRMS bitki örtüsü yangını tespitleri hesaplanır. Ormanla temaslı
yerleşimler **tahliye riski** puanı alır (0–100, mutlak ölçek, D-067): bağımsız çıkış sayısı
(azami 55), çıkış yollarının orman oranı (25), hane sayısına göre çıkış açığı (10), çevredeki orman
(5) ve geçmiş yangınlar (5) toplanır; sınıflar 0–20 Düşük, 20–40 Orta, 40–65 Yüksek, 65+ Çok
yüksek. Puanın dökümü `fire_exposure.risk_components` sütununda saklanır ve yerleşim sayfasında
gösterilir.

```bash
docker compose run --rm analysis import-fires     # FIRMS arşivini veritabanına yükler (değişiklik yoksa atlar)
docker compose run --rm analysis compute-fire     # önce compute-access çalışmış olmalı
```

Yangınlar VIIRS algılayıcısıyla sayılır (D-088, D-089): Suomi NPP uydusu 2018-04'e kadar, NOAA-20
sonrası; uydular toplanmaz. MODIS (2026 sonu kapanıyor) yalnızca arşivde, doğrulama için kalır.
Her uydunun verisi iki üründen birleşir (D-083): standart arşiv (SP, 2-3 ay gecikmeli, sanayi kaynaklarını
ayırır) ve hızlı ürün (NRT, ~3 saat gecikmeli). SP'nin bittiği günden sonrası NRT'den sayılır; aynı
gün iki kez sayılmaz. NRT'de sanayi ayrımı olmadığından SP'nin kalıcı sabit kaynak dediği noktalara
(1 km içinde en az 5 tespit; çoğu gaz bacası) 1 km'den yakın NRT tespitleri sayılmaz. İndirilecek yıllar ve aylar FIRMS'in
veri kapsamı yanıtından hesaplanır; ayarda yıl yazılmaz.

## Otomatik güncelleme (D-083)

`docker compose up -d` zamanlayıcıyı (`scheduler` servisi) da açar. Zamanlayıcı her dakika işlerin
vaktine bakar ve vakti geleni çalıştırır; elle komut gerekmez.

| İş | Aralık | Ne yapar |
| --- | --- | --- |
| `boundaries-update` | 168 saat | geoBoundaries il/ilçe sınırlarını indirir ve yükler; ad uyumu bozulursa hatalı kapanır |
| `tuik-update` | 24 saat | `data/inbox/tuik/` klasörüne bırakılan TÜİK dosyalarını işler; yeni yıl yayımlanıp girilmemişse uyarır |
| `osm-update` | 1 saat | OSM'i indirir (günde bir) → eski kopyaları siler → güncel olmayan illerde eşleştirmeyi ve çekirdek motoru yeniden çalıştırır; elle içe aktarılan TÜİK dosyası da burada işlenir |
| `fire-update` | 1 saat | FIRMS'ten yeni günleri indirir (süren dönem günde bir) → yangın tablosunu yükler → sonucu güncel olmayan her ilin yangın riskini yeniden hesaplar; değişmeyen adım atlanır |

- **Durum karşılaştırması:** her iş "arşiv ile tablo aynı mı, il sonucu bugünkü girdilerle aynı mı"
  diye bakar. Yarıda kalan bir çalışma bir sonrakinde kendiliğinden tamamlanır; çekirdek motor bir
  il için yeniden çalışınca o ilin yangın riski de bir sonraki turda yenilenir.
- **Kalite kapısı:** otomatik sonuç yayımlanmadan önce yayımlanmış olanla karşılaştırılır. İlde
  risk sınıfı değişen yerleşim %10'u, puanlanan yerleşim düşüşü %5'i, standart üründeki tespit
  düşüşü %2'yi, yerleşim sayısı değişimi %5'i ya da bağımsız çıkış sayısı değişen yerleşim %10'u
  aşarsa (ya da eşleşme oranı kabul eşiğinin altına düşerse) yeni sonuç yazılmaz, eskisi yerinde kalır ve iş "bekletildi" olarak
  kaydedilir (`config.yaml` → `automation.publish_gate`).
- **Zincir:** sınırlar → eşleştirme → çekirdek motor → yangın riski. Bir halka değişince (yeni yol,
  yeni sınır, yeni TÜİK dosyası, yeni yangın) sonrakiler kendiliğinden yenilenir (D-084).
- **Kesintisiz yayın:** yeniden eşleştirmede yerleşimlerin kimliği (sayfa adresi) değişmez; yeni
  sonuç hazır olana kadar eski sonuç görünür.
- **Bayatlık ve boşluk:** sayılan yangın verisinin son günü 10 günden eskiyse ya da standart arşiv
  ile hızlı ürün arasında gün kalırsa `fire-update` hatalı kapanır (kaynak hata vermeden durmuş
  ya da gecikmiş olabilir; D-086).
- **Saklama:** OSM Türkiye dosyasının (~650 MB) son 2 kopyası diskte kalır, öncekiler silinir
  (`automation.keep_copies`); kayıtları iz olarak kalır.
- **Hata:** iş "hatalı" kaydedilir, 2 saat sonra yeniden denenir; zamanlayıcı durmaz.
- **Kilit:** aynı iş iki yerde aynı anda çalışmaz (veritabanı danışma kilidi). Veritabanı iş
  sürerken yeniden başlarsa kilit kendiliğinden yeniden alınır (D-093).
- **Disk:** Docker diskinde ya da veri klasörünün diskinde 5 GB'tan az boş yer varsa iş
  başlatılmaz (`automation.min_free_disk_gb`); `tayers jobs` boş yeri gösterir. Her yeniden
  derlemeden sonra eski imaj kopyalarını silin: `docker image prune -f` (D-093).

```bash
docker compose logs -f scheduler                          # zamanlayıcının günlüğü
docker compose exec scheduler tayers jobs                 # süren iş, son çalışma, gerekçe, sonraki vakit
docker compose exec -d scheduler tayers run-job osm-update   # vaktini beklemeden, arka planda çalıştır
docker compose exec scheduler tayers run-job fire-update --approve  # bekletileni inceledikten sonra yayımla
```

Raporlar: `analysis/reports/fire_{il}.csv` (yerleşim başına, `durum` sütunuyla) ve `fire_{il}.json`.
Puan mutlaktır: bir yerleşimin puanı başka iller eklenince değişmez. Blok puanları `config.yaml` →
`risk_score.points` içindedir ve doğrulama olaylarına bakılmadan belirlenmiştir.

> Veritabanı imajı `backend/docker/db/Dockerfile` ile yerelde derlenir (PostgreSQL 16 + PostGIS 3) ve hem Intel
> hem Apple Silicon üzerinde çalışır. Resmî `postgis/postgis` imajı Apple Silicon'da çalışmadığı
> için kullanılmaz (DECISIONS D-024).

### Colima kullanıyorsanız

Colima varsayılan olarak sanal makineye 2 GB bellek verir; Türkiye OSM dosyasından il kesmek
(`match-settlements`) için bu yetmez. Bir kez şu komutla 4 GB verin (ayar kalıcıdır):

```bash
colima stop && colima start --memory 4
```

Colima'nın Docker soketi `/var/run/docker.sock` değil, kendi klasöründedir. Testcontainers
(backend entegrasyon testleri) onu ancak şu ayarlarla bulur; `~/.zshrc` dosyasına ekleyin:

```bash
export DOCKER_HOST="unix://${HOME}/.colima/default/docker.sock"
export TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE=/var/run/docker.sock
```

Bu ayarlar olmadan entegrasyon testleri hata vermez, **atlanır** (`Skipped: 3`).
`docker compose` için BuildKit/buildx gerekmez; isterseniz `brew install docker-buildx` ile
daha hızlı derleyiciye geçebilirsiniz.

## Harita ve yerleşim sayfası (Adım 6)

| Sayfa | Adres |
| --- | --- |
| Hesaplanmış iller | http://localhost:13000/ |
| İl haritası (arama, ilçe / risk / çıkış süzgeçleri) | http://localhost:13000/harita/mugla |
| Yerleşim sayfası | http://localhost:13000/yerlesim/mugla/datca/mesudiye |
| Lisans atıfları | http://localhost:13000/lisanslar |
| Sistem durumu (menüde yok, yalnızca işletim) | http://localhost:13000/durum |

Harita altlıksızdır (D-061): ilçe sınırları, ana yollar ve risk sınıfına göre renklenmiş, nüfusa
göre büyüyen yerleşim noktaları. Yerleşim sayfası her bağımsız çıkışı ayrı renkte, kritik
kavşak/yol parçalarını kırmızı ve son 10 yıldaki yangın tespitlerini turuncu gösterir (dokununca
tarih); elle kontrol için uydu görüntüsü bağlantısı verir. Arayüzde veri kaynağı ya da altyapı adı
geçmez; lisansların zorunlu kıldığı atıflar dışında (D-064).

Backend API'si (JSON, Türkçe hata mesajlı):

```
GET /api/v1/provinces
GET /api/v1/provinces/{il}/map
GET /api/v1/provinces/{il}/roads          (application/geo+json)
GET /api/v1/settlements/{il}/{ilce}/{ad}
```

Aynı ilçede adı aynı olan yerleşimlerin adresine kimlik eklenir (`ikizce-4526`, D-059).

## Yerel geliştirme

Her proje kendi klasöründe, kendi aracıyla çalışır (ortak Makefile yoktur). CI aynı komutları çalıştırır.

**Analiz (Python)**

```bash
cd analysis
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
ruff format --check . && ruff check .   # biçim + lint
mypy                                    # strict tip denetimi
lint-imports                            # mimari kurallar (katmanlar ve özellik dilimleri)
pytest --cov                            # testler (≥ %90 kapsama)
```

**Backend (Spring Boot)**

```bash
cd backend
./mvnw verify            # derleme, birim testleri, ArchUnit, Testcontainers migration testi
./mvnw spring-boot:run   # API'yi yerelde çalıştırır (veritabanı portu açık olmalı)
```

Maven kurulu olmasa da `./mvnw` ilk çalıştırmada doğru Maven sürümünü indirir. Entegrasyon testleri
Docker yoksa atlanır.

**Frontend (Next.js)**

```bash
cd frontend
npm ci
npm run check    # tsc, ESLint (katman kuralları dahil), Prettier, Vitest
npm run dev      # http://localhost:3000
```

Python entegrasyon testleri ve yerelde çalışan backend gerçek bir veritabanı ister. Veritabanı
varsayılan olarak bilgisayara port açmaz (başka PostgreSQL'lerle çakışmasın diye); açmak için:

```bash
docker compose -f docker-compose.yml -f backend/docker/db/compose.db-port.yml up -d db
export TAYERS_TEST_DB_DSN=postgresql://tayers:tayers_dev_only@localhost:55432/tayers
```

## Analiz motoru komutları

```bash
tayers validate-config   # analysis/config/config.yaml dosyasını doğrular
tayers check-schema      # veritabanı şemasının uyumunu doğrular
tayers load-sources      # sınırları ve TÜİK kayıtlarını veritabanına yükler (D-080)
tayers match-settlements # TÜİK–OSM yerleşim eşleştirmesi (Adım 3)
tayers compute-access    # bağımsız çıkış ve kritik nokta hesabı (Adım 4)
tayers import-fires      # FIRMS geçmiş yangınlarını yükler (Adım 5)
tayers compute-fire      # yangın maruziyeti ve risk puanı (Adım 5)
tayers scheduler         # otomatik güncelleme: vakti gelen işleri sürekli çalıştırır (D-083)
tayers jobs              # zamanlanmış işlerin durumu
tayers run-job İŞ        # bir işi hemen çalıştırır (--approve: kalite kapısını bu kez atla)
```

Çıkış kodları: 0 başarılı · 2 hatalı kullanım · 10 şema uyumsuz · 20 beklenen hata · 30 sonuç kalite
kapısında bekletildi · 70 yazılım hatası.

## Çalışma kuralları

1. Şartname Bölüm 14'teki sıra izlenir; bir adımın kabul kriterleri sağlanmadan sonrakine geçilmez.
2. Çekirdek motor afetten bağımsızdır; afetler ayrı modüldür.
3. Çalışma anında hiçbir harici servise bağlanılmaz.
4. Şemayı yalnızca backend'deki Flyway değiştirir; çalışmış bir migration asla düzenlenmez.
5. Varsayımlar `docs/DECISIONS.md` dosyasına yazılır.
6. Kullanıcıya görünen metinler Türkçedir; sonuçlar kesin hüküm olarak sunulmaz.

## Git

Depo GitHub üzerinde tek depo (monorepo) olarak tutulur; büyük veri ve raporlar `.gitignore` ile dışarıda kalır.

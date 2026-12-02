# Mimari

Ayrıntılı gerekçe: [DECISIONS.md](DECISIONS.md); proje şartnamesi, Bölüm 6.

## Üç proje, tek yönlü akış

```
analysis/data (yerel arşiv)
      │  yalnızca okur
      ▼
analysis/ (Python, toplu iş) ──yazar──▶ PostgreSQL + PostGIS ◀──okur── backend/ (Spring Boot)
                                              ▲                              │ REST /api/v1
                     şemanın tek sahibi: Flyway (backend)                  ▼
                                                                     frontend/ (Next.js)
```

| Proje | Tek görevi | Yapmadığı |
| --- | --- | --- |
| `analysis/` | Veriyi indirmek, arşivlemek, hesaplamak, sonuç tablolarına yazmak | HTTP sunmaz, şemayı değiştirmez |
| `backend/` | Şemayı kurmak (Flyway) ve hesaplanmış sonuçları REST API olarak sunmak | Hesap yapmaz, dış servise bağlanmaz |
| `frontend/` | Sonuçları göstermek | Veritabanına bağlanmaz; yalnızca REST API'yi çağırır |

- Ziyaretçi istekleri hiçbir zaman analiz motoruna ya da dış servise gitmez.
- Analiz motoru açılışta şema sürümünü kontrol eder (`tayers check-schema`); beklediği sürüm
  değilse durur. Şema değişikliği yalnızca backend'de yeni bir `V{n}__*.sql` ile yapılır.

## Ortak ilkeler

- Bağımlılık yalnızca içeri akar (Clean Architecture / Hexagonal). **Domain** saf koddur:
  çerçeve, veritabanı, HTTP bilmez.
- **Özelliğe göre dilimleme**: kod önce iş özelliğine (ör. `settlements`, `access`), sonra
  katmana ayrılır. Dilimler birbirini yalnızca izin verilen yönde bilir.
- **Portlar** küçük ve tek amaçlıdır (Interface Segregation); dış dünya portların arkasındadır
  (Dependency Inversion) ve testlerde sahteleriyle değiştirilir.
- **Composition root** tektir: somut sınıflar yalnızca orada oluşturulur.
- Kurallar elle değil, **araçla** denetlenir; ihlal CI'ı kırar.
- Kullanıcıya görünen metin Türkçe, kod ve adlar İngilizcedir.

## analysis/ — özellik dilimli Clean Architecture

```
tayers_analysis/
├── shared/       ortak çekirdek: geo türleri, hatalar, ayar şeması, ortak portlar, DB bağlantısı
├── archive/      veri kaynakları, indirme, arşiv kaydı (Adım 2)
├── sources/      kaynak tabloları: arşivdeki sınır ve TÜİK dosyalarını veritabanına yükler (D-080)
├── settlements/  TÜİK–OSM eşleştirmesi, yerleşim alanı (Adım 3)
├── access/       yol grafı, bağımsız çıkışlar, kritik nokta, güvenli bölge, Cova (Adım 4)
├── fire/         ormanla temas, çıkış koridorları, geçmiş yangınlar, risk puanı (Adım 5)
├── automation/   zamanlayıcı ve zamanlanmış işler; kullanım senaryolarını sırayla çağırır (D-083)
└── cli/          komutlar ve composition root (composition.py)
```

Her dilimin içinde `domain/` → `application/` (kullanım senaryoları + portlar) → `infrastructure/`
(portların PostGIS, dosya, HTTP, osmium, scipy uygulamaları) vardır.

`lint-imports` (import-linter) şunları zorlar:

1. Dilim yönü: `cli` → `automation` → `access` | `settlements` | `fire` → `sources` → `archive` →
   `shared`. Aynı satırdaki
   dilimler birbirini bilmez: yangın modülü çekirdek motorun sonuçlarını kodundan değil
   veritabanından (`settlement_access`, `settlement_exit_paths`) okur; çekirdek motor afetten
   bağımsız kalır.
2. Her dilimde `infrastructure` → `application` → `domain`.
3. `settlements`, `access` ve `fire`, `archive.infrastructure` ve `sources.infrastructure`'ı
   bilemez (yalnızca portlarını). `automation` hiçbir dilimin altyapısını bilmez; işleri
   kullanım senaryolarından kurulur, somut bağlantı `cli/composition.py`'dedir.
4. `domain` hiçbir dış kütüphaneyi (pydantic, yaml, psycopg, httpx, shapely, osmium, numpy,
   scipy, rasterio, xlrd) içe aktaramaz; `application` G/Ç kütüphanelerini aktaramaz (yalnızca
   ayar şeması için pydantic serbesttir, D-003).

Veri üç katmanda durur (D-080): **arşiv** (indirilen ham dosyalar, diskte; `data_versions`
özetleri tutar) → **kaynak tabloları** (`source_boundaries`, `source_tuik_settlements`; Türkiye
geneli, `source_loads` hangi dosyalardan yüklendiklerini SHA-256 ile tutar) → **sonuç tabloları**
(`settlements`, yol ağı, `settlement_access`, `fire_exposure`). Eşleştirme ve hesaplar sınırları ve
TÜİK kayıtlarını dosyadan değil kaynak tablolarından okur; başlarken `SourceGuard` portuyla
arşivde yüklenmemiş dosya olup olmadığına bakar ve gerekirse tabloyu kendisi yeniler. Uydu
raster verisi (orman, yükseklik) dosya olarak kalır.

Otomatik güncelleme (D-083) aynı ilkeyle çalışır: zamanlayıcı her işte olay değil durum karşılaştırır
(arşiv ↔ tablo, girdiler ↔ il sonucu) ve yalnızca farklı olanı yeniden üretir. Otomatik sonuç
yayımlanmadan önce aynı veritabanı işleminin içinde kalite kapısından geçer; geçemezse işlem geri
alınır, yayımlanmış sonuç yerinde kalır.

Ağır hesap (maksimum akış) `NetworkSolver` portunun arkasındadır: domain'de saf Python başvuru
uygulaması, infrastructure'da scipy uygulaması; ikisi aynı testlerden geçer.

## backend/ — katmanlı Clean Architecture (Spring Boot)

Tek Maven projesi; katmanlar doğrudan `src/main/java/tr/tayers/` altındadır:

```
tr/tayers/
├── TayersApplication.java
├── domain/                 iş çekirdeği – Spring, JDBC, HTTP bilmez
│   ├── model/              SystemStatus, SchemaVersion, DataSourceSnapshot
│   └── repository/         SchemaVersionRepository, DataSourceRepository (yalnızca arayüz)
├── application/            kullanım senaryoları
│   ├── service/            SystemStatusService (arayüz) + SystemStatusServiceImpl (@Service)
│   └── dto/                SystemStatusDto, DataSourceDto (API sözleşmesi)
├── infrastructure/         dış dünya
│   ├── persistence/        FlywaySchemaVersionRepository, JdbcDataSourceRepository (@Repository)
│   └── config/             ClockConfig
└── presentation/           REST katmanı
    ├── controller/         SystemStatusController (@RestController)
    ├── exception/          GlobalExceptionHandler (RFC 9457 Problem Details)
    ├── config/             WebConfig (CORS), CorsProperties
    └── ApiPaths.java       /api/v1/... yol sabitleri
```

İstek akışı: `Controller` → `Service` arayüzü → `ServiceImpl` → domain `Repository` arayüzü →
altyapıdaki `@Repository` uygulaması → PostgreSQL. Yanıt DTO olarak döner; domain modeli
katman dışına çıkmaz.

`ArchitectureTest` (ArchUnit) şunları zorlar:

- presentation → application → domain ← infrastructure; ters yönde ya da katman atlayarak erişim yok
  (controller repository'yi, altyapı servisi göremez).
- domain yalnızca Java'ya bağımlıdır; application yalnızca `@Service` ve `@Transactional` bilir.
- `domain.repository` yalnızca arayüzdür; `@Repository`, `@Service`, `@RestController` sınıfları
  kendi paketlerindedir ve ad sonekleri tutarlıdır; controller somut `ServiceImpl`'i bilmez.

Şema yalnızca `src/main/resources/db/migration/V{n}__*.sql` ile değişir; çalışmış bir migration düzenlenmez.

## frontend/ — özellik dilimli Next.js

```
src/
├── app/         Next.js rotaları (composition root; sayfalar özellikleri birleştirir)
│   ├── harita/[il]                 il haritası
│   ├── yerlesim/[il]/[ilce]/[ad]   yerleşim sayfası
│   ├── harita-veri/[il]/yollar     ana yol GeoJSON vekili (backend adresi tarayıcıya açılmaz)
│   └── durum                       sistem durumu
├── features/    <özellik>/{domain, application, infrastructure, ui} + index.ts (genel API)
│                settlement-map, settlement-detail, system-status
├── shared/      assessment (risk sınıfı, renkler), map (altlık stili, MapLibre yükleyici,
│                geometri), config, http, lib (Result türü)
└── testing/     test yardımcıları (MapLibre taklidi, örnek veriler); kapsama dışında
```

MapLibre yalnızca tarayıcıda, dinamik `import()` ile yüklenir; worker dosyası `public/vendor/`'dan
sunulur (D-062). Harita bileşenleri jsdom'da `testing/fakeMaplibre.ts` ile test edilir.

ESLint `no-restricted-imports` kuralları: özellikler birbirinin içine değil yalnızca `index.ts`'ine
erişir; `domain` hiçbir şeyi, `application` yalnızca `domain`'i içe aktarır.

## Yeni bir özellik eklemek (örnek: Adım 5, yangın)

1. `analysis/src/tayers_analysis/fire/{domain, application, infrastructure}` dilimi; import-linter
   sözleşmesine dilim olarak eklendi; komutlar `cli/commands/fire.py`, bağlantı `cli/composition.py`.
2. Şema gerekiyorsa `backend/src/main/resources/db/migration/V{n}__*.sql` ve
   `analysis/config/config.yaml` → `expected_schema_version`.
3. Backend'de her katmana ekleme: `domain/model/FireExposure`, `domain/repository/FireExposureRepository`,
   `application/service/FireExposureService(+Impl)`, `application/dto/FireExposureDto`,
   `infrastructure/persistence/JdbcFireExposureRepository`, `presentation/controller/FireExposureController`.
4. Frontend'de `features/fire-exposure/` ve onu kullanan rota.

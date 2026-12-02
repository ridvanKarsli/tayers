# Muğla çıkış sayılarının kontrolü (31 Ekim 2026)

617 yerleşimin tamamı için çekirdek motorun bağımsız çıkış sayısı, motoru **kullanmayan** iki
ayrı yöntemle karşılaştırıldı. Satır satır sonuç: `mugla_cikis_kontrolu_2026-10-31.csv`
(`bayraklar` sütunu). Bu kontrolde kullanılan tek seferlik betikler sonradan `compute-access`
komutunun içine alındı (D-075): her il hesabı artık `access_check_{il}.csv` üretir. Farklı
hedef tanımlarıyla networkx karşılaştırması (2. tur) tek seferlikti, kodda tutulmadı.

## Yöntem

1. **Ham OSM sayımı.** Geofabrik Türkiye dosyası doğrudan okundu; her yerleşim alanının
   sınırını kesip dışarı çıkan `highway` yolları sayıldı (ana: track/service dışı; tali:
   track/service). Alanın 500 m çevresindeki binalar da ayrıca sayıldı.
2. **Bağımsız akış hesabı.** Şüpheli yerleşimlerde düğüm-ayrık yol sayısı networkx ile, motorun
   güvenli bölge tanımı yerine daha gevşek hedeflerle ("≥2/5/10 km uzaktaki herhangi bir yol /
   ana yol") yeniden hesaplandı.
3. Tutarlılık kuralları: motor sayısı alanı terk eden yol sayısından büyük olamaz; tek çıkış
   diyen yerde ≥3 ana yol çıkıyorsa, çok çıkış diyen yerde ≤1 yol çıkıyorsa bakılır.

## Bulgular

| Bulgu | Sayı | Sonuç |
| --- | --- | --- |
| OSM'de 500 m içinde 3'ten az bina olan yerleşim | 347 (motor: 355) | OSM kırsal bina verisi gerçekten seyrek; hata değil. Bu yerleşimlerin alanı 300 m'lik dairedir. |
| 3–9 binanın zarfından çizilmiş, 5 ha'dan küçük "alan" | 46 | Köyü temsil etmiyor (ör. Güneşli 1.480 kişi → 2 ha; Milas Firuzpaşa 1.025 kişi → 0,2 ha). **Düzeltildi (D-068).** |
| İçinde hiç yol düğümü olmayan alan → çıkışlar tek bir "en yakın düğüm"den sayılmış | 50 | Sayı o düğümün seçimine bağlı: İnlice'de kavşak düğümü 3, 80 m ötedeki düğüm 1 veriyor. **D-068 ile büyük ölçüde giderildi** (çekirdek daire düğümleri içeri alır); 300 m içinde hiç yol olmayan ~30 mezra kalır. |
| Motor sayısı alanı terk eden yol sayısından büyük | 58 | Hepsi yukarıdaki iki gruptan; D-068 sonrası yeniden sayılacak. |
| Tek çıkış denen ama ≥3 ana yol çıkan yerleşim | 29 | Örneklenen 14'ünde gevşek hedeflerle de düğüm bağlantılılığı 1 (Akkaya, Karahayıt, Baharlı, Çaltılar, Faralya, Ekincik, Mesudiye…): çıkan yollar aynı kavşakta birleşiyor ya da çıkmaz; **motor doğru**. İstisna: Datça Emecik (aşağıda). |
| Çok çıkış denen ama ≤1 yol çıkan | 28 | Tamamı küçük alan / tek düğüm grubu (D-068). |
| Yalnızca track/service üzerinden çıkış | 7 | Kastabos, Dereköy, Gırdev ve Ilgın yaylaları gibi; sayı doğru ama yollar stabilize. Sayfada yol sınıfı gösterilmeli (açık konu). |
| Yol ağına bağlanamayan | 3 | Dirsek, Ilgın Yaylası (+1): OSM'de yol yok; "değerlendirilemedi" doğru. |
| Çıkış yolu uzunluğu > 40 km | 322 yerleşimde en az bir yol | Akış ayrıştırmasının k. yolu en kısa yol değildir (Köyceğiz'de 171 km'lik "çıkış"). Sayı doğru, gösterilen uzunluk yanıltıcı (açık konu). |

### Güvenli bölge tanımının etkisi

Datça **Emecik**: motor 1 çıkış; gevşek hedeflerle 2–3. D400 üzerinden doğuya (Marmaris yönü)
30 km boyunca güvenli bölge tanımına uyan yer yok (orman + yalnız trunk/primary/secondary'ye bağlı
olma şartı), bu yüzden doğu yönü sayılmıyor. Benzer biçimde Menteşe **Akkaya**'nın güneybatısındaki
tarım alanı yalnızca tertiary yolla bağlı olduğundan güvenli bölge sayılmıyor. Bunlar motor hatası
değil, Şartname 7.2/4-5'teki tanımın sonucu; tanımın gevşetilip gevşetilmeyeceği karar bekliyor.

### Uydu görüntüsüyle kontrol

Bu belge yol ağı verisini (OSM) kontrol eder; OSM'de olmayan bir yolu bulamaz. 30 yerleşimin
uydu görüntüsüyle elle kontrolü (Sürüm 1a kabulü) hâlâ yapılmalıdır; yerleşim sayfasındaki
"Uydu görüntüsünde aç" bağlantısı bunun içindir.

## Yapılanlar

- D-068: alan kuralı değişti (`footprint_min_buildings` 3→10; zarf, noktanın 200 m'lik çekirdek
  dairesiyle birleştirilir). Muğla için `match-settlements`, `compute-access` ve `compute-fire`
  yeniden çalıştırılmalı; sonra bu kontrol yinelenmeli.

## 2. tur (D-068 sonrası, aynı gün)

`match-settlements` → `compute-access` → `compute-fire` yeniden çalıştırıldı; ham OSM sayımı
yeni alanlarla yinelendi (`exits_check_v3.csv`). Sayım artık yolun **sınırı kaç kez kestiğini**
sayar (köyün içinden geçen tek bir yol iki çıkış sağlar; 1. turdaki "yol sayısı" bunu
kaçırıyordu).

- Çıkış sayısı 617 yerleşimin 36'sında değişti (33 arttı, 3 azaldı); tek çıkışlı 84 → 78.
  Değişenler beklenen grup: Milas Firuzpaşa-Gazipaşa 1→9, Bodrum Gümüşlük 1→3, Datça Karaköy
  1→4, Milas Çamovalı 1→5, Yatağan Bozarmut 2→7, Seydikemer Güneşli 4→2 (bağımsız hesapla aynı).
- 5 ha altı alan kalmadı (46 → 0).
- Tutarlılık: 614 değerlendirilen yerleşimin **607'sinde** motor sayısı ≤ sınır kesişimi.
  Kalan 7: Sek ve Çalkayık Yaylası (300 m içinde yol yok; 1 km'deki en yakın düğüm, sayı 1),
  Ula Çiçekli (yol yok, 1 km'deki kavşak 3 veriyor: güvenilmez) ve Köyceğiz Pınar, Milas Çallı,
  Milas Pinar, Ula Çörüş (daireden düğümsüz bir yol geçiyor; motor 1 km'deki kavşaktan saymış).
  Son dördü için **D-069** uygulandı; yeniden hesap gerekir.
- "Tek çıkış ama ≥3 ana yol" 29 → 23; 1. turda doğrulanan tek çıkışlılar (Akkaya, Karahayıt,
  Faralya, Mesudiye, Çaltılar, Baharlı) değişmedi. Köyceğiz Ekincik 1 → 2 oldu: ikinci "çıkış"
  97 km'lik, track'ten geçen bir yol; sayı teknik olarak doğru, yol sınıfı uyarısı açık konu.

## 3. tur (D-069 ilk hâli, aynı gün)

Uç düğümleri kaynak almak tek başına yanlış yöne gitti: 16 yerleşim değişti ve bazıları şişti
(Bodrum Kemer 2→4, Yeniköy (Karaova) 1→4, Milas Pinar 3→4) — OSM sınır kesişimi 2 iken. Sebep:
alan dışındaki bir kavşak kaynak olunca akış hesabında kaynaklar sınırsız kapasiteli olduğundan
kavşağın her kolu ayrı çıkış sayılıyordu. D-069 tamamlandı: alan dışından seçilen kaynaklar
birim düğüm kapasitesinde kalır (test: `test_sources_outside_the_settlement_keep_unit_capacity`).
Yeniden hesap gerekir; beklenti, 16 yerleşimin çoğunun 2. tur değerine ya da kesişim sayısına
dönmesidir.

## 4. tur (D-069 tamamlanmış hâli) — sonuç

`compute-access` + `compute-fire` yeniden çalıştırıldı. 2. tura göre 12 yerleşim değişti; 3. turda
şişenlerin hepsi geri geldi ve **615 değerlendirilen yerleşimin tamamında motor sayısı ≤ ham OSM
sınır kesişimi** (tek istisna Ula Çiçekli: 300 m içinde yol yok, 1 km'deki en yakın düğümden
1 çıkış; muhafazakâr).

| Yerleşim | 2. tur | 3. tur | 4. tur | OSM kesişim |
| --- | --- | --- | --- | --- |
| Köyceğiz Pınar (3.573 kişi) | 3 | 3 | 2 | 2 |
| Milas Çallı / Pinar, Ula Çörüş | 3 | 3–4 | 2 | 2 |
| Bodrum Kemer / Yeniköy (Karaova) | 2 / 1 | 4 / 4 | 2 / 2 | 2 |
| Kavaklıdere Nebiler, Menteşe Karacaören, Kavaklıdere Güymen | 1 | 2–3 | 2 | 6 / 6 / 2 |
| Menteşe Yaraş, Ula Esentepe, Köyceğiz Ahlatburnu | 3 / 3 / 1 | 6 / 5 / 5 | 4 / 3 / 3 | 4 / 4 / 4 |

Son durum (Muğla, 617 yerleşim): değerlendirilen 615, tek çıkışlı 74, Cova açığı 108;
tahliye riski Düşük 191 / Orta 174 / Yüksek 175 / Çok yüksek 66.

Kalan açık konular: güvenli bölge tanımı (Emecik, Akkaya), çıkış uzunluğu/sınıfı gösterimi,
30 yerleşimlik uydu kontrolü.

## 5. tur (D-070 tertiary + D-071 rota + D-073 birleşik hedefler)

D-070 tek başına tek çıkışlıyı 74'ten 84'e çıkarmıştı (kademeler birbirini dışladığı için,
3. tur hatası gibi bir tanım hatası); D-073 ile hedef kümesi birleşince: **52 yerleşim arttı,
hiçbiri azalmadı**, hepsi OSM kesişim sayısının altında; tek çıkışlı yine 74. Artanlar ağırlıkla
ilçe merkezi mahalleleri (Ortaca, Fethiye, Milas, Marmaris Armutalan 2→10): köy yoluyla bağlı
açık alanlar hedef oldu. Akkaya, Emecik, Mesudiye, Faralya, Karahayıt 1'de kaldı; Akkaya'nın
güneybatı yolu için varsayımım doğrulanmadı (o yön ya `unclassified` ya da 500 m çevresi %20'den
fazla ormanlı); bağımsız sayımla tutarlı olduğu için olduğu gibi bırakıldı.

### Rota uzunlukları (D-071 sonrası)

2.491 çıkış rotası: ortanca 19,9 km → **4,7 km**; %90'ı 57,8 km → **18,4 km**; en uzun 171,8 km
→ **62,3 km**; 40 km'yi aşan 618 → **20** (hepsi yarımada/orman içi, ör. Köyceğiz Otmanlar
37/41 km). Örnek: Fethiye Göcek'in altı çıkışı 28–137 km yerine 13–15 km. Puan dağılımı:
Düşük 203 / Orta 177 / Yüksek 161 / Çok yüksek 65.

## Uydu kontrolü (Sürüm 1a kabul adımı, 30 rastgele yerleşim)

Her yerleşim, merkez koordinatında Google Haritalar uydu görüntüsünde (yaklaşık 6 km genişlik) incelendi:
görünen yol yönleri sistemin bağımsız çıkış sayısıyla karşılaştırıldı. Sonuçlar
`uydu_kontrolu_2026-10-31.csv` dosyasının `cikis_dogru_mu` ve `not` sütunlarında.

| Sonuç | Sayı |
|---|---|
| Uyuyor | 22 |
| Uymuyor (açık yanlış) | 0 |
| Emin değilim | 8 |

Kabul ölçütü (en az 27/30 "uyuyor") **karşılanmadı**. Açıkça yanlış bir çıkış sayısı bulunmadı; belirsiz 8 yerleşimin nedenleri:

- **Tanım gereği (2):** Emecik (D400'ün doğu kolu 30 km içinde güvenli bölgeye varmıyor), Baharlı
  (D330'a tek kavşakla bağlı; kavşaktan sonra iki yön var ama düğüm-ayrık tanımında tek çıkış).
- **Yolun türü uydudan seçilemiyor (4):** Karaçam, Esençay, Çökek, Çandır (Köyceğiz/Milas): ek yolların asfalt mı,
  toprak mı olduğu bu ölçekte anlaşılmıyor.
- **İl sınırı etkisi (1):** Akkovanlık: kuzeybatı yolu Aydın'a gidiyor; komşu ilin yol ağı henüz yüklü değil.
- **Konum kuşkusu (1):** Yeşilbağcılar: merkez noktası linyit ocağı kenarına düşüyor; mahallenin yerleşik alanı
  kuzeydoğuda. Nokta ve ayak izi ayrıca kontrol edilmeli.

Belirsizlerin 3'ü (Emecik, Karaçam, Baharlı) otomatik denetimin (D-075) "elle bakılmalı" listesinde zaten yer alıyor.
Bu, denetimin şüpheli yerleri yakaladığını gösteriyor. Ekiztaş başta belirsizdi; ham OSM denetimi yalnız 1 ana yol
bulduğu için "uyuyor" sayıldı.

Sonraki adım: belirsiz 8 yerleşime yakın ölçekte (yaklaşık 1 km) ve sokak görüntüsüyle bakmak; Akkovanlık için komşu il
ağı yüklendikten sonra yeniden hesaplamak; Yeşilbağcılar için merkez noktasını düzeltmek.

### Belirsizlerin çözümü (aynı gün, 2. aşama)

Her belirsiz yerleşimde merkez noktasının 700 m çevresinden çıkan bütün OSM yolları sınıf ve yüzey
bilgisiyle listelendi (motorun grafından bağımsız), gerekenlere yakın ölçekte (~1,5 km) uydudan
bakıldı ve motorun kenar-ayrık çıkış / kritik yol sayıları okundu.

| Yerleşim | Sonuç | Kanıt |
|---|---|---|
| Karaçam | Uyuyor | 1 tertiary + 2 track; toprak yollar bağımsız rota vermiyor |
| Esençay | Uyuyor | 1 tertiary + 1 track |
| Akkovanlık | Uyuyor | Doğu ve güneybatıda tertiary, kuzeybatı yolu track. İl sınırı etkisi yok: kesit 30 km dışa uzanıyor |
| Çandır (Milas) | Uyuyor | Kuzey yolu köyün hemen dışında iki kola ayrılıyor; ortak kavşak tek nokta → 2 çıkış doğru |
| Yeşilbağcılar | **Konum hatası** | Köy maden yüzünden ~2,4 km taşınmış; OSM noktası eski yerde. D-076 ile düzeltildi, yeni nokta uyduda doğrulandı |
| Emecik, Baharlı, Çökek | Bekliyor | Motor: kenar-ayrık 1, tek kritik yol. Yeri bir sonraki çalıştırmada `access_check_mugla.csv` → `kritik_yol` (D-077) |

Güncel sayım: **26 uyuyor, 1 uymuyor (düzeltildi), 3 bekliyor.** Bekleyen üçü uyarsa 29/30 ile
kabul ölçütü (≥27) sağlanır.

Bu turdan çıkan sistemsel iyileştirmeler:

- **D-076 konum düzeltmeleri:** OSM'deki eski yerleşim noktaları kaynaklı, sürümlü ayar kaydıyla
  düzeltilir; 10 km'den fazla kayma hata verir.
- **D-077 konum denetimi:** merkezde yerleşim yolu olmayan nokta `KONUM_KUSKULU` bayrağı alır.
  Muğla'da 12 yerleşim (çoğu yayla ve ören yeri; nüfuslu olanlar: Dereköy 747, Çatak 416, Çiçekli
  123, Sek 48). Bina sayısı bu iş için kullanılamaz: 617 yerleşimin 416'sında OSM'de 10'dan az bina var.
- **D-077 kritik yol yeri:** tek çıkışlı her yerleşimde "hangi yol kapanırsa kopar" sorusunun
  cevabı OSM yol kimliği ve koordinatıyla raporda; elle doğrulama tek tıka iner.

### Sonuç (yeniden hesap sonrası, 3. aşama)

`match-settlements` + `compute-access` + `compute-fire` config 2026.10.8 ile yeniden çalıştırıldı:

- Yeşilbağcılar yeni yerinde (2.416 m kayma) **3 çıkış** aldı (eski noktada 1). Tek çıkışlı yerleşim 74 → 73.
- `KONUM_KUSKULU` tam öngörülen 12 yerleşime düştü; "elle bakılmalı" 28 → 32.
- Kritik yol sütunu bekleyen üç yerleşimi kapattı:

| Yerleşim | Kritik yol | Uydu kararı |
|---|---|---|
| Emecik | way/912553499 (D400), 2,7 km batı | Doğu kolu 20 km'yi aşan kesintisiz ormanlık dağ yolu; açık araziye tek bağımsız yol batı. Uyuyor |
| Baharlı | way/515353642 (tertiary), 0,3 km batı | Kuzeydeki bölünmüş D330'a köyden doğrudan geçiş yok; bağlantı batıdaki tek parça. Uyuyor |
| Çökek | way/1007279435 (stabilize), 0,7 km KKB | Doğu ve güney kolları ormanlık dağ yolları. Uyuyor (orta güven) |

**Kabul: 30 yerleşimden 29'u uyuyor, 1'i konum hatası (bulundu, düzeltildi). Ölçüt (≥27) sağlandı.**

## Konum kuşkusu incelemesi (D-077 → D-078)

D-077'nin ilk kuralı (merkezin 300 m çevresinde toprak/servis dışı yol yok) 12 yerleşimi işaretledi.
Her biri için OSM'deki yer etiketi, en yakın konut alanı ve yol, 500 m içindeki bina sayısı ve aynı
adlı başka nesneler çıkarıldı; nüfuslu olanlara uydudan bakıldı.

| Yerleşim | Nüfus | Bulgu | Sonuç |
|---|---|---|---|
| Dereköy (Seydikemer) | 747 | Uydu: taraçalı tarlalar arasında dağınık köy, yoğun toprak yol ağı; OSM'de bina yok | Konum doğru, yanlış alarm |
| Çatak (Seydikemer) | 416 | 500 m içinde 46 bina | Konum doğru, yanlış alarm |
| Çiçekli (Ula) | 123 | Konut alanı noktaya 13 m | Konum doğru, yanlış alarm |
| Sek (Milas) | 48 | Uydu: nokta linyit ocakları arasındaki tek bir çiftlikte; kuzeyde yalnız taş ocakları; taşınma kaydı bulunamadı | Kuşku yerinde, düzeltilecek yer yok |
| Belceğiz, Gırdev Yaylası | – | Konut alanı noktaya 7–39 m | Yanlış alarm |
| Kastabos, Sımat, Asarcık | – | Toprak yollar var, yapı yok (mezra/ören yeri) | Konum sorunu değil |
| Dirsek, Çalkayık Yaylası, Ilgın Yaylası | – | Ne yol ne yapı | Kuşku yerinde |

Ders: yalnızca yolların toprak olması konum hatası değildir. OSM'de köy içi yollar sıkça `track`
etiketlidir ve bu durum çıkış yolunun stabilize payında zaten görünür. Kural, merkezde **hiçbir yol
ve hiçbir yapı izi** olmamasına çevrildi (D-078). Gerçek sayaç Muğla kesitinde çalıştırıldı:
**617 yerleşimden 4'ü işaretli** (Sek, Dirsek, Çalkayık Yaylası, Ilgın Yaylası), öngörüyle birebir.

Yeniden hesap (`compute-access`, aynı gün): `KONUM_KUSKULU` 4 yerleşimde. "Elle bakılmalı" 32 → 30.
Yanlış alarm çıkan 8 yerleşimin 6'sında başka bir bayrak zaten vardı (Çatak, Dereköy, Kastabos,
Sımat, Gırdev: `YALNIZ_TALI_YOL`; Çiçekli: tutarsız), bu yüzden listeden yalnız Belceğiz ve Asarcık
düştü.

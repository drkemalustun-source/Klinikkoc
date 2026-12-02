# Canlı tahta: Claude'un yönettiği eğitmen

Claude masaüstü uygulaması, sizin Claude aboneliğinizle bu bilgisayardaki tahtayı canlı yönetir.
API anahtarı gerekmez, ek ücret yoktur. Aboneliğinizin kullanım sınırları geçerlidir; uzun bir
canlı derste sınıra yaklaşılabilir. İnternet gerekir (Claude bulutta çalışır). Ses ve görseller
bilgisayarınızda üretilir ve gösterilir.

## Nasıl çalışır

```
Claude masaüstü  →  tools/tahta-mcp.py  →  tools/sunucu.py (localhost:8810)  →  canli.html (tarayıcı)
 (siz yazarsınız)    (tahta araçları)       (komut kuyruğu, Piper sesi)          (tahta + ses + soru kartı)
```

- `tahta-mcp.py` Claude'a tahtayı yönetecek araçlar verir. Claude uygulaması onu kendisi başlatır.
- `sunucu.py` komutları tahtaya iletir; yalnızca bu bilgisayarın içinden erişilir (127.0.0.1).
  Başka bir web sitesinden gelen istekleri reddeder.
- `canli.html` komutları ders dosyalarındaki tahta komutlarıyla aynı biçimde çizer (`js/board.js`).

## Kurulum (bir kez)

1. Klasördeki **KUR-Windows** dosyasına çift tıklayın (Mac'te **KUR-Mac**). Windows dosya uzantılarını
   gizleyebilir; dosyanın adı yalnız "KUR-Windows" görünebilir. Kurulum (Windows ve Mac) önce uygun Python'u
   (3.10–3.14) arar; yoksa yalnız KlinikKoç klasörüne Python 3.12 indirir (~70 MB, `.python`). Ek paketler (PDF
   okuyucu, Piper, anlam araması) Python'un kendisine değil kalıcı veri klasörüne (`python-paketleri`) kurulur
   (Windows'ta kullanıcı adı Türkçe harfliyse `C:\ProgramData\KlinikKoc`'a: bazı paketler Türkçe harfli yolu
   açamıyor); eksik kalırsa program açılışta kendisi tamamlar (günlük: `paket-kurulumu.log`). Yeni indirilmiş
   bir kopya `C:\KlinikKoc` klasörüne kopyalanır ve kurulum oradan sürer; daha önce kurulmuş klasör yerinde
   kalır. Sonra üç adım gelir:
   1. Piper ses paketleri ve yedek ses dosyası (~63 MB).
   2. Claude'un ayar dosyasına "klinik-koc" eklenir (eski ayar `.yedek` olarak saklanır). Kurulum,
      Claude'un **gerçekten okuduğu** dosyayı bulur: Microsoft Store sürümünde
      `%LOCALAPPDATA%\Claude-Data\claude_<paket>\claude_desktop_config.json`, .exe sürümünde
      `%APPDATA%\Claude\`, Mac'te `~/Library/Application Support/Claude/`. Claude'un artık okumadığı eski
      yerler "atlandı" diye yazılır.
   3. İsteğe bağlı doğal Türkçe kadın sesi (Pocket, ~1 GB indirme). Kurulum sorar (E/H). Pocket,
      Python 3.10–3.13 ister; kurulum uygun sürümü kendi arar (bilgisayardaki Python 3.14 ise başka bir sürüm
      ya da `uv` aranır). Windows'ta kurulumun seçtiği Python zaten uygundur; Mac'te bulamazsa "python.org'dan 3.12
      kurun" der; o zamana kadar yedek ses kullanılır.
      Kurulumun sonunda Pocket kısa bir cümle söyler; sesi duyuyorsanız hazırdır.
2. Claude masaüstü uygulamasını **tamamen** kapatın: saatin yanındaki **^** → Claude simgesi → sağ tık → **Çık**
   (Mac'te Cmd+Q). Yeniden açın.
3. **Denetim:** Claude'da **Ayarlar › Geliştirici** ekranında "klinik-koc" **Çalışıyor** görünmeli.
4. Yeni bir sohbette yazın: **"Tahtayı aç ve bana Şekil 2'yi anlat."**
   Claude araçları ilk kullanırken izin ister; "Her zaman izin ver" demeniz işinizi kolaylaştırır.
5. Tarayıcıda canlı tahta açılır. Bir kez **"Tam ekran başlat"**a dokunun (tarayıcı, sesin çalması için bunu ister).

Komutla kurulum (aynı adımlar): `python tools/ses-uret.py --kur`, `python tools/tahta-mcp.py --kur`,
`python tools/ses-uret.py --kur-pocket`. Pocket kurulu mu: `--pocket-durum`; sesi dene: `--dene-pocket`.

Denetim: `python tools/tahta-mcp.py --dene` dersleri, araçları ve bulduğu her Claude ayar dosyasını
("asıl" / "eski") listeler; Claude'un okuduğu dosyada "klinik-koc" yoksa açıkça uyarır.
Ayar dosyası bulunamazsa: Claude'da **Ayarlar › Geliştirici › "Yapılandırmayı düzenle"**ye basın, açılan dosyanın
yolunu kopyalayıp `python tools/tahta-mcp.py --kur --ayar "<yol>"` yazın.
Kaldırma: `python tools/tahta-mcp.py --kaldir` (gerekirse `--ayar "<yol>"` ile).

## Claude'un araçları

**Öğrenci ve öğretmen araçları:** Claude her sohbette bütün araç tanımlarını okur. Öğrencinin kullanmadığı
öğretmen araçları (`sihirbaz_oku`, `sihirbaz_oner`, `makale_sayfasi_bak`, `makale_sekli_ekle`,
`degerlendirme_ozeti`) öğrenci bilgisayarında gizlenir; böylece sohbet daha az yer kaplar ve Claude yanlış araca
yönelmez. Bu bilgisayarda ders sihirbazı sayfası bir kez açıldıysa öğretmen araçları kendiliğinden açılır (Claude'u bir kez yeniden başlatın). Elle seçmek için
kalıcı veri klasöründeki `ayarlar.json`'a `"profil": "ogretmen"` (ya da `"ogrenci"`) yazın ve Claude'u yeniden başlatın.

| Araç | Ne yapar |
|---|---|
| `egitmen_hazirla` | Dersin eğitmenini (İnci ya da Mercan), kurallarını, hedeflerini ve öğrencinin kaydını yükler |
| `kayit_yaz` / `kayit_oku` | Öğrencinin ilerlemesini, her cevabın Bloom düzeyini ve rubrik puanını bu bilgisayardaki kalıcı kayıt klasörüne yazar ve okur (bkz. README, "Öğrenci kayıtları") |
| `bilgi_ara` | Derslerin kaynak sayfalarında, anlatımında, öğretmen notlarında ve vakalarında arar (sözcük + isteğe bağlı anlam araması; bkz. [bilgi-bankasi.md](bilgi-bankasi.md)) |
| `vakalar` / `vaka_oku` | Dersin vaka kartlarını listeler; bir vakayı eğitmen için açar (bkz. [vaka-karti.md](vaka-karti.md)) |
| `karne` | Öğrencinin karnesini hesaplar: hedef ve Bloom düzeyine göre başarı, soru güçlüğü, vaka sonuçları |
| `rapor_yaz` | Öğretmen için Markdown rapor yazar (kayıt klasöründe `<kimlik>/raporlar/`) |
| `kayit_disa_aktar` / `kayit_ice_aktar` | Öğrencinin bütün kaydını tek dosyaya yazar / başka bilgisayarda içe alır |
| `kayit_anonim_aktar` | Yalnız öğretmen: seçilen öğrencilerin kimliksiz araştırma dosyası (deneme kayıtları hariç) |
| `olcme_testi` / `olcme_kaydet` | Öğretmenin onayladığı pilot testi (ön / son / gecikmeli) seçenekleri karıştırarak verir; yanıtları puanlayıp kayda yazar |
| `tahtayi_ac` | Yerel sunucu kapalıysa açar, tahta sayfasını açar ve bağlanmasını bekler; açık sunucu başka bir KlinikKoç klasöründense onu kapatıp bu klasörden açar |
| `dersler` | Bilgisayardaki dersleri, bölümlerini ve görsellerini listeler |
| `ders_paketi_ekle` | Öğretmenin verdiği ders paketini (.zip) kurar ve makalelerini aramaya başlar; yol verilmezse paket sayfasını açar |
| `ders_oku` | Ders planını ya da bir bölümün anlatımını, tahta komutlarını ve sorularını okur |
| `gorsel_bak` | Ders görselini Claude'a gösterir (işaretleyeceği yeri seçmek için) |
| `tahta` | Adım adım: önce tahtaya yazar/çizer, sonra o adımı sesli anlatır |
| `soru_sor` | Tahtada soru kartı açar, dokunduğunuz cevabı Claude'a iletir |
| `tahta_durumu` | Tahtanın durumu; "tahtaya bak" deyince bekleyen sözünüzü alır |
| `bekle` | Tek bekleme aracı: söylediğinizi (mikrofon ya da yazı kutusu) ya da süren anlatımın bitmesini bekler; bir çağrı birkaç dakika açık kalabilir (eski adı `dinle`, hâlâ çalışır) |
| `videolar` | Dersin videolarını listeler (klasördeki dosyalar ve YouTube bağlantıları) |
| `anlatima_devam` | Siz söz alınca duraklayan anlatımı, Claude cevap verdikten sonra kaldığı cümleden sürdürür |
| `durdur` | Anlatımı hemen keser |
| `makale_sayfasi_bak` / `makale_sekli_ekle` | Öğretmen: makalenin sayfasına bakar / derse şeklin yerini yazar; şekil her öğrencinin kendi PDF'inden çizilir |
| `degerlendirme_notu` | Ders sırasında dersin kendisinde fark edilen sorunu ders sonu değerlendirme formuna not eder |
| `degerlendirme_ozeti` | Öğretmen: öğrencilerden gelen değerlendirme formlarını tek özette toplar |
| `ses_yeniden_baslat` | Pocket sesi açılamadıysa ya da durduysa beklemeden yeniden başlatır (kendiliğinden de bir dakikada bir dener) |

Tahta komutları: başlık, madde, terim, not, tablo, akış, karşılaştırma, ders görseli,
görselde işaretleme ve yakınlaştırma, serbest çizim (çizgi, ok, dikdörtgen, elips, eğri, yazı, yazılı kutu).
Komutların ve şekillerin tam listesi tek dosyadadır: `schema/tahta-komutlari.json` (komut sözlüğü). Claude'un
gönderdiği her komut bu sözlüğe göre denetlenir (`tools/komut_denetle.py`). Denetim hiçbir komutu durdurmaz ya da
değiştirmez; yalnız uyarır: çizimle ilgili uyarılar sonuçta `cizim_uyarilari`, öteki komutlarınki (bilinmeyen komut,
eksik zorunlu alan, yanlış türde alan) `komut_uyarilari` olarak Claude'a döner.

## Eğitmenler: İnci ve Mercan

Her dersin bir eğitmeni vardır; hangisi olduğunu dersin `egitmen.json` dosyası belirler.

- **İnci** lisans dersleri içindir: ders kitabı dili, kısa turlar, "bilmiyorum" denince önce anlatır,
  klinik akıl yürütmeyi (karşılaştır-ayır, karışık olgular) çalıştırır.
- **Mercan** uzmanlık içindir: makale inceleme, konu ve klinik protokol tartışması, kanıt düzeyi ve istatistik yanılgıları.

İkisinin ortak kuralları `egitmenler/ortak.md`, kişilikleri `egitmenler/inci.md` ve `egitmenler/mercan.md`
dosyalarındadır. Ortak kurallar: kaynağın dışına çıkmamak, öğretmen notlarına uymak, Bloom basamaklarıyla
soru seçmek, açık uçlu yanıtı SOLO'ya göre değerlendirmek, olgu ve yanılgı sorularında "ne kadar eminsin?" diye
sormak, cevabı erken vermemek, ısrara boyun eğmemek, mola/devam ve rapor.

### Sınav: Nilgün

Üçüncü persona **Nilgün** sınav hocasıdır. Yalnız öğrenci isteyince açılır ("sınav olmak istiyorum" ya da ana ekrandaki
**Sözlü sınav ol** düğmesi); İnci ve Mercan sınav yapmaz, sınav önermez. Nilgün öğrencinin öz denetimi ve sınava
hazırlığı içindir: sonuç öğrencinin bilgisayarında kalır, öğretmene gitmez, anonim araştırma aktarımına girmez, ders
kaydındaki hedef düzeylerini değiştirmez. Metni `egitmenler/nilgun.md` dosyasındadır; ortak çekirdeği yüklemez.

- **Sıra:** `sinav_hazirla` → `sinav_plani_kaydet` → `sinav_baslat` → `sinav_cevap` → `sinav_bitir`.
- **Plan:** dersin hedefleri × Bloom düzeyi. Kısa sınav 6 hedef sorar (zayıf kalan ve hiç yoklanmamış hedefler önce),
  tam sınav bütün hedefleri. Her hedef için hedef düzeyinde, bir alt ve (tam sınavda) bir üst düzeyde soru hazırlanır.
- **Cevap anahtarı önce yazılır** ve kaydedilince değişmez. Program her soruyu denetler: anahtarın kaynakta dayanağı
  zayıfsa, sayfası yoksa ya da soru pilot ölçme sorusuna benziyorsa soru sınava girmez.
- **Kapsam sabit, güçlük değişir:** her hedef sorulur; cevap tamsa üst düzey soruya çıkılır ya da sıradaki hedefe
  geçilir, eksikse alt düzey soruya inilir. Sırayı program belirler.
- **Puan:** Nilgün her ölçüt için yalnız "karşılandı / karşılanmadı" der; puanı program hesaplar. Hedef başına: hedef
  düzeyinde tam cevap 2, kısmen ya da yalnız alt düzeyde 1, hiçbiri 0. Toplam yüz üzerinden gösterilir.
- **Tahta:** sınavda cevap kendiliğinden gönderilmez. Kutu çok satırlı olur; öğrenci düzeltir ve **Cevapla** ile
  gönderir (düğme, Enter ya da sesli "cevapla").
- **Sonuç:** puan ve öğrencinin tahminiyle farkı, emin ama yanlış cevaplar, her soruda beklenen cevap ve ölçütler,
  güçlü ve zayıf hedefler, kendi önceki sınavıyla karşılaştırma, çalışma tavsiyesi. Kaçırılan sorular tekrar kartına
  yazılır. Rapor ve sınav dosyası kayıt klasöründeki `sinavlar` alt klasöründedir.
- **Kendi makalelerinden sınav (4.1.3):** ana ekranda yalnız kendi PDF'leriniz işaretliyken **Sözlü sınav ol**'a basın. Bu sınavda
  hedefleri öğretmen değil, Nilgün belirler; rapor bunu ilk satırında söyler. Program, hedeflerin sayfalarının o makalede
  olduğunu denetler ve dayanağı yalnız seçtiğiniz makalelerde arar. Dayanağı zayıf soru bu sınavda sorulabilir ve raporda
  "program doğrulayamadı" diye işaretlenir; dayanağı olmayan soru hiçbir sınavda sorulmaz. Ders ve PDF birlikte
  işaretliyse sınav yalnız derslerden yapılır. Bu sınav önceki sınavla karşılaştırılmaz ve ders kaydına yazılmaz;
  programın doğrulayamadığı sorular tekrar kartına girmez.

Program derssiz gelir; önce öğretmenin verdiği ders paketini ekleyin (Claude'a **"İndirilenler'deki ders paketini kur"**
deyin ya da paketi **Ders paketleri ve makaleler** sayfasına bırakın). Sonra Claude'a yazın:
**"Tahtayı aç, akut periodontal lezyonlar dersine başlayalım. Adım Ayşe."**
Vaka çalışmak için: **"Bu dersin vakasını çözelim."** Karne için: **"Karnemi göster."**
Claude önce eğitmeni yükler, kaydınızda tekrar zamanı gelen konu varsa kısa bir tekrarla başlar.

Öğrenci kaydı ve raporlar yalnız bu bilgisayardaki kalıcı kayıt klasöründe durur (Mac: `~/Library/Application Support/KlinikKoc/kayitlar`, Windows: `%APPDATA%\KlinikKoc\kayitlar`); hiçbir yere gönderilmez. Öğrenci isterse `kayit_disa_aktar` ile tek dosyaya alıp başka bilgisayarda `kayit_ice_aktar` ile açar.
Rapor, öğrenci isterse öğretmenine kendisi tarafından iletilir.

## Sesli sohbet (dikte)

Tahtanın altında bir konuşma bölümü var: solda **duraklat/oynat** ile **mikrofon** tuşu yan yana (klavyede
**P** ve **M**), ortada yazma kutusu, sağda durdur tuşu. Kutunun üstünde son iki ileti görünür
(Claude'un okuduğu cümle ve sizin söyledikleriniz ya da yazdıklarınız).

**Yazarak:** Mikrofon kullanamadığınızda kutuya yazıp Enter'a (ya da ↑ okuna) basın. Yazmaya başlamak da
söz almaktır: anlatım kaldığı yerde duraklar. Vazgeçip kutuyu boş bırakırsanız anlatım sürer.

**Sesle:**

1. Tuşa dokunun ve konuşun. En az 1 dakikalık uzun bir konuşma da tek parça yazıya döner.
2. Susunca (ya da tuşa yeniden dokununca) konuşmanız yazıya çevrilir ve **2–3 saniye kutuda görünür**.
   Bir terim yanlış yazılmışsa kutuya dokunup düzeltin, sonra Enter'a basın; hemen göndermek için ↑.
   Dokunmazsanız kendiliğinden gönderilir.
3. Claude tahtada sesli cevap verir, sonra sizi yeniden dinler.

**Konuşmayı yazıya çeviren (dikte motoru):** Mikrofonun yanındaki küçük etiket hangisinin kullanıldığını
gösterir; dokunup değiştirebilirsiniz, seçim saklanır.

| | Duyu-small (yerel) | Tarayıcı |
|---|---|---|
| Nerede çalışır | Bu bilgisayarda (yerel sunucu) | Chrome/Edge'in kendi tanıyıcısı |
| Ses dışarı çıkar mı | Hayır | Evet (Google'a ya da Microsoft'a gider) |
| İnternet | Gerekmez (model bir kez indirildikten sonra) | Gerekir |
| Tıbbi terimler | Daha doğru | Sık bozar ("nekrotizan gingivitis" → "nekrotizangin gibi test") |
| Kurulum | Bir kez: `python3 tools/sunucu.py --kur-duyu` (Windows: `py tools\sunucu.py --kur-duyu`) | Yok |

Duyu kuruluysa varsayılan odur; kurulu değilse tahta tarayıcıya düşer, etiket sarı yanar ve menüde kurulum
komutu görünür. Duyu'nun paketleri ve modeli program klasörünün dışında, kalıcı veri klasöründe durur
(Mac: `~/Library/Application Support/KlinikKoc/duyu`, Windows: `%APPDATA%\KlinikKoc\duyu`); programı
güncellediğinizde silinmez. Mikrofon, tahta konuşmaya başlayınca kendiliğinden kapanır; tahtanın kendi
sesini almaz.

**Terim sözlüğü:** Yazıya çevrilen metin alan terimleri sözlüğünden geçer: bozuk biçim doğru terime
çevrilir (ör. "birleşim epiteliği" → "birleşim epiteli"). Sözlük `ses/terimler.json`, `ses/telaffuz.json`'un
ters yönü ve derslerin terimlerinden (term komutları, kısa hedef başlıkları) beslenir. Kendi terimlerinizi
kalıcı veri klasöründeki `terimler.json` dosyasına ekleyin (biçim `ses/terimler.json`'daki gibi; güncellemede
silinmez). Claude düzeltilmiş metni ve tanıyıcının ham çıktısını (`ham_metin`) birlikte görür; belirsizse sorar.
Hangi tanıyıcının daha iyi olduğunu ses testi sayfasındaki **Duyu ile tarayıcı karşılaştırması** ölçer
(bkz. `ses-testi/KILAVUZ.md`).

- **Söz alma:** Tahta anlatırken tuşa dokunursanız anlatım kaldığı yerde duraklar ("Söz sizde" yazar).
  Konuşmanız bitince Claude anlatımın bitmesini beklemeden hemen duyar ve cevap verir. Cevabını tahtada
  çizerek verirse tahta cevaptan sonra eski hâline döner ve anlatım kesilen cümleden sürer. Bir şey
  söylemeden susarsanız anlatım kendiliğinden sürer; ▶ ile de siz sürdürebilirsiniz.
- Soru kartı açıkken konuşursanız kart kapanır; Claude önce sizi cevaplar, gerekirse soruyu yeniden sorar.
- Tarayıcı tanıyıcısı Firefox'ta yoktur; orada Duyu ya da yazı kutusu kullanılır.
- İlk kullanımda tarayıcı mikrofon izni ister; "İzin ver" deyin.
- Üst çubuktaki ışık Claude'un dinleyip dinlemediğini gösterir: **yeşil** "Claude dinliyor", **gri**
  "Claude dinlemiyor". Claude masaüstü uygulaması, Claude cevabını bitirip beklemeye geçtiğinde
  kendiliğinden yeni bir iş başlatamaz; o sırada ışık gridir.
- Işık griyken konuşursanız sorunuz kaybolmaz; tahtada sarı bir uyarı çıkar: "Sorunuz bekliyor".
- **Otomatik gönder (varsayılan açık):** Claude birkaç saniye içinde sorunuzu kendisi almazsa (sırası
  bitmiştir), yerel sunucu Claude masaüstü penceresini bir anlığına öne getirir, sorunuzu
  "Tahtadan sesli soru: ..." diye sohbet kutusuna yapıştırıp gönderir ve tahtaya geri döner. Claude
  böylece "tahtaya bak" yazmanıza gerek kalmadan cevap verir. Sarı uyarıdaki **Otomatik gönder** düğmesiyle
  açıp kapatabilirsiniz (ayar kalıcı veri klasöründeki `ayarlar.json`: `"otomatik_uyandirma"`).
  - Claude masaüstü uygulaması açık olmalı ve ders sohbeti seçili durmalı; bir kez sohbet kutusuna tıklamış
    olmanız yeterli.
  - Mac'te ilk seferde izin istenir: **Sistem Ayarları › Gizlilik ve Güvenlik › Erişilebilirlik**'te
    Claude'u (sunucuyu Terminal'den açtıysanız Terminal'i de) açın.
  - Gönderilemezse tahta nedenini söyler; o zaman eski yol: Claude sohbetine **tahtaya bak** yazın ya da
    **Sohbete kopyala** düğmesine basıp yapıştırın (Mac'te Cmd+V, Windows'ta Ctrl+V).
- Claude'un bir bekleme çağrısı yarıda kalırsa (siz sohbete yazdınız, durdurdunuz ya da süre doldu)
  sözünüz yine kaybolmaz: sunucu sözü, Claude'a gerçekten ulaştığı onaylanana kadar saklar.

### Claude Code ile (isteğe bağlı): sorular sohbete kendiliğinden düşsün

Claude masaüstü uygulamasında bir aracın sohbete kendiliğinden mesaj göndermesinin yolu yoktur.
Claude Code'da (terminaldeki Claude) ise "channels" adlı, henüz deneme aşamasındaki bir özellik bunu
yapar ([belge](https://code.claude.com/docs/en/channels-reference)). Claude Code kullanıyorsanız:

1. KlinikKoç klasöründe bir `.mcp.json` dosyası oluşturun:
   ```json
   {"mcpServers": {"klinik-koc": {"command": "python3", "args": ["tools/tahta-mcp.py", "--kanal"]}}}
   ```
   (Windows'ta `python3` yerine `python`.)
2. Claude Code'u o klasörde şöyle başlatın:
   `claude --dangerously-load-development-channels server:klinik-koc`
3. Artık Claude dinlemezken söyledikleriniz sohbete yeni bir ileti olarak düşer ve ışık hep yeşildir.

Bu yol claude.ai hesabıyla giriş ister; Team/Enterprise hesaplarında yöneticinin "channels"ı açması
gerekir. Özellik deneme aşamasında olduğu için ileride değişebilir.

## Video

Claude tahtada video gösterebilir. İki yol var:

1. **Bilgisayardaki video (internetsiz):** Videoyu dersin klasöründe `videolar` adlı bir klasöre koyun:
   `lessons/<ders>/videolar/nug-muayene.mp4`. Claude `videolar` aracıyla listeyi görür ve tahtada oynatır.
   İsterseniz aynı klasöre `videolar.json` koyup başlık ve kaynak yazabilirsiniz:
   ```json
   {"nug-muayene.mp4": {"baslik": "NUG'da ilk muayene", "credit": "K. Üstün, Akdeniz Üniv."}}
   ```
   Uygun biçimler: mp4 (Chrome ve Edge'de), webm, mov (Mac'te Safari). En güvenlisi mp4 (H.264).
2. **YouTube (internet gerekir):** Sohbette Claude'a bağlantıyı verin ("Şu videoyu 1:30'dan 3:00'e kadar
   göster: https://youtu.be/..."). Ders dosyasında hazır durması için `egitmen.json`'a da yazabilirsiniz:
   ```json
   "videolar": {"nug-anlatim": {"youtube": "https://youtu.be/XXXXXXXXXXX", "baslangic": 90, "bitis": 180, "baslik": "NUG"}}
   ```

Nasıl oynar: Claude önce ne izleneceğini söyler, video oynar, bitince (ya da bitiş saniyesinde) anlatıma
döner. Duraklat (⏸) ve mikrofon videoyu da durdurur; ▶ ile kaldığı yerden sürer. Videonun kendi
düğmeleriyle de ileri-geri sarabilirsiniz.

**Telif ve gizlilik:** `videolar` klasörü ve bütün video dosyaları açık depoya hiçbir zaman girmez
(`.gitignore` ve yayın denetimi bunu engeller). Hasta görüntüsü içeren videolar yalnız fakülte
bilgisayarında kalır. Herkesle paylaşılacak bir video için YouTube bağlantısı kullanın.

## Canlandırma (anatomik şablon)

Diş (`template: "dis"`) ve implant (`template: "implant"`) çizimleri ölçülerle tanımlıdır (dişeti kenarı, cep
tabanı, birleşim epiteli, kret düzeyi). Aynı şablon tahtadayken Claude yeni bir `variant` ile birlikte
`gecis: <saniye>` gönderirse çizim bu sürede eski durumdan yenisine akarak geçer: dişeti şişer ve kızarır,
sonda cep tabanını izleyerek derine iner, kemik geriler. Ders dosyasında da aynı komut kullanılabilir:

```json
{"adimlar": [
  {"komutlar": [{"type": "draw", "template": "dis", "variant": "saglikli", "probe": true, "labels": ["cep", "ba", "sonda"]}],
   "anlat": "Sağlıklı periodonsiyumda oluk sığdır."},
  {"komutlar": [{"type": "draw", "template": "dis", "variant": "gingivitis", "probe": true, "gecis": 3,
                 "labels": ["plak", "iltihap", "cep", "sonda"]}],
   "anlat": "Plak birikince dişeti iltihaplanır ve şişer; bu yalancı ceptir."},
  {"komutlar": [{"type": "draw", "template": "dis", "variant": "periodontitis", "probe": true, "gecis": 4,
                 "labels": ["atasman-kaybi", "kemik-kaybi", "sonda"]}],
   "anlat": "İltihap sürerse ataşman yıkılır, kemik geriler."}
]}
```

- `gecis` 0–10 saniyedir; vermezseniz çizim eskisi gibi bir anda değişir. Geriye doğru (ör. tedaviden sonra
  periodontitis → gingivitis) da çalışır.
- Geçiş sıralıdır (diş, sondalama ve implant şablonları): önce plak birikir, iltihap ona cevap verir, dişeti
  şişer, cep genişleyip derinleşir, kemik en son değişir; sonda çizim kısa bir an durur. İyileşmede de sıra
  aynıdır (önce plak kalkar, iltihap söner). Toplam süre `gecis` kadardır; bölge ve kontur şablonlarında
  bütün ölçüler birlikte değişir.
- Bir adım hem cümle hem geçiş bitince ilerler. Duraklat (⏸) canlandırmayı da durdurur.
- Geçişin ilk yarısında eski etiketler dokuyla birlikte kayar; sonda yeni durumun etiketleri belirir.
- Claude bütün animasyonu tek `tahta` çağrısıyla gönderir; ek bekleme ya da araç çağrısı gerekmez.
- Şablonu olmayan yapılar (flep, alet hareketi, greft) için henüz canlandırma yoktur.

## Serbest çizim: yazılı kutu ve artımlı çizim (4.1.3)

**Yazılı kutu (`kutu`).** Akış şeması ya da kavram haritası çizerken dikdörtgen ile yazıyı ayrı ayrı göndermek
yerine tek şekil kullanılır. Yazı verilen genişliğe sözcük sözcük satırlara bölünür; kutunun yüksekliği yazıya
göre kendiliğinden büyür, yazı kutunun dışına taşmaz.

```json
{"type": "draw", "shapes": [
  {"id": "k1", "kind": "kutu", "x": 4, "y": 26, "w": 27, "h": 28, "size": 3.6, "text": "Soru sor (PICO)"},
  {"id": "k2", "kind": "kutu", "x": 35, "y": 26, "w": 27, "h": 28, "size": 3.6, "text": "En iyi kanıtı ara",
   "color": "accent", "fill": true},
  {"kind": "arrow", "x1": 31.5, "y1": 40, "x2": 34.5, "y2": 40}
]}
```

| Alan | Anlamı | Varsayılan |
|---|---|---|
| `x`, `y`, `w` | Sol üst köşe ve genişlik (zorunlu) | |
| `text` | Yazı (zorunlu); satır sonu `\n` ile zorlanabilir | |
| `h` | En az yükseklik; yazı sığmazsa kutu büyür | yazıya göre |
| `size` | Punto | 4 |
| `pad` | İç boşluk | punto × 0,7 |
| `align` | `center` (ortalı) ya da `left` (sola yaslı) | `center` |
| `r` | Köşe yuvarlaklığı | 1,5 |

Renk kuralları öteki şekillerle aynıdır (`color`, `fill`, `opacity`, `stroke`, `width`, `dashed`): `color` hem
çerçeveyi hem yazıyı boyar. Satır aralığı punto × 1,25'tir; yazı dikeyde ortalanır. Tek başına sığmayan çok uzun
bir sözcük harf harf bölünür. Aynı `id`'li kutu `gecis` ile yeniden gönderilirse eskisi solar, yenisi belirir.

**Artımlı çizim (`ekle`, `sil`).** Adım adım büyüyen bir çizimde her seferinde bütün şekilleri yeniden göndermek
gerekmez:

```json
{"adimlar": [
  {"komutlar": [{"type": "draw", "shapes": [
     {"id": "a", "kind": "kutu", "x": 10, "y": 30, "w": 36, "text": "Soru sor"},
     {"id": "b", "kind": "kutu", "x": 62, "y": 30, "w": 36, "text": "Kanıtı ara"}]}],
   "anlat": "Önce soruyu kurarız, sonra kanıtı ararız."},
  {"komutlar": [{"type": "draw", "ekle": true, "shapes": [
     {"id": "c", "kind": "kutu", "x": 114, "y": 30, "w": 36, "text": "Değerlendir"},
     {"kind": "arrow", "x1": 99, "y1": 35, "x2": 113, "y2": 35}]}],
   "anlat": "Bulduğumuz kanıtı eleştirel olarak değerlendiririz."},
  {"komutlar": [{"type": "draw", "ekle": true, "sil": ["a"]}], "anlat": "İlk adımı kaldıralım."}
]}
```

- `ekle: true`: tahtadaki çizim yerinde kalır. Gönderilen şekiller eklenir; tahtada aynı `id`'li şekil varsa
  yerinde güncellenir (sırası değişmez), birebir aynıysa hiç dokunulmaz. Yalnız yeni ya da değişen şekil canlanır.
  `gecis` de verilirse değişen şekil yeni hâline akarak geçer.
- `sil: ["id", …]`: bu `id`'li şekiller solarak kalkar. Yalnız `ekle: true` ile çalışır; yalnız silmek için
  `shapes` yazmak gerekmez. Silinebilmesi ya da güncellenebilmesi için şeklin `id`'si olmalıdır.
- `ekle` verilmezse davranış eskisiyle aynıdır: çizim baştan kurulur, gönderilmeyen şekiller kalkar.
- Kural, **`ekle` yalnız serbest şekillere uygulanır**: tahtada bir şablon (ör. `template: "dis"`) varsa şablon,
  etiketleri ve süren öğrenci etkileşimi olduğu gibi kalır, şekiller üstüne eklenir. `ekle` komutunda `template`
  yazılmaz; yazılırsa `ekle` yok sayılır, çizim baştan kurulur ve Claude'a uyarı döner.
- Tahtadaki çizimin `viewBox`'ı korunur (komuttaki `viewBox` yok sayılır); `title` verilirse başlık değişir.
- Tahtada çizim yokken (boş tahta ya da tablo, görsel gibi başka bir içerik) `ekle` düz çizim gibi çalışır.
- Ders dosyasında da kullanılabilir. Oynatıcı geri sarınca bölümün komutlarını baştan sırayla çalıştırdığı için
  sonuç aynıdır; `ekle`'nin dayandığı çizim aynı bölümde olmalıdır (yeni bölüm tahtayı temizler).
- **Eski sürümler:** `kutu`, `ekle` ve `sil` 4.1.3 ile geldi. 4.1.2 ve öncesi `kutu`'yu çizmez; `ekle`'yi bilmediği
  için çizimi yalnız son gönderilen şekillerle baştan kurar: **önceki şekillerin hepsi tahtadan kaybolur**. Bunları
  kullanan ders dosyası `gereken_surum: "4.1.3"` alanını taşır; `python tools/komut_denetle.py --damgala <ders.json>`
  alanı kendisi yazar. 4.1.3 ve sonrası bu alanı okur: programdan yeni bir sürüm isteyen paketi kurmaz ("Bu ders
  KlinikKoç … ya da sonrası ister; önce programı güncelleyin."). 4.1.2 ve öncesi alanı okumaz; paketi kurar ve
  eksik çizer.

## Kavramsal şablon: orman grafiği (4.1.3)

Anatomik şablonlar sabit durumlar çizer; **kavramsal şablon veri alır** ve çizimi kendisi hesaplar. İlk kavramsal
şablon orman grafiğidir (`js/kavram.js`). Komut öteki şablonlarla aynıdır, yalnız `variant` yerine `veri` taşır.
Aşağıdaki sayılar uydurmadır (örnek):

```json
{"type": "draw", "template": "orman-grafigi", "veri": {
  "olcu": "RR", "baslik": "Örnek (uydurma veri)",
  "calismalar": [
    {"ad": "Örnek A 2001", "etki": 0.72, "alt": 0.51, "ust": 1.02, "agirlik": 40},
    {"ad": "Örnek B 2004", "etki": 0.90, "alt": 0.70, "ust": 1.16, "agirlik": 60}],
  "ozet": {"etki": 0.83, "alt": 0.68, "ust": 1.01},
  "sol_etiket": "Deney lehine", "sag_etiket": "Kontrol lehine"}}
```

- **Eğitmen koordinat yazmaz.** Eksen aralığı ve çizgileri, karelerin boyutu, özet elması, güven aralığı çizgileri,
  etkisizlik çizgisi ve sağdaki "etki [alt; üst]" sütunu veriden hesaplanır. Sayılar tahtada Türkçe ondalık virgülle
  yazılır (0,72); komutta ondalık nokta kullanılır.
- `olcu`: `RR`, `OR`, `HR` (oran ölçüleri: eksen logaritmik, etkisizlik 1) ya da `MD`, `SMD` (fark ölçüleri: eksen
  doğrusal, etkisizlik 0). `log_olcek` ve `etkisizlik` ile değiştirilebilir.
- **Kare** alanı ağırlıkla orantılıdır. Ağırlık bir çalışmada bile yoksa bütün kareler eşit çizilir.
- **Eksen:** logaritmik eksende çizgiler 0,1 · 0,2 · 0,5 · 1 · 2 · 5 · 10 dizisinin veriye yeten parçasıdır (nokta
  kestirimi bu aralığın dışındaysa 0,01–100). Ötekilerden çok geniş bir güven aralığı ekseni ezmesin diye kesilir;
  kesilen uç okla gösterilir, sayı sütununda gerçek değer yazar.
- **En çok 15 çalışma.** Satır yüksekliği çalışma sayısına göre kendiliğinden küçülür; 15'ten çoğu çizilir ama
  okunaklı olmaz, Claude'a uyarı döner. Uzun çalışma adı kısaltılarak yazılır.
- **Kaynak kuralı.** `veri.kaynak: {"makale": "<makale kimliği>", "sayfa": 7}` verilirse grafiğin altına
  "Kaynak: <makalenin kısa adı>, s. 7" yazılır. Kısa adı program yazar: tahta aracı makaleyi dersin makale listesinde
  arar (bunun için `tahta` aracına `ders` de verilir). Kaynak yoksa, eksikse ya da makale derste yoksa grafiğin
  altına **"Taslak: veriler kaynaktan doğrulanmadı"** yazılır. Bu, "kaynakta olmayan ölçü tahtada gösterilmez"
  kuralının program hâlidir. Makalenin metni ya da şekli komuta girmez; yalnız sayılar, makalenin kimliği ve sayfası.
- **Canlandırma:** önce eksen, sonra çalışmalar satır satır, en son elmas ve alt yazı belirir (toplam birkaç saniye).
  Aynı veri yeniden gönderilirse çizim yeniden canlanmaz; başka veri gönderilirse yeni grafik solarak gelir.
  İşletim sisteminde "hareketi azalt" açıksa hepsi birden görünür.
- `ekle: true` kuralı öteki şablonlardaki gibidir: şablonla birlikte yazılmaz; sonraki komutta `template` yazmadan
  gönderilen şekiller grafiğin üstüne eklenir (aynı 160×90 tuval).
- `variant`, `labels`, `highlight`, `isaretle`, `etiket_surukle` kavramsal şablonda çalışmaz (uyarı döner).
- Alanların güncel listesi: `sablon_bilgisi(template: "orman-grafigi")`. Şema `schema/tahta-komutlari.json`
  dosyasında `kavram_sablonlari` altındadır; `tools/komut_denetle.py` aynı şemayla denetler.
- Ders oynatıcısı (`index.html`) ve sihirbazın önizlemesi aynı şablonu kullanır.
- **Eski sürümler:** 4.1.2 ve öncesi bu şablonu tanımaz: grafik çizilmez (tahtada yalnız boş çizim alanı kalır) ve
  Claude'a "'orman-grafigi' şablonu yok; hiçbir şey çizilmedi" uyarısı döner. Şablonu kullanan ders
  `gereken_surum: "4.1.3"` taşır.

## Bölüm planı ve bölüm sayacı (4.1.3)

Eğitmen dersin bölümlerini bir kez `plan` komutuyla gönderirse üst çubukta bir sayaç görünür: **2 / 6 · PICO**.
⚙ Ayarlar › **Ders akışı** paneli açıksa bölümlerin hepsi baştan listelenir (geçen bölüm ✓, şimdiki kalın).
Bölümler arasındaki "Sıradaki bölüm hazırlanıyor…" işareti de sıradaki bölümü söyler (3 / 6 · Kanıt düzeyleri).

```json
{ "bolum": 1, "adimlar": [ { "komutlar": [
  { "type": "plan", "bolumler": [ { "id": "kanit", "baslik": "Kanıt nedir" }, { "id": "pico", "baslik": "PICO" },
                                  { "id": "duzey", "baslik": "Kanıt düzeyleri" } ] },
  { "type": "title", "text": "Kanıt nedir" } ] } ] }
```

- Sonraki `tahta` çağrılarında anlatılan bölüm `bolum` alanıyla verilir: `"bolum": "pico"` (bölümün `id`'si) ya da
  `"bolum": 2` (1'den başlayan sıra). Sayaç, o anlatım tahtada **oynamaya başlayınca** ilerler.
- `plan` tahtaya bir şey çizmez. Boş `bolumler` planı kaldırır; başka derse geçilince plan kendiliğinden kalkar.
- Kurulu derste bölüm bilgisi varsa `egitmen_hazirla` yanıtında `ders.bolum_plani` döner (sırayla: `ders.json`
  bölümleri, yoksa `egitmen.json` içindeki `bolumler`, yoksa `oturumlar`). Program planı tahtaya kendiliğinden
  göndermez; eğitmen gönderir.
- Plan gönderilmezse hiçbir şey değişmez: sayaç görünmez, Ders akışı tahtaya gelen başlıkları izler.
- Oynatıcı (hazır anlatım) `plan` komutunu yok sayar.

## Komut bekletme (4.1.3)

Öğrencinin cevaplanmamış sözü varken gelen anlatım eskiden reddediliyor, eğitmen bütün bölümü yeniden yazıyordu.
Artık sunucu anlatımı **bekletir** ve "bekletildi" der (öğrencinin sözü aynı cevapla eğitmene gider). Eğitmen öğrenciye
cevap verdikten sonra `anlatima_devam` çağırır: yarıda kalan anlatım sürer, bekletilenler onun ardından sırayla oynar.
`anlatima_devam(birak: true)` ve `durdur` bekletilenleri atar.

- Yalnız anlatım (`tahta`) bekletilir; soru ve temizleme eskisi gibi reddedilir.
- Öğrencinin sözü eğitmene verildikten sonraki ilk komut cevap sayılır ve bekletilmez.
- Bekletilenin aynısı yeniden gönderilirse bekletilen kopya düşer; 15 dakika oynatılmayan bekletilen düşer; en çok 10 komut bekletilir.
- Karma sürüm: sunucu yalnız bekletmeyi bildiğini söyleyen araç süreci için bekletir. Eski araç süreci bugünkü ret
  cevabını alır (yoksa bölüm iki kez oynardı).

## Kullanım ipuçları

- Konuyu siz seçersiniz: "Defekt morfolojisi bölümünü 10 dakikada anlat", "Şekil 4'teki farkı göster",
  "Bana bu bölümden iki soru sor", "Daha yavaş anlat", "Bu kısmı tahtaya çizerek anlat".
- **Duraklat** (⏸, mikrofonun yanında; klavyede **P** ya da **Boşluk**): anlatımı kısa süre bekletir.
  Hiçbir şey iptal olmaz; ses olduğu yerde durur, sıradaki adımlar bekler ve ekranda "Duraklatıldı"
  yazar. Yeniden basınca (▶) aynı cümlenin kaldığı yerinden sürer. Tuş yalnız anlatım sürerken
  etkindir (soru kartında ve mikrofon dinlerken sönüktür). Claude bu sırada "duraklatildi" görür ve
  bekler. Duraklatılmışken mikrofona basarsanız söz alırsınız; kare düğme ya da Esc anlatımı keser.
- Tahtadaki **kare** düğme ya da **Esc** anlatımı keser. **F** tam ekran. Hız düğmesi 1,0 / 1,2 / 1,4.
- Sesi bu bilgisayardaki Pocket TTS Türkçe kadın 3 sesi üretir (ayar: `ses/ses-ayari.json`). Sunucu
  açılırken ~10–60 sn yüklenir; o sırada ya da Pocket kurulu değilse Piper dfki (yedek), o da yoksa
  tarayıcının Türkçe sesi. **Hangi sesin çaldığı tahtanın üst çubuğunda yazar** ("Ses: Pocket",
  "Ses: Piper (yedek)", "Ses: tarayıcı sesi (yedek)"; yedekte sarı). Claude da `tahtayi_ac` sonucunda görür.
- Tarayıcı sesi kendiliğinden çalmaya izin vermezse anlatım o cümlede bekler ve ekranda büyük
  **"🔊 Sesi açmak için dokunun"** düğmesi çıkar; dokununca aynı cümleden sürer.
- Tahtayı ikinci bir sekmede açarsanız eski sekme "Bu tahta başka bir sekmede açık" der ve bağlantıyı bırakır.
- Bu mod öğretim üyesi içindir. Öğrenci sürümü (index.html) değişmedi; öğrenciye maliyet yine sıfırdır.

## Sorun giderme

| Belirti | Çözüm |
|---|---|
| Claude'da "klinik-koc" araçları görünmüyor | Claude'u tepsiden tamamen kapatıp açın (^ → Claude → sağ tık → Çık). **Ayarlar › Geliştirici**'de listede mi? Değilse `python tools/tahta-mcp.py --dene` ne diyor bakın; "Yapılandırmayı düzenle" ile açılan dosyanın yolunu `--kur --ayar "<yol>"` ile verin |
| Listede "klinik-koc" var ama hata veriyor | `--dene` çıktısında "dosyası yok" yazıyorsa program klasörü taşınmıştır: KUR'u yeni klasörden yeniden çalıştırın |
| Üst çubukta "Ses: tarayıcı sesi (yedek)" | Doğal ses kurulu değil ya da açılamadı. KUR'u yeniden çalıştırıp Pocket'e "E" deyin (Windows'ta uygun Python'u kendisi bulur; Mac'te Python 3.14 ise python.org'dan 3.12 kurun) |
| Ekranda "Sesi açmak için dokunun" | Tarayıcı sesi engelledi; düğmeye dokunun, anlatım kaldığı cümleden sürer |
| Videonun üstünde büyük ▶ | Tarayıcı videonun kendiliğinden başlamasını engelledi; ▶'e dokunun |
| "Bu tahta başka bir sekmede açık" | Aynı tahta iki sekmede açılmış; eski sekmeyi kapatın |
| "Tahta sayfası açık değil" | Claude'a "tahtayı aç" deyin ya da tarayıcıda `http://localhost:8810/canli.html` açın |
| Yazılar geliyor, ses yok | Tahtada "başlat" düğmesine dokunun; bilgisayarın sesini denetleyin |
| Sol üstteki nokta kırmızı | Sunucu penceresi kapanmış; Claude'a "tahtayı aç" deyin |

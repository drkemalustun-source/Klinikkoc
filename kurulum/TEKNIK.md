# Tek dosya kurulum: teknik ayrıntılar

Öğrencinin Python kurmasına gerek kalmasın diye KlinikKoç'u Python gömülü **tek bir programla** dağıtma denemesi.
KlinikKoç'un kodu değişmez: program yalnız Python'u taşır, KlinikKoç'un dosyalarını olduğu gibi içinde getirir.

| Sistem  | Dosyalar                                                    | Nasıl derlenir                         |
|---------|-------------------------------------------------------------|----------------------------------------|
| Windows | `KlinikKoc-Ogretmen.exe`, `KlinikKoc-Ogrenci.exe` (~23 MB)  | Windows'ta `python kurulum/derle.py`   |
| Mac     | `KlinikKoc-Ogretmen-mac.zip`, `KlinikKoc-Ogrenci-mac.zip`   | Mac'te `python kurulum/derle.py`       |

`derle.py` iki sürümü de derler (`--tur ogretmen|ogrenci` ile yalnız biri). Öğrenci sürümü, öğrenci ZIP'iyle aynı
kuraldan geçer (`tools/surum.py` `ogrenci_surumu_yap`): ders hazırlama dosyaları çıkarılır, `SURUM-TURU`'ya
"ogrenci" yazılır, öğretmen araçları Claude'a gösterilmez. Kurulum yeri `C:\KlinikKoc`'tur (Mac:
`~/KlinikKoc`); orada aynı sürüm varsa o kullanılır, **öteki sürüm** varsa ona dokunulmaz ve bu sürüm yanına kurulur:
`C:\KlinikKoc-Ogrenci` ya da `C:\KlinikKoc-Ogretmen` (masaüstü kısayolu "KlinikKoç (Öğrenci)" / "(Öğretmen)").
Claude'daki kayıt tektir (`klinik-koc`): en son açılan sürüm kendini yazar, Claude yeniden başlatılınca o kullanılır.
İki ayrı kayıt bilerek yapılmadı: araç adları aynı olduğundan Claude yanlış sürümün aracını çağırabilir (KlinikKoç'un
kendi KUR'u da aynı araç adlı ikinci kaydı bu yüzden siler). İkisi aynı anda açılamaz (aynı kapı, 8810): öteki
sürümün penceresi açıkken açılan program bunu söyleyip çıkar. Kurulan program her iki klasörde de `KlinikKoc.exe`.

Hepsi GitHub Actions ile derlenir: `.github/workflows/kurulum-derle.yml` (elle çalıştırılır ya da `v…` etiketi
itilince sürüm sayfasına eklenir).

## Öğrenci ne yapar

Kendi sürümünün dosyasına (ör. `KlinikKoc-Ogrenci.exe`; Mac'te zipten çıkan `KlinikKoc.app`) çift tıklar. Program:

1. İçindeki KlinikKoç klasörünü sabit yerine açar: Windows'ta `C:\KlinikKoc`, Mac'te `~/KlinikKoc`.
   Orada zaten KlinikKoç varsa üstüne yazmaz, onu kullanır (dersler ve kayıtlar yerinde kalır).
2. Kendini de oraya kopyalar (`C:\KlinikKoc\KlinikKoc.exe`); indirilen dosya sonra silinebilir.
   Windows'ta masaüstüne "KlinikKoç" kısayolu koyar.
3. Claude masaüstü uygulamasına `klinik-koc` MCP sunucusunu kaydeder (`tools/tahta-mcp.py --kur`).
4. Yerel sunucuyu başlatır ve ana sayfayı **KlinikKoç'un kendi penceresinde** açar (tarayıcı değil; terminal
   penceresi de görünmez). Pencere kapanınca sunucu da kapanır.

## Kendi penceresi (`kurulum/pencere.py`)

Pencere pywebview ile yapılır: Windows'ta Edge WebView2 (Windows 10/11'de hazır), Mac'te sistemin WebKit'i.

- Sunucu açık değilse pencere onu konsolsuz başlatır, pencere kapanınca kapatır. Sunucuyu başka biri (ör. Claude)
  başlattıysa ona dokunmaz.
- KlinikKoç'un kodu sayfa açtığında (`webbrowser.open`; ör. Claude "tahtayı aç" dediğinde `canli.html`) sayfa
  tarayıcı yerine bu pencerede açılır; pencere kapalıysa yeni pencere açılır. Program Python yerine geçerken
  `webbrowser.open`'ı yönlendirir: KlinikKoç'un koduna dokunulmaz. Başka sitelerin adresleri tarayıcıda açılır.
- Açık pencere 127.0.0.1:8811'de yalnız KlinikKoç adreslerini açma isteğini dinler.
- Sayfaların yerel verisi (localStorage) `KlinikKoc\.pencere` klasöründe kalır. Tarayıcıda kalan eski veri
  pencereye taşınmaz.
- Pencere açılamazsa (WebView2 yoksa) program eskisi gibi tarayıcıya döner.

## Nasıl çalışıyor

`kurulum/klinikkoc.py` PyInstaller ile derlenir. Argümansız açılınca yukarıdaki kurulumu yapar; argümanla açılınca
**Python yorumlayıcısı gibi** davranır (`KlinikKoc.exe betik.py …`, `-c`, `-m`). KlinikKoç'un kodu alt süreçleri
`[sys.executable, betik, …]` ile başlattığı için (sunucunun yeniden başlatılması, MCP sunucusu, `komut.yazi`
yazıları) donmuş programda `sys.executable` bu program olur ve her şey değişiklik olmadan çalışır. Claude'un
ayarına da bu yüzden şu yazılır:

```json
"klinik-koc": { "command": "C:\\KlinikKoc\\KlinikKoc.exe", "args": ["C:\\KlinikKoc\\tools\\tahta-mcp.py"] }
```

Program `.python/secilen.txt`'ye kendini yazar; böylece `BASLAT-Windows.bat` da bu "Python"u kullanır.

## Kurulum sihirbazı (Windows, Inno Setup)

`python kurulum/derle.py --kurulum` → `KlinikKoc-Kurulum.exe` (kurulum/klinikkoc.iss; Inno Setup 6 gerekir). Normal
uygulamalar gibi: varsayılan yer `C:\Program Files\KlinikKoç` (bir kez yönetici izni; sihirbazdan kullanıcıya
özel kuruluma da geçilebilir).

Sihirbaz: lisans → kurulum yeri → **sürüm** (öğrenci / öğretmen) → **ses ve dil paketleri** (Piper, Pocket, Duyu,
anlam araması, PDF; kutucuklar) → kurulum → **sihirbazın kendi sayfasında** ilerleme çubuğu ve canlı günlükle
paketler iner, KlinikKoç Claude'a eklenir (terminal penceresi açılmaz; günlük `.pencere\kurulum-gunlugu.txt`'ye de yazılır)
→ bitiş (Claude'u yeniden başlatma notu). Başlat menüsüne, istenirse masaüstüne kısayol.

Yerleşim: `Program Files\KlinikKoç\` yalnız programı (`KlinikKoc.exe`, gömülü Python) ve `kurulum.json`'u
(seçilen sürüm) tutar. KlinikKoç'un dosyaları, dersler, paketler ve modeller kullanıcının
`%LOCALAPPDATA%\KlinikKoc\` klasöründedir (yazılabilir; KlinikKoç'un kendi "Güncelle" düğmesi orada çalışır);
kayıtlar `%APPDATA%\KlinikKoc\`. Daha önce `C:\KlinikKoc`'a aynı sürüm kurulduysa o kullanılır.

İkinci kopya kurulmaz: güncellemede klasör sayfası çıkmaz, başka klasör verilirse kurulum durur; "tüm kullanıcılar"
(Program Files) ile "yalnız benim için" kurulumdan biri varken öteki biçimde kurulum da durur (ne yapılacağını söyler).

Güncelleme: yeni `KlinikKoc-Kurulum.exe` üstüne kurulur (programın kendi denetimi de onu indirip sessiz çalıştırır);
yalnız Program Files değişir, **paketler ve dersler kalır**; sürüm ve paket seçimleri hatırlanır.

Kaldırma (Denetim Masası): Windows'un "kaldırılsın mı?" onayından sonra tek pencerede iki kutu: ☐ indirilen ses ve
dil paketleri, ☐ derslerim ve kayıtlarım (ikisi de boş gelir; ikincisi işaretlenince paketler de gider). Önce bu
programla çalışan KlinikKoç süreçleri (pencere, sunucu, Claude'un MCP sunucusu) kapatılır, Claude'daki `klinik-koc`
kaydı yalnız bu programı gösteriyorsa kaldırılır. Her adım kaldırma günlüğüne yazılır (`%TEMP%\Setup Log …`).
Sessiz kaldırma: `unins000.exe /VERYSILENT /PAKETLERISIL=1` ya da `/VERIYISIL=1`. Sihirbaz elle kurulmuş
`C:\KlinikKoc`'a dokunmaz.

Pencerenin başlık çubuğu KlinikKoç'un kendisi (`kurulum/baslik.py`): simge, "KlinikKoç" ve hemen yanında **Yardım**
menüsü; sağda küçült / büyüt / kapat. Boş yerinden sürüklenir, çift tıklayınca büyür, yan ve alt kenarlardan
boyutlandırılır. **Yardım** › Güncellemeleri denetle, Ses ve dil paketlerini kur, KlinikKoç
hakkında.

## Ses ve dil paketleri (`kurulum/paketler.py`)

KlinikKoç bazı özellikleri sonradan pip ile kurar. Program Python yerine geçerken bu istekleri uv'ye devreder:
`-m pip install` → `uv pip install --python <uv'nin Python 3.12'si> --target <KlinikKoc\.paketler ya da istenen yer>`;
`-m venv` → uv'nin Python 3.12'si. Program da CPython 3.12 olduğundan paketler onda çalışır (kararlı ABI'li
paketler için derlemeye `python3.dll` eklenir). İlk kurulumda program sorar ve KUR betiğinin adımlarını arka planda
çalıştırır; sonra **Yardım › Ses ve dil paketlerini kur** menüsünden de kurulur.

| Parça | Nereye | Boyut (denemede) |
|---|---|---|
| uv | `KlinikKoc\.uv\` | 60 MB |
| Python 3.12 (Pocket ve uv için) | `KlinikKoc\.python\` | 65 MB |
| Paketler: Piper, numpy, onnxruntime, tokenizers, pypdf | `KlinikKoc\.paketler\` | 180 MB |
| Ses modelleri (Piper; Pocket'in ~420 MB modeli) | `KlinikKoc\tools\.sesler\` | 500 MB |
| Anlam araması modeli | `KlinikKoc\.modeller\` | 135 MB |
| Duyu paketleri ve modeli | `%APPDATA%\KlinikKoc\duyu\` | 175 MB |
| Pocket ortamı (torch, isteğe bağlı) | `KlinikKoc\.ses-ortami\` | 920 MB |

## Güncelleme

İki katman vardır:

1. **KlinikKoç'un dosyaları**: programın kendi güncellemesi (`tools/surum.py`), exe'de de aynen çalışır. GitHub'daki
   `SURUM`'a bakar, ana ekranda "Güncelle" düğmesi çıkar; dersler, kayıtlar ve modeller korunur.
2. **Programın kendisi** (gömülü Python, başlatıcı, pencere; `kurulum/guncelleme.py`): her açılışta arka planda
   GitHub Releases'taki son sürüme bakar (en çok ~4 sn, açılışı bekletmez; internet ya da release yoksa sessiz).
   Daha yeni sürüm ve bu sürüme/sisteme uygun dosya varsa sorar; "Evet" denirse indirir, GitHub'ın verdiği SHA-256
   ile doğrular, `KlinikKoc.exe`'yi değiştirir (çalışan eski dosya `KlinikKoc.exe.eski` olur, sonraki açılışta
   silinir). Yeni program bir sonraki açılışta çalışır. "Hayır" denen sürüm bir daha sorulmaz. Dersler, kayıtlar,
   indirilen modeller, ses ortamı ve KlinikKoç dosyaları değişmez.

Elle denetim: pencerenin üstündeki **Yardım › Güncellemeleri denetle** ikisine birden hemen bakar (daha önce
"Hayır" denen program sürümünü de yeniden sorar) ve sonucu tek kutuda söyler; KlinikKoç dosyalarında yeni sürüm
varsa ana ekranı açar ("Güncelle" düğmesi orada). **Yardım › KlinikKoç hakkında** sürümleri ve klasörü gösterir.

Release'leri CI yapar: `v<SURUM>` etiketi itilince (etiket `SURUM` ile aynı olmalı) dört dosya eklenir:
`KlinikKoc-<Ogretmen|Ogrenci>-Windows.exe`, `…-Mac-AppleSilicon.zip`, `…-Mac-Intel.zip`. Depo
`KLINIK_KOC_DEPO` ile değiştirilir (vars. `drkemalustun-source/klinikkoc`); `KLINIK_KOC_GUNCELLEME=0` kapatır.

## Deneme

```
python kurulum/dene.py kurulum/derleme/dist/KlinikKoc-Ogrenci.exe
```

Geçici bir klasörde (gerçek Claude ayarına ve `C:\KlinikKoc`'a dokunmadan) programın Python yerine geçtiğini,
kurulumun sunucuyu açıp Claude ayarını yazdığını, kurulan programın MCP sunucusu olarak yanıt verdiğini, penceresinin
açıldığını, `webbrowser.open`'ın pencereye gittiğini ve pencere kapanınca sunucunun kapandığını dener (8810 boş olmalı).

## Bilinen sınırlar (deneme sürümü)

- **Ses ve dil paketleri ilk kurulumda indirilir** (yukarıdaki tabloya bakın): ~1,2 GB, Pocket dahil ~2,1 GB. Duyu'nun
  durum ekranı modeli "indirilmedi" gösterebilir (huggingface_hub 2.x'in eksik anlık görüntü denetimi; KlinikKoç'un
  kendi kodunda, exe'ye özgü değil); Duyu yine çalışır.
- **İmzasız.** Windows SmartScreen "Windows kişisel bilgisayarınızı korudu" uyarısı verir (Ek bilgi › Yine de
  çalıştır). Mac'te Gatekeeper açmayı reddeder (sağ tık › Aç, ya da Sistem Ayarları › Gizlilik ve Güvenlik ›
  Yine de Aç). Kalıcı çözüm: Windows için kod imzalama sertifikası, Mac için Apple Developer ID ile imza ve
  notarizasyon. PyInstaller'ın tek dosya programlarını bazı antivirüsler yanlışlıkla işaretleyebilir.
- **Tek dosya programı her açılışta kendini geçici klasöre açar** (~1-2 sn). Claude MCP sunucusunu başlatırken bu
  gecikme olur; sorun olursa Windows için de "tek klasör" (onedir) derlemesi kullanılabilir.
- **Konsol yok** (Windows'ta da konsolsuz "GUI" program): terminal penceresi hiç açılmaz; çift tıklamanın çıktısı
  `~/KlinikKoc-kurulum.log` dosyasına yazılır. Komut satırından `KlinikKoc.exe betik.py` çalıştırılınca çıktı
  terminalde görünmez (Claude'un boru ile başlattığı MCP sunucusu etkilenmez). Mac penceresi CI'da derleniyor,
  gerçek bir Mac'te denenmedi.
- **Claude'un başlattığı sunucu** (`tahta-mcp.py` sunucuyu kendisi açarsa) görünmez çalışır ve pencere kapanınca
  kapanmaz; Claude kapanınca ya da oturum kapanınca kapanır.
- Sesle yazma: pencerede `getUserMedia` ve `SpeechRecognition` var, ama mikrofon izni ve dikte pencerede elle
  denenmedi.
- Güncelleme: kurulu klasörün üstüne yazılmaz; yeni sürüm programın kendi güncellemesiyle gelir (bugünkü gibi).

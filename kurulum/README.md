# Tek dosya kurulum (deneme)

Öğrencinin Python kurmasına gerek kalmasın diye KlinikKoç'u Python gömülü **tek bir programla** dağıtma denemesi.
KlinikKoç'un kodu değişmez: program yalnız Python'u taşır, KlinikKoç'un dosyalarını olduğu gibi içinde getirir.

| Sistem  | Dosya                           | Nasıl derlenir                         |
|---------|---------------------------------|----------------------------------------|
| Windows | `KlinikKoc.exe` (~20 MB)        | Windows'ta `python kurulum/derle.py`   |
| Mac     | `KlinikKoc.app` (zip olarak)    | Mac'te `python kurulum/derle.py`       |

İkisi birden GitHub Actions ile derlenir: `.github/workflows/kurulum-derle.yml` (elle çalıştırılır ya da `v…`
etiketi itilince sürüm sayfasına eklenir).

## Öğrenci ne yapar

`KlinikKoc.exe`'ye (Mac'te `KlinikKoc.app`'e) çift tıklar. Program:

1. İçindeki KlinikKoç klasörünü sabit yerine açar: Windows'ta `C:\KlinikKoc`, Mac'te `~/KlinikKoc`.
   Orada zaten KlinikKoç varsa üstüne yazmaz, onu kullanır (dersler ve kayıtlar yerinde kalır).
2. Kendini de oraya kopyalar (`C:\KlinikKoc\KlinikKoc.exe`); indirilen dosya sonra silinebilir.
   Windows'ta masaüstüne "KlinikKoç" kısayolu koyar.
3. Claude masaüstü uygulamasına `klinik-koc` MCP sunucusunu kaydeder (`tools/tahta-mcp.py --kur`).
4. Yerel sunucuyu başlatır ve ana sayfayı tarayıcıda açar (`tools/sunucu.py --sayfa ana.html`).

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

## Deneme

```
python kurulum/dene.py kurulum/derleme/dist/KlinikKoc.exe
```

Geçici bir klasörde (gerçek Claude ayarına ve `C:\KlinikKoc`'a dokunmadan) programın Python yerine geçtiğini,
kurulumun sunucuyu açıp Claude ayarını yazdığını ve kurulan programın MCP sunucusu olarak yanıt verdiğini dener.

## Bilinen sınırlar (deneme sürümü)

- **`pip` yok.** Sonradan pip ile kurulan isteğe bağlı özellikler bu programla kurulamaz: Piper ve Pocket sesi,
  anlam araması, Duyu dikte, PDF okuma (pypdf). Çekirdek (sunucu, dersler, ders paketi ekleme, Claude araçları)
  çalışır. Çözüm seçenekleri: (a) bu paketleri derlemeye gömmek (boyut büyür: onnxruntime, numpy), (b) `-m pip`
  isteğinde `uv` ile aynı Python sürümüne uygun paketleri KlinikKoç klasörüne (`--target`) kurmak.
- **İmzasız.** Windows SmartScreen "Windows kişisel bilgisayarınızı korudu" uyarısı verir (Ek bilgi › Yine de
  çalıştır). Mac'te Gatekeeper açmayı reddeder (sağ tık › Aç, ya da Sistem Ayarları › Gizlilik ve Güvenlik ›
  Yine de Aç). Kalıcı çözüm: Windows için kod imzalama sertifikası, Mac için Apple Developer ID ile imza ve
  notarizasyon. PyInstaller'ın tek dosya programlarını bazı antivirüsler yanlışlıkla işaretleyebilir.
- **Tek dosya programı her açılışta kendini geçici klasöre açar** (~1-2 sn). Claude MCP sunucusunu başlatırken bu
  gecikme olur; sorun olursa Windows için de "tek klasör" (onedir) derlemesi kullanılabilir.
- **Mac'te pencere yoktur**: `.app` arka planda çalışır, çıktı `~/KlinikKoc-kurulum.log` dosyasına yazılır.
  Sunucu oturum kapanana kadar açık kalır.
- Güncelleme: kurulu klasörün üstüne yazılmaz; yeni sürüm programın kendi güncellemesiyle gelir (bugünkü gibi).

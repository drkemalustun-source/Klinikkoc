# Tek dosya kurulum: Python gerektirmeyen KlinikKoç

> **Bu PR birleştirilmek (merge) için açılmadı.** Amacı fikri ve çalışan denemeyi göstermek, görüşünüzü almaktır.
> Lütfen ana dala almayın; beğendiğiniz bir kısım olursa onu ayrı ve küçük bir PR olarak hazırlarız.

Bu klasör, KlinikKoç'u **öğrencinin hiçbir şey kurmadan** kullanabilmesi için hazırlanmış bir denemedir (PoC).
Öğrenci tek bir dosya indirir, çift tıklar; KlinikKoç kendi penceresinde açılır ve Claude'a kendini ekler.

Hocam, bu bir öneridir. Aşağıda ne yaptığı, KlinikKoç'un koduna
etkisi, nasıl deneneceği ve sizin karar vermeniz gerekenler var. Teknik ayrıntılar: [TEKNIK.md](TEKNIK.md).

## Neden?

Bugün `KUR-Windows` / `KUR-Mac` uygun Python'u kendisi buluyor ya da indiriyor; yine de öğrenci bir ZIP açıyor, doğru
betiği seçiyor ve bir terminal penceresi görüyor. Bu denemede Python programın içindedir; kurulum da, kaldırma da
öğrencinin alışık olduğu sihirbazla yapılır.

## Ne getiriyor?

| | Bugün (ZIP + KUR) | Bu deneme |
|---|---|---|
| İndirilen | Depo ZIP'i | `KlinikKoc-Kurulum.exe` (sihirbaz) ya da tek `KlinikKoc-Ogrenci.exe` |
| Python | Bulunur ya da indirilir | Programın içinde |
| Açıldığı yer | Tarayıcı | Kendi masaüstü penceresi (Windows: WebView2, Mac: WebKit) |
| Ses ve dil paketleri | KUR kurar | Sihirbazda kutucukla seçilir, ilerlemesi görünür |
| Güncelleme | "Güncelle" düğmesi | Aynı düğme + programın kendisi için GitHub Releases denetimi |
| Kaldırma | Klasör silinir | Denetim Masası; dersler ve kayıtlar ancak öğrenci işaretlerse silinir |

## KlinikKoç'un koduna etkisi

**Var olan hiçbir Python, JavaScript ya da HTML dosyası değişmez.** Eklenenler:

- `kurulum/`: başlatıcı, pencere, paket kurucu, güncelleme denetimi, derleme ve deneme betikleri
- `.github/workflows/kurulum-derle.yml`: dosyaları derleyen iş akışı
- `.gitignore`: iki satır (derleme çıktısı ve pencerenin yerel verisi)

Program yalnız Python'u taşır; KlinikKoç'un dosyaları olduğu gibi içine konur ve çalıştırılır. ZIP, `KUR-*` ve
`BASLAT-*` yolu eskisi gibi çalışmaya devam eder. Vazgeçmek için bu klasörü ve iş akışını silmek yeter.

## Nasıl denenir?

**Windows'ta derleyip açmak** (Python 3.12 ile, depo klasöründe):

```
python -m pip install "pyinstaller==6.*" "pywebview==6.*" pillow
python kurulum/derle.py
```

Çıkan `kurulum/derleme/dist/KlinikKoc-Ogrenci.exe` (ya da `KlinikKoc-Ogretmen.exe`) dosyasına çift tıklayın.
Sihirbazı da üretmek için [Inno Setup 6](https://jrsoftware.org/isdl.php) kurup `python kurulum/derle.py --kurulum`
çalıştırın. Mac'te aynı `derle.py` komutu `.app` içeren bir zip üretir.

**GitHub'da derlemek:** iş akışı ana dala girdikten sonra Actions › *Kurulum dosyalarını derle* › *Run workflow*.

**Kendiliğinden deneme** (geçici klasörde çalışır, gerçek Claude ayarına dokunmaz; açık KlinikKoç varsa önce kapatın):

```
python kurulum/dene.py kurulum/derleme/dist/KlinikKoc-Ogrenci.exe
```

## Öğrenciye yayımlamak

`SURUM` ile aynı adı taşıyan bir etiket (ör. `v4.1.5`) itildiğinde iş akışı dosyaları derler, dener ve o sürümün
GitHub Releases sayfasına ekler. Etiket itilmedikçe hiçbir şey yayımlanmaz.

## Bilinen eksikler

- **Program imzasız.** Windows SmartScreen ve Mac Gatekeeper uyarı verir. Kalıcı çözüm ücretli bir Windows kod
  imzalama sertifikası ve Apple Developer hesabıdır.
- **Mac sürümü gerçek bir Mac'te denenmedi**, iş akışı da henüz GitHub'da çalıştırılmadı. Denemeler Windows 11'de yapıldı.
- Pencerede mikrofonla yazma (dikte) elle denenmedi.
- Ses ve dil paketleri yine internetten iner: yaklaşık 1,2 GB, doğal ses (Pocket) ile yaklaşık 2,1 GB.

## Sizin kararınız gerekenler

1. Tek dosya kurulum ana dağıtım yolu mu olsun, yoksa ZIP'in yanında bir seçenek mi?
2. İmzalama için sertifika alınacak mı? Alınmazsa öğrencilere uyarıyı nasıl geçecekleri anlatılmalı.
3. Yalnız sihirbaz mı, yalnız tek `.exe` mi, yoksa ikisi birden mi yayımlansın?

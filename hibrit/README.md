# Hibrit model: tahta ve Claude sohbeti tek pencerede

> **Bu PR birleştirilmek (merge) için açılmadı.** Amacı fikri ve çalışan denemeyi göstermek, görüşünüzü almaktır.
> Lütfen ana dala almayın; beğendiğiniz bir kısım olursa onu ayrı ve küçük bir PR olarak hazırlarız.

Bu klasör, KlinikKoç'un **merkezi bir sunucuda** çalışıp öğrenciye Claude'un içinde tek pencere olarak açıldığı bir
denemedir (PoC). Solda tahta, sağda Claude sohbeti vardır; öğrenci bilgisayarına Python ya da MCP sunucusu kurmaz.

Hocam, bu bir öneridir ve öğrenciye verilecek hâlde değildir: amacı bu yolun mümkün olduğunu göstermek ve yönüne
birlikte karar vermektir. Teknik ayrıntılar: [TEKNIK.md](TEKNIK.md).

## Nasıl çalışıyor?

1. KlinikKoç'un Python tarafı (dersler, kayıtlar, arama, ses, tahta) bir sunucuda, Docker içinde çalışır.
2. `tools/uzak_mcp.py` aynı araçları internet üzerinden, claude.ai'ye eklenebilen bir **özel bağlayıcı** olarak sunar.
3. Tahta sayfası Claude'da bir **artifact** olarak yayımlanır. Öğrenci onu açar ya da uygulama gibi kurar.

## Bugünkü düzenle farkı

| | Bugün | Hibrit deneme |
|---|---|---|
| Öğrencinin bilgisayarında | KlinikKoç, Python, Claude masaüstü | Yalnız Claude |
| Tahta ve sohbet | Ayrı pencereler | Tek pencere |
| Güncelleme | Her öğrenci kendi günceller | Sunucuda bir kez |
| Öğrenci kayıtları | Yalnız öğrencinin bilgisayarında | **Sunucuda** |
| İşletme | Yok | Sunucu, adres, bakım ve yedek gerekir |

## KlinikKoç'un koduna etkisi

**Var olan hiçbir Python, JavaScript ya da HTML dosyası değişmez.** Eklenenler:

- `hibrit/`: artifact'ın köprü, sohbet ve dikte betikleri, paketleyici, Docker dosyaları
- `tools/uzak_mcp.py`: `tahta-mcp.py`'yi değiştirmeden HTTP üzerinden sunar
- `.dockerignore`

Bilgisayara kurulan bugünkü sürüm aynen çalışmaya devam eder. Vazgeçmek için bu dosyaları silmek yeter.

## Nasıl denenir?

Docker ve özel bağlayıcı ekleyebilen bir Claude hesabı gerekir.

1. Depo klasöründe `hibrit/.env` dosyası oluşturup uzun, gizli bir metin yazın (bu dosya depoya girmez):
   ```
   KLINIKKOC_ANAHTAR=uzun-gizli-bir-metin
   ```
2. Sunucuyu başlatın. İlk kurulumda doğal ses için yaklaşık 1 GB iner; atlamak için aynı dosyaya `POCKET=0` ekleyin.
   ```
   docker compose -f hibrit/docker-compose.yml --env-file hibrit/.env up --build -d
   docker compose -f hibrit/docker-compose.yml --env-file hibrit/.env logs tunel
   ```
   İkinci komutun çıktısında `https://….trycloudflare.com` adresi görünür.
3. claude.ai › Ayarlar › Bağlayıcılar › Özel bağlayıcı ekle. Ad tam olarak **KlinikKoç**, adres
   `https://….trycloudflare.com/mcp/<anahtar>`.
4. `python hibrit/paketle.py` çalıştırın; `hibrit/dagitim/` klasörünü Claude'a artifact olarak yayımlatın, açın ve
   **Derse başla**'ya basın.

Denemeyi kapatmak için `docker compose -f hibrit/docker-compose.yml --env-file hibrit/.env down`.

## Öğrenciye açılmadan önce çözülmesi gerekenler

- **Tek kullanıcılıktır.** Sunucudaki tahta herkes için ortaktır; aynı anda iki öğrenci birbirinin tahtasını görür.
  Öğrenci başına oturum ve gerçek giriş (OAuth) gerekir.
- **Güvenlik deneme düzeyindedir.** Anahtar adresin içindedir ve sunucu günlüğüne de yazılır; adresi bilen herkes
  sunucuya erişir. Bu hâliyle gerçek öğrenci kaydı konmamalıdır.
- **Kayıtlar öğrencinin bilgisayarından çıkar.** KlinikKoç'un bugünkü "kayıtlar yalnız bu bilgisayarda" sözü bu
  modelde geçerli değildir; kişisel verilerin korunması (KVKK) ayrıca değerlendirilmelidir.
- Ders hazırlama sihirbazı, kayıtlı anlatım oynatıcısı ve ders videoları bu pencerede yoktur.
- Claude bu modelde ders görsellerine ve tahtanın görüntüsüne bakamaz.

## Sizin kararınız gerekenler

1. KlinikKoç'un merkezi bir sunucuda çalışmasını ister misiniz? Sunucuyu ve masrafını kim üstlenir?
2. Öğrenci kayıtlarının sunucuda tutulması kabul edilebilir mi?
3. Yanıt evetse ilk iş çok kullanıcılı oturum ve giriş olmalıdır; bu denemenin devamı ona göre planlanır.

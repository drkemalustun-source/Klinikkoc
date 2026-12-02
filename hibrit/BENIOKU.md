# KlinikKoç hibrit deneme (poc/hibrit-uygulama)

Amaç: öğrenci Claude masaüstüne MCP kaydetmeden, Python kurmadan KlinikKoç'u **tek pencerede** kullansın:
tahta solda, Claude sohbeti sağda. Python tarafı (kayıt, arama, makale, ses, tahta kuyruğu) merkezi sunucuda
olduğu gibi çalışır.

```
Claude uygulaması (install as app)                 Merkezi sunucu (Docker)
┌──────────────────────────────────────┐          ┌──────────────────────────────────┐
│ artifact: canli.html + hibrit/       │  mcp     │ tools/uzak_mcp.py  (HTTP MCP)    │
│  ├ sohbet.js  → sample(tools=…) ─────┼─────────►│   └ tools/tahta-mcp.py (aynen)   │
│  └ kopru.js   → /api/canli/* ────────┼─ kopru ─►│ tools/sunucu.py (aynen, :8810)   │
└──────────────────────────────────────┘          │   └ Pocket TTS, kayıtlar, arama  │
           ▲ claude.ai bağlayıcısı "KlinikKoç"     └──────────────────────────────────┘
           └──────────── https://<tünel>/mcp/<anahtar> ◄── cloudflared
```

- `tools/uzak_mcp.py`: tahta-mcp.py'yi değiştirmeden HTTP üzerinden sunar; `kopru` (sayfanın /api isteklerini
  sunucu.py'ye iletir) ve `talimat` araçlarını ekler.
- `hibrit/kopru.js`: sayfanın ağı yok; canli.js'in ve ana ekranın /api/canli, /api/duyu, /api/ana, /api/makale
  isteklerini bağlayıcıya yönlendirir. Ders dosyaları (lessons/...) artifact'a gömülmez, sunucudan gelir; görseller
  blob adresine çevrilir. Büyük yüklemeler (ders paketi .zip, PDF) 512 KB'lık parçalarla gider.
- `hibrit/cerceve.js`: ana ekranı (ana.html) tahtanın üstünde çerçevede açar; istekleri üst sayfanın köprüsünden
  geçirir. "Seçilenlerle çalış → Tahtayı aç" ana ekranı kapatır ve Claude seçilen dersle başlar.
- `hibrit/sohbet.js`: tahtanın yanındaki sohbet; öğrencinin sözü (tahtadaki yazı kutusu / mikrofon) Claude'a gider,
  Claude araçları sunucuda çalıştırır.
- `hibrit/paketle.py`: artifact olarak yayımlanacak klasörü üretir (hibrit/dagitim/): `python3 hibrit/paketle.py`.
  Uzak kipte kapalı istekler (tools/uzak_mcp.py): program güncelleme/geri alma, ortak klasör, sunucuda klasör açma.

## Çalıştırma

```
KLINIKKOC_ANAHTAR=<uzun-gizli-metin> docker compose -f hibrit/docker-compose.yml up --build
docker compose -f hibrit/docker-compose.yml logs tunel   # https://<rastgele>.trycloudflare.com
```
claude.ai › Ayarlar › Bağlayıcılar › Özel bağlayıcı ekle: ad **KlinikKoç**, adres
`https://<rastgele>.trycloudflare.com/mcp/<anahtar>`. Sonra yayımlanan artifact'ı açın ("Install as app" ile
uygulama olarak kurulabilir) ve **Derse başla**'ya basın.

## Bilinen sınırlar (deneme)
- Tek kullanıcı, tek tahta: sunucudaki tahta kuyruğu herkes için ortak. Gerçek kullanımda OAuth ve öğrenci başına
  oturum gerekir.
- Anahtar adreste duruyor; geçici tünel adresi her açılışta değişir.
- Ses (wav) bağlayıcı yanıtında base64 gelir; büyük yanıt ve gecikme ölçülmeli.
- `sample` belleksiz: talimat + egitmen_hazirla sonucu (~30 KB) her turda yeniden gönderilir.
- `gorsel_bak` ve `tahta_durumu(goruntu)` Claude'a resim iletemez.
- Ana ekranda ayrı sayfa isteyen bölümler (ders hazırlama sihirbazı, çizim şablonları, kılavuz) ve kayıtlı
  anlatım oynatıcısı yok. Ders videoları (büyük dosyalar) bağlayıcıdan geçirilmez.
- Ders paketleri ve kayıtlar Docker birimlerinde (klinikkoc-dersler, klinikkoc-veri) kalır.

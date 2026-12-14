#!/usr/bin/env python3
"""KlinikKoç hibrit deneme: canlı tahtayı Claude artifact'ı olarak yayımlanacak klasöre paketler.

  python3 hibrit/paketle.py [--cikis hibrit/dagitim]

Çıktı klasörü (hibrit/dagitim/, depoya girmez):
  index.html       canli.html'den üretilir: köprü (hibrit/kopru.js), sohbet paneli (hibrit/sohbet.js),
                   Claude'a verilecek araçların şemaları ve masaüstü uygulaması bildirimi eklenir.
  config.js, css/, js/, icons/, hibrit/   canli.html'in kullandığı dosyalar (değiştirilmeden kopyalanır)
  ana.html         ana ekran (çerçevede açılır; hibrit/cerceve.js)
  Dersler pakete girmez: sayfa ders dosyalarını sunucudan kopru (dosya/lessons/...) ile çeker.
  dosyalar.json    Artifact yayımlarken 'files' olarak verilecek liste
Sunucu tarafı: tools/uzak_mcp.py. Bağlayıcının claude.ai'deki adı "KlinikKoç" olmalı (hibrit/kopru.js SUNUCU).
"""
import argparse
import html
import json
import os
import re
import shutil
import sys

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KOK, "tools"))
from mcp_araclar import ARACLAR  # noqa: E402

# Claude'a sayfa aracı olarak verilenler (sample'da araç sayısı sınırlı; resim döndürenler çıkarıldı).
# Sıra önceliktir: sample'ın araç sayısı sınırı düşükse sondakiler verilmez (hibrit/sohbet.js).
CLAUDE_ARACLARI = ["tahtayi_ac", "egitmen_hazirla", "tahta", "bekle", "soru_sor", "kayit_yaz", "bilgi_ara",
                   "calisma_secimi", "dersler", "ders_oku", "tahta_durumu", "anlatima_devam", "durdur", "kayit_oku",
                   "vakalar", "vaka_oku", "ders_bitir", "rapor_yaz", "karne", "tekrar_listesi", "tekrar_karti_yaz",
                   "sinav_hazirla", "sinav_plani_kaydet", "sinav_baslat", "sinav_cevap", "sinav_bitir",
                   "program_onerisi", "videolar", "makaleler"]
# Ana ekranda (çerçevede) gizlenen bölümler: ayrı sayfa (sihirbaz, şablon galerisi) isteyenler.
ANA_GIZLI = ["sablon", "hazirla"]
SAYFA_ARACLARI = ["kopru", "talimat"]  # yalnız sayfanın kendisi çağırır
SUNUCU_ADI = "KlinikKoç"


def ekle(cikis, goreli):
    hedef = os.path.join(cikis, goreli)
    os.makedirs(os.path.dirname(hedef), exist_ok=True)
    shutil.copy2(os.path.join(KOK, goreli), hedef)


def surum_ozeti(cikis, yol):
    import hashlib
    return hashlib.sha256(open(os.path.join(cikis, yol), "rb").read()).hexdigest()[:8]


def surumle(cikis, sayfa):
    """Önbellek kırıcı: kurulu uygulama ve tarayıcı eski betiği tutmasın diye her yerel betik/stil ?v=<özet> alır."""
    def degistir(m):
        yol = m.group(2)
        if yol.startswith(("http", "//")) or not os.path.isfile(os.path.join(cikis, yol)):
            return m.group(0)
        return '%s="%s?v=%s"' % (m.group(1), yol, surum_ozeti(cikis, yol))
    return re.sub(r'(src|href)="([^"?#]+\.(?:js|css))"', degistir, sayfa)


def ana_ekrani_hazirla(cikis):
    """ana.html'i çerçevede açılacak biçimde kopyalar (ayrı sayfa: iskeleti kalır). Döndürdüğü adres sürümlüdür."""
    for yol in ("css/kil.css", "js/ana.js"):
        ekle(cikis, yol)
    ana_js = os.path.join(cikis, "js", "ana.js")
    with open(ana_js, encoding="utf-8") as f:
        icerik = f.read()
    # Uygulamada Claude sohbeti yan paneldedir; masaüstü uygulamasına yazmak gerekmez.
    icerik = icerik.replace("Şimdi Claude masaüstü uygulamasına şunu yazın (ya da yalnızca “seçtiklerimi çalışalım” deyin):",
                            "“Tahtayı aç”a basınca Claude şu cümleyle derse başlar:")
    icerik = icerik.replace("Şimdi Claude masaüstü uygulamasına şunu yazın (ya da yalnızca “sınav olmak istiyorum” deyin):",
                            "“Tahtayı aç”a basınca Claude şu cümleyle sınava başlar:")
    icerik = icerik.replace("Claude masaüstü uygulamasına şunu yazın:", "“Tahtayı aç”a basınca Claude şu cümleyle başlar:")
    icerik = icerik.replace("  let OZ = null;", "  for (let i = BOLUMLER.length - 1; i >= 0; i--) if (%s.includes(BOLUMLER[i].id)) BOLUMLER.splice(i, 1);\n  let OZ = null;"
                            % json.dumps(ANA_GIZLI), 1)
    with open(ana_js, "w", encoding="utf-8") as f:
        f.write(icerik)
    sayfa = open(os.path.join(KOK, "ana.html"), encoding="utf-8").read()
    sayfa = sayfa.replace('<script src="js/ana.js"></script>',
                          '<script src="hibrit/cerceve.js"></script>\n  <script src="js/ana.js"></script>')
    # Merkezi sunucuda anlamsız olanlar: güncelleme, ortak klasör uyarısı, kılavuz (ayrı sayfa).
    sayfa = sayfa.replace("</head>", "  <style>#guncelle, #ortakUyari, #ustKilavuz { display: none !important; }</style>\n</head>")
    sayfa = surumle(cikis, sayfa)
    open(os.path.join(cikis, "ana.html"), "w", encoding="utf-8").write(sayfa)
    return "ana.html?v=" + surum_ozeti(cikis, "ana.html")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--ders", help="(isteğe bağlı) pakete gömülecek ders klasörü; verilmezse dersler sunucudan gelir")
    a.add_argument("--cikis", default=os.path.join(KOK, "hibrit", "dagitim"))
    g = a.parse_args()
    # Dersler pakete gömülmez: sayfa ders dosyalarını sunucudan (kopru dosya/lessons/...) çeker.
    ders_id = os.path.basename(os.path.abspath(g.ders).rstrip("/\\")) if g.ders else ""
    if os.path.exists(g.cikis):
        shutil.rmtree(g.cikis)
    os.makedirs(g.cikis)

    sayfa = open(os.path.join(KOK, "canli.html"), encoding="utf-8").read()
    betikler = re.findall(r'<script src="([^"]+)"></script>', sayfa)
    stiller = re.findall(r'<link rel="stylesheet" href="([^"]+)">', sayfa)
    for yol in betikler + stiller + ["icons/icon.svg"]:
        ekle(g.cikis, yol)
    for ad in ("kopru.js", "sohbet.js", "hibrit.css", "cerceve.js"):
        ekle(g.cikis, os.path.join("hibrit", ad))
    ana_sayfa = ana_ekrani_hazirla(g.cikis)
    # Açılış yazısı masaüstü uygulamasını anıyor; uygulamada sohbet sağ paneldedir.
    canli_js = os.path.join(g.cikis, "js", "canli.js")
    with open(canli_js, encoding="utf-8") as f:
        icerik = f.read()
    icerik = icerik.replace("Claude masaüstü uygulamasında bir konu isteyin; tahtayı Claude yönetecek.",
                            "Sağdaki panelden \"Derse başla\"ya basın ya da aşağıya yazın; tahtayı Claude yönetecek.")
    with open(canli_js, "w", encoding="utf-8") as f:
        f.write(icerik)

    tanimlar = {t["name"]: t for t in ARACLAR}
    araclar = [{"name": n, "description": tanimlar[n]["description"], "inputSchema": tanimlar[n]["inputSchema"]}
               for n in CLAUDE_ARACLARI]
    araclar_json = json.dumps(araclar, ensure_ascii=False).replace("<", "\\u003c")
    manifest = json.dumps({"permissions": []})
    sayfa = sayfa.replace("<title>Canlı Tahta</title>", "<title>KlinikKoç</title>")
    sayfa = sayfa.replace('<link rel="stylesheet" href="css/canli.css">',
                          '<link rel="stylesheet" href="css/canli.css">\n  <link rel="stylesheet" href="hibrit/hibrit.css">')
    sayfa = sayfa.replace('<script src="config.js"></script>',
                          '<script src="hibrit/kopru.js"></script>\n  <script src="config.js"></script>')
    sayfa = sayfa.replace('<script src="js/canli.js"></script>',
                          '<script src="js/canli.js"></script>\n'
                          '  <script type="application/json" id="claude-artifacts-manifest">%s</script>\n'
                          '  <script type="application/json" id="kk-araclar">%s</script>\n'
                          '  <script type="text/plain" id="kk-ders">%s</script>\n'
                          '  <script type="text/plain" id="kk-ana">%s</script>\n'
                          '  <script src="hibrit/sohbet.js"></script>' % (manifest, araclar_json, html.escape(ders_id),
                                                                         html.escape(ana_sayfa)))
    # Artifact yayımı sayfayı kendi <!doctype html><head><body> iskeletine sarar: iskelet çıkarılır, başlık,
    # stiller ve gövde içeriği kalır (charset/viewport iskelette var).
    bas = re.search(r"<head>(.*?)</head>", sayfa, re.S).group(1)
    bas = "\n".join(x for x in bas.splitlines() if "<meta " not in x)
    govde = re.search(r"<body>(.*)</body>", sayfa, re.S).group(1)
    sayfa = bas.strip() + "\n" + govde.strip() + "\n"
    sayfa = surumle(g.cikis, sayfa)
    open(os.path.join(g.cikis, "index.html"), "w", encoding="utf-8").write(sayfa)

    dosyalar = []
    for kok, _, adlar in os.walk(g.cikis):
        for ad in adlar:
            goreli = os.path.relpath(os.path.join(kok, ad), g.cikis).replace(os.sep, "/")
            if goreli not in ("index.html", "dosyalar.json"):
                dosyalar.append(goreli)
    dosyalar.sort()
    yetenekler = {"sample": {}, "mcp": {"servers": [{"server": SUNUCU_ADI, "tools": CLAUDE_ARACLARI + SAYFA_ARACLARI}]},
                  "desktop": {}}
    json.dump({"dosyalar": dosyalar, "yetenekler": yetenekler}, open(os.path.join(g.cikis, "dosyalar.json"), "w",
              encoding="utf-8"), ensure_ascii=False, indent=1)
    boyut = sum(os.path.getsize(os.path.join(g.cikis, f)) for f in dosyalar)
    print("Paket: %s · %d dosya · %.1f MB · %d araç" % (g.cikis, len(dosyalar) + 1, boyut / 1e6, len(CLAUDE_ARACLARI)))


if __name__ == "__main__":
    main()

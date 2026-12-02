#!/usr/bin/env python3
"""KlinikKoç hibrit deneme: canlı tahtayı Claude artifact'ı olarak yayımlanacak klasöre paketler.

  python3 hibrit/paketle.py --ders lessons/peri-implantitis-cerrahi [--cikis hibrit/dagitim]

Çıktı klasörü (hibrit/dagitim/, depoya girmez):
  index.html       canli.html'den üretilir: köprü (hibrit/kopru.js), dikte (hibrit/dikte.js), sohbet paneli (hibrit/sohbet.js),
                   Claude'a verilecek araçların şemaları ve masaüstü uygulaması bildirimi eklenir.
  config.js, css/, js/, icons/, hibrit/   canli.html'in kullandığı dosyalar (değiştirilmeden kopyalanır)
  lessons/<ders>/  tahtada gösterilecek ders görselleri ve dosyaları (sayfa sunucudan dosya çekemez)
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
# Claude'a sayfa aracı olarak verilenler, ÖNCELİK SIRASIYLA. Görünüm araç sayısını sınırlıyorsa
# (sample.limits().tools.maxCount) hibrit/sohbet.js listeyi bu sırayla keser; sınav araçlarını yalnız sınav
# kipinde, gorsel_bak'ı yalnız resim gönderilebiliyorsa verir.
CLAUDE_ARACLARI = ["tahtayi_ac", "egitmen_hazirla", "tahta", "soru_sor", "kayit_yaz", "kayit_oku", "bilgi_ara",
                   "ders_oku", "dersler", "tahta_durumu", "bekle", "anlatima_devam", "durdur", "gorsel_bak",
                   "vakalar", "vaka_oku", "sinav_hazirla", "ders_bitir", "videolar", "tekrar_listesi", "karne",
                   "tekrar_karti_yaz", "degerlendirme_notu", "rapor_yaz", "program_onerisi",
                   "sinav_plani_kaydet", "sinav_baslat", "sinav_cevap", "sinav_bitir"]
SAYFA_ARACLARI = ["kopru", "talimat"]  # yalnız sayfanın kendisi çağırır
SUNUCU_ADI = "KlinikKoç"


def ekle(cikis, goreli):
    hedef = os.path.join(cikis, goreli)
    os.makedirs(os.path.dirname(hedef), exist_ok=True)
    shutil.copy2(os.path.join(KOK, goreli), hedef)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--ders", required=True, help="ders klasörü, ör. lessons/peri-implantitis-cerrahi")
    a.add_argument("--cikis", default=os.path.join(KOK, "hibrit", "dagitim"))
    g = a.parse_args()
    ders_klasoru = os.path.abspath(g.ders)
    ders_id = os.path.basename(ders_klasoru.rstrip("/\\"))
    if os.path.exists(g.cikis):
        shutil.rmtree(g.cikis)
    os.makedirs(g.cikis)

    sayfa = open(os.path.join(KOK, "canli.html"), encoding="utf-8").read()
    betikler = re.findall(r'<script src="([^"]+)"></script>', sayfa)
    stiller = re.findall(r'<link rel="stylesheet" href="([^"]+)">', sayfa)
    for yol in betikler + stiller + ["icons/icon.svg"]:
        ekle(g.cikis, yol)
    for ad in ("kopru.js", "dikte.js", "sohbet.js", "hibrit.css"):
        ekle(g.cikis, os.path.join("hibrit", ad))

    tanimlar = {t["name"]: t for t in ARACLAR}
    araclar = [{"name": n, "description": tanimlar[n]["description"], "inputSchema": tanimlar[n]["inputSchema"]}
               for n in CLAUDE_ARACLARI]
    araclar_json = json.dumps(araclar, ensure_ascii=False).replace("<", "\\u003c")
    manifest = json.dumps({"permissions": []})
    sayfa = sayfa.replace("<title>Canlı Tahta</title>", "<title>KlinikKoç</title>")
    sayfa = sayfa.replace('<link rel="stylesheet" href="css/canli.css">',
                          '<link rel="stylesheet" href="css/canli.css">\n  <link rel="stylesheet" href="hibrit/hibrit.css">')
    sayfa = sayfa.replace('<script src="config.js"></script>',
                          '<script src="hibrit/kopru.js"></script>\n  <script src="hibrit/dikte.js"></script>\n'
                          '  <script src="config.js"></script>')
    sayfa = sayfa.replace('<script src="js/canli.js"></script>',
                          '<script src="js/canli.js"></script>\n'
                          '  <script type="application/json" id="claude-artifacts-manifest">%s</script>\n'
                          '  <script type="application/json" id="kk-araclar">%s</script>\n'
                          '  <script type="text/plain" id="kk-ders">%s</script>\n'
                          '  <script src="hibrit/sohbet.js"></script>' % (manifest, araclar_json, html.escape(ders_id)))
    # Artifact yayımı sayfayı kendi <!doctype html><head><body> iskeletine sarar: iskelet çıkarılır, başlık,
    # stiller ve gövde içeriği kalır (charset/viewport iskelette var).
    bas = re.search(r"<head>(.*?)</head>", sayfa, re.S).group(1)
    bas = "\n".join(x for x in bas.splitlines() if "<meta " not in x)
    govde = re.search(r"<body>(.*)</body>", sayfa, re.S).group(1)
    sayfa = bas.strip() + "\n" + govde.strip() + "\n"
    open(os.path.join(g.cikis, "index.html"), "w", encoding="utf-8").write(sayfa)

    hedef_ders = os.path.join(g.cikis, "lessons", ders_id)
    shutil.copytree(ders_klasoru, hedef_ders, ignore=shutil.ignore_patterns("audio", "videolar", "kaynaklar", "*.pdf"))
    json.dump({"lessons": [{"id": ders_id, "path": "lessons/%s/" % ders_id}]},
              open(os.path.join(g.cikis, "lessons", "katalog.json"), "w", encoding="utf-8"), ensure_ascii=False)

    dosyalar = []
    for kok, _, adlar in os.walk(g.cikis):
        for ad in adlar:
            goreli = os.path.relpath(os.path.join(kok, ad), g.cikis).replace(os.sep, "/")
            if goreli not in ("index.html", "dosyalar.json"):
                dosyalar.append(goreli)
    dosyalar.sort()
    yetenekler = {"sample": {"images": True}, "dictation": {}, "mcp": {"servers": [{"server": SUNUCU_ADI, "tools": CLAUDE_ARACLARI + SAYFA_ARACLARI}]},
                  "desktop": {}}
    json.dump({"dosyalar": dosyalar, "yetenekler": yetenekler}, open(os.path.join(g.cikis, "dosyalar.json"), "w",
              encoding="utf-8"), ensure_ascii=False, indent=1)
    boyut = sum(os.path.getsize(os.path.join(g.cikis, f)) for f in dosyalar)
    print("Paket: %s · %d dosya · %.1f MB · ders: %s" % (g.cikis, len(dosyalar) + 1, boyut / 1e6, ders_id))


if __name__ == "__main__":
    main()

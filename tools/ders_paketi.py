#!/usr/bin/env python3
"""KlinikKoç ders paketi: öğretmenin hazırladığı tek bir dersin zip'ini bu bilgisayara kurar.

Bir ders paketi, içinde tek bir ders klasörü olan bir zip'tir:
  <ders-kimligi>/ders.json ya da egitmen.json   (en az biri)
  <ders-kimligi>/kaynaklar/kaynaklar.json        (makale listesi: künye + DOI; abonelikli PDF yoktur)
  <ders-kimligi>/vakalar/..., assets/..., ...

Kurulunca ders lessons/<ders-kimligi>/ klasörüne açılır ve ders listesine eklenir. Sonra makale bulucu
listedeki makaleleri indirmeye başlar (tools/makale_bulucu.py).

Kullanım:
  python tools/ders_paketi.py --yukle <paket.zip> [--uzerine]
  python tools/ders_paketi.py --olustur <ders-klasoru> [--cikis <paket.zip>]   (hazır bir ders klasöründen paket yapar)
"""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ortak  # noqa: E402

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EN_BUYUK = 500 * 1024 * 1024     # açılmış toplam boyut sınırı
EN_COK_DOSYA = 5000
# Pakete hiç girmemesi gereken, öğrencinin bilgisayarında üretilen klasörler: gelirse atlanır.
ATLA = ("makale-metin/", "audio/")
# Sihirbazın Paketle'si kurulu derse bıraktığı liste: o dersin dosyalarından hangilerini Paketle üretti (sihirbaz.py).
# Yeniden paketlemede yalnız bunlar yenilenir ya da silinir; öğretmenin elle eklediği dosyalar yerinde kalır.
URETILEN_DOSYASI = ".paketle-uretilen.json"


from depo_json import oku as _json_oku  # noqa: E402  (tek okuyucu: dosya yoksa ya da bozuksa varsayılan)

# Ders dosyası (ders.json, egitmen.json) yeni şekil ya da komut kullanıyorsa gereken_surum taşır (komut_denetle.py).
# Program o sürümden eskiyse dersin bazı çizimleri eksik görünür: paket kurulmaz, kurulu ders için uyarı verilir.
SURUM_ILETISI = "Bu ders KlinikKoç %s ya da sonrası ister; önce programı güncelleyin."


def gereken_surum(*ders_dosyalari):
    """Ders dosyalarının (ders.json, egitmen.json içerikleri) istediği en yeni program sürümü; istemiyorlarsa None."""
    import surum
    bulunan = [d["gereken_surum"].strip() for d in ders_dosyalari
               if isinstance(d, dict) and isinstance(d.get("gereken_surum"), str) and d["gereken_surum"].strip()]
    return max(bulunan, key=surum._sayilar) if bulunan else None


def surum_uyarisi(gereken):
    """Ders bu programdan yeni bir sürüm istiyorsa öğrenciye gösterilecek ileti; istemiyorsa None.
    Karşılaştırma güncelleme denetimindekiyle aynıdır (surum.yeni_mi)."""
    import surum
    return SURUM_ILETISI % gereken if gereken and surum.yeni_mi(gereken) else None


def kurulu_dersin_surum_uyarisi(ders):
    """Bu bilgisayarda kurulu ders (lessons/<ders>) bu programdan yeni bir sürüm istiyorsa ileti; istemiyorsa None."""
    klasor = os.path.join(KOK, "lessons", ders)
    return surum_uyarisi(gereken_surum(_json_oku(os.path.join(klasor, "ders.json")), _json_oku(os.path.join(klasor, "egitmen.json"))))


def _paketin_gereken_surumu(z, alinacak):
    dosyalar = []
    for i, ic in alinacak:
        if ic in ("ders.json", "egitmen.json"):
            try:
                dosyalar.append(json.loads(z.read(i).decode("utf-8")))
            except (ValueError, UnicodeDecodeError):
                pass  # bozuk dosya: sürüm bilinmiyor (kurulum eskisi gibi sürer)
    return gereken_surum(*dosyalar)


def paketi_incele(z):
    """Zip'i açmadan denetler. (ders kimliği, alınacak dosyalar) döndürür; uygun değilse ValueError."""
    adlar = [i for i in z.infolist() if not i.is_dir()]
    if not adlar:
        raise ValueError("Paket boş.")
    if len(adlar) > EN_COK_DOSYA:
        raise ValueError("Pakette çok fazla dosya var.")
    kokler = set()
    toplam = 0
    alinacak = []
    for i in adlar:
        ad = i.filename.replace("\\", "/")
        if ad.startswith("/") or re.match(r"^[A-Za-z]:", ad) or ".." in ad.split("/"):
            raise ValueError("Pakette güvensiz bir dosya yolu var: %s" % ad)
        if ad.startswith("__MACOSX/") or os.path.basename(ad) in (".DS_Store", "Thumbs.db"):
            continue
        parca = ad.split("/", 1)
        if len(parca) < 2:
            raise ValueError("Paketin içinde tek bir ders klasörü olmalı (dosya kökte: %s)." % ad)
        kokler.add(parca[0])
        if any(parca[1].startswith(a) for a in ATLA):
            continue
        toplam += i.file_size
        alinacak.append((i, parca[1]))
    if toplam > EN_BUYUK:
        raise ValueError("Paket açılınca çok büyük (en çok 500 MB).")
    if len(kokler) != 1:
        raise ValueError("Paketin içinde tek bir ders klasörü olmalı; bulunan: %s" % ", ".join(sorted(kokler)))
    ders = kokler.pop()
    if not ortak.ders_kimligi_mi(ders) or ders in ortak.AYRILMIS_KIMLIKLER:
        raise ValueError("Ders kimliği uygun değil: %s" % ders)
    if not any(ic in ("ders.json", "egitmen.json") for _, ic in alinacak):
        raise ValueError("Bu bir KlinikKoç ders paketi değil (ders.json ya da egitmen.json yok).")
    return ders, alinacak


def katalog_guncelle(ders, klasor):
    """lessons/katalog.json (ve dosyadan açma için katalog.js) listesine dersi ekler ya da günceller."""
    yol = os.path.join(KOK, "lessons", "katalog.json")
    kat = _json_oku(yol) or {"lessons": []}
    d = _json_oku(os.path.join(klasor, "ders.json")) or {}
    eg = _json_oku(os.path.join(klasor, "egitmen.json")) or {}
    giris = {"id": ders, "title": d.get("title") or eg.get("baslik") or ders,
             "level": d.get("level") or eg.get("duzey"), "path": "lessons/%s/" % ders}
    if d.get("subtitle"):
        giris["subtitle"] = d["subtitle"]
    if d.get("estimatedMinutes"):
        giris["estimatedMinutes"] = d["estimatedMinutes"]
    kat["lessons"] = [g for g in kat.get("lessons", []) if g.get("id") != ders] + [giris]
    with open(yol, "w", encoding="utf-8") as f:
        f.write(json.dumps(kat, ensure_ascii=False, indent=2) + "\n")
    with open(os.path.join(KOK, "lessons", "katalog.js"), "w", encoding="utf-8") as f:
        f.write("/* Otomatik üretildi: tools/paketle.mjs */\nAT.registerCatalog(%s);\n" % json.dumps(kat, ensure_ascii=False))
    return giris


def _katalog_yaz(kat):
    with open(os.path.join(KOK, "lessons", "katalog.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(kat, ensure_ascii=False, indent=2) + "\n")
    with open(os.path.join(KOK, "lessons", "katalog.js"), "w", encoding="utf-8") as f:
        f.write("/* Otomatik üretildi: tools/paketle.mjs */\nAT.registerCatalog(%s);\n" % json.dumps(kat, ensure_ascii=False))


def katalog_kaldir(ders):
    """Arşive kaldırılan dersi ders listesinden çıkarır."""
    yol = os.path.join(KOK, "lessons", "katalog.json")
    kat = _json_oku(yol)
    if not kat or not any(g.get("id") == ders for g in kat.get("lessons", [])):
        return False
    kat["lessons"] = [g for g in kat["lessons"] if g.get("id") != ders]
    _katalog_yaz(kat)
    return True


def _korunanlari_tasi(eski, hedef, koru):
    """Eski kurulumdan, koru(göreli yol) doğru dönen ve yeni kurulumda olmayan dosyaları yeni kuruluma taşır."""
    for kok, _, dosyalar in os.walk(eski):
        for ad in dosyalar:
            kaynak = os.path.join(kok, ad)
            ic = os.path.relpath(kaynak, eski).replace(os.sep, "/")
            yeni = os.path.join(hedef, *ic.split("/"))
            if os.path.lexists(yeni) or not koru(ic):
                continue
            os.makedirs(os.path.dirname(yeni), exist_ok=True)
            shutil.move(kaynak, yeni)


def yukle(zip_yolu, uzerine=False, koru=None, surum_denetimi=True):
    """Paketi lessons/<ders>/ klasörüne kurar. Önce geçici klasöre açılır; yarıda kalırsa eski ders bozulmaz.
    koru (yalnız sihirbazın Paketle'si verir): eski kurulumdaki bir dosyanın göreli yolu için doğru dönerse ve dosya
    yeni pakette yoksa o dosya yeni kuruluma taşınır. Verilmezse (öğrencinin paket güncellemesi) davranış aynıdır.
    surum_denetimi: paket bu programdan yeni bir sürüm istiyorsa (gereken_surum) kurulmaz, ValueError verilir; hiçbir
    dosyaya dokunulmaz. Yalnız iki yer kapatır: sihirbazın kendi Paketle'si (dersi bu program üretti) ve arşivden geri
    yükleme (öğrencinin kendi dersi ve kayıtları; orada uyarı verilir)."""
    with zipfile.ZipFile(zip_yolu) as z:
        ders, alinacak = paketi_incele(z)
        uyari = surum_uyarisi(_paketin_gereken_surumu(z, alinacak)) if surum_denetimi else None
        if uyari:
            raise ValueError(uyari)
        hedef = os.path.join(KOK, "lessons", ders)
        if os.path.exists(hedef) and not uzerine:
            raise FileExistsError("'%s' dersi zaten kurulu. Güncellemek için üzerine yazmayı seçin." % ders)
        gecici = tempfile.mkdtemp(prefix=".kur-" + ders + "-", dir=os.path.join(KOK, "lessons"))
        try:
            for i, ic in alinacak:
                yol = os.path.join(gecici, *ic.split("/"))
                os.makedirs(os.path.dirname(yol), exist_ok=True)
                with z.open(i) as kaynak, open(yol, "wb") as f:
                    shutil.copyfileobj(kaynak, f)
            eski = None
            if os.path.exists(hedef):
                # Öğrencinin bilgisayarında üretilen makale metinleri ve sesler korunur.
                # (koru verildiyse bu klasörler de dosya dosya, aşağıda taşınır: Paketle'nin kendi eski videosu kalmasın.)
                for ic in ("makale-metin", "audio", "videolar") if not koru else ():
                    if os.path.isdir(os.path.join(hedef, ic)) and not os.path.exists(os.path.join(gecici, ic)):
                        shutil.move(os.path.join(hedef, ic), os.path.join(gecici, ic))
                eski = hedef + ".eski"
                shutil.rmtree(eski, ignore_errors=True)
                os.replace(hedef, eski)
            os.replace(gecici, hedef)
            if eski:
                if koru:  # taşıma yarıda kalırsa hata verilir ve kalan dosyalar <ders>.eski klasöründe durur
                    _korunanlari_tasi(eski, hedef, koru)
                shutil.rmtree(eski, ignore_errors=True)
        except BaseException:
            shutil.rmtree(gecici, ignore_errors=True)
            raise
    giris = katalog_guncelle(ders, hedef)
    makale = 0
    kj = _json_oku(os.path.join(hedef, "kaynaklar", "kaynaklar.json")) or {}
    makale = len(kj.get("kaynaklar") or [])
    return {"ders": ders, "baslik": giris["title"], "makale": makale, "yer": hedef}


def makaleden_gorseller(klasor):
    """Ders klasöründe makaleden çıkarılan (makaleden alanı olan) görsellerin göreli yolları."""
    out = set()
    for dosya, alan in (("ders.json", "assets"), ("egitmen.json", "gorseller")):
        try:
            with open(os.path.join(klasor, dosya), encoding="utf-8") as f:
                g = (json.load(f) or {}).get(alan) or {}
        except (OSError, ValueError):
            continue
        for v in g.values():
            if isinstance(v, dict) and v.get("makaleden") and v.get("src"):
                out.add(os.path.normpath(v["src"]).replace(os.sep, "/"))
    return out


def paket_olustur(klasor, cikis=None):
    """Hazır bir ders klasöründen (ör. ornek-dersler/<ders>) kurulabilir ders paketi yapar.
    Öğrenci bilgisayarında üretilen klasörler (ses, makale metni, video) ve özel vakalar pakete girmez."""
    klasor = os.path.abspath(klasor)
    ders = os.path.basename(klasor.rstrip(os.sep))
    if not any(os.path.isfile(os.path.join(klasor, a)) for a in ("ders.json", "egitmen.json")):
        raise ValueError("Bu klasörde ders.json ya da egitmen.json yok: %s" % klasor)
    cikis = os.path.abspath(cikis or ders + ".zip")
    os.makedirs(os.path.dirname(cikis), exist_ok=True)
    atla = ATLA + ("videolar/",)
    makaleden = makaleden_gorseller(klasor)  # öğrenci kendi PDF'inden çıkarır; pakete girmez
    with zipfile.ZipFile(cikis, "w", zipfile.ZIP_DEFLATED) as z:
        for kok, klasorler, dosyalar in os.walk(klasor):
            klasorler[:] = sorted(k for k in klasorler if k != "__pycache__")
            for ad in sorted(dosyalar):
                yol = os.path.join(kok, ad)
                ic = os.path.relpath(yol, klasor).replace(os.sep, "/")
                if any(ic.startswith(a) for a in atla) or "/ozel-" in "/" + ic \
                        or ad in (".DS_Store", "Thumbs.db", URETILEN_DOSYASI):
                    continue
                if ic in makaleden:
                    continue
                z.write(yol, ders + "/" + ic)
    with zipfile.ZipFile(cikis) as z:
        paketi_incele(z)
    return cikis


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--yukle", metavar="ZIP")
    g.add_argument("--olustur", metavar="KLASOR", help="ders klasöründen paket zip'i yap")
    ap.add_argument("--cikis", metavar="ZIP", help="--olustur için paketin yazılacağı yer")
    ap.add_argument("--uzerine", action="store_true", help="ders kuruluysa güncelle")
    ap.add_argument("--makalesiz", action="store_true", help="kurduktan sonra makaleleri indirme")
    a = ap.parse_args()
    if a.olustur:
        try:
            print("Paket hazır:", paket_olustur(a.olustur, a.cikis))
        except ValueError as e:
            print("Paket yapılamadı:", e)
            return 1
        return 0
    try:
        r = yukle(a.yukle, a.uzerine)
    except (ValueError, FileExistsError, zipfile.BadZipFile) as e:
        print("Kurulamadı:", e)
        return 1
    print("Kuruldu: %s (%s), %d makale." % (r["baslik"], r["ders"], r["makale"]))
    if r["makale"] and not a.makalesiz:
        import makale_bulucu
        print("Makaleler aranıyor...")
        o = makale_bulucu.hazirla(r["ders"], ilerleme=lambda i, n, s: print(
            "%2d/%d  %-8s %s" % (i, n, s.get("durum"), s.get("kisa") or s.get("id"))))
        print("Makale klasörü:", o["klasor"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

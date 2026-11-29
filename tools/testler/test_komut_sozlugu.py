"""Komut sözlüğü (schema/tahta-komutlari.json) ve tek denetleyici (tools/komut_denetle.py): 4.1.3, Aşama 3.

  - Kopukluk: js/board.js'teki cmd_… işlevleri = sözlük = ders şeması = araç açıklaması; board.js'in çizdiği şekil
    türleri = sözlükteki şekiller; ders şemasındaki komut tanımı sözlükten üretilenle birebir aynı.
  - Denetleyici yalnız uyarır; örnek dersin hiçbir komutu uyarı almaz (eski dersler için davranış değişmez).
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import glob
import importlib.util
import json
import re
import unittest

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))

import komut_denetle as kd  # noqa: E402
import mcp_araclar  # noqa: E402


def _oku(*yol):
    with open(os.path.join(KOK, *yol), encoding="utf-8") as f:
        return f.read()


def _mcp():
    spec = importlib.util.spec_from_file_location("tahta_mcp_sozluk", os.path.join(KOK, "tools", "tahta-mcp.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _adimlar(*komutlar):
    return [{"komutlar": list(komutlar)}]


class Kopukluk(unittest.TestCase):
    def test_komutlar_dort_yerde_ayni(self):
        board = set(re.findall(r"^\s+cmd_([a-z_]+)\s*\(", _oku("js", "board.js"), re.M))
        sema = set(json.loads(_oku("schema", "ders.schema.json"))["$defs"]["command"]["properties"]["type"]["enum"])
        arac = set(mcp_araclar.KOMUT_SEMASI["properties"]["type"]["enum"])
        sozluk = set(kd.komut_adlari())
        self.assertTrue(sozluk, "komut sözlüğü okunamadı")
        self.assertEqual(sozluk, board, "sözlük ile board.js farklı komutlar tanıyor")
        self.assertEqual(sozluk, sema, "sözlük ile ders şeması farklı komutlar tanıyor")
        self.assertEqual(sozluk, arac, "sözlük ile araç açıklaması (KOMUT_SEMASI) farklı komutlar tanıyor")

    def test_ders_semasindaki_komut_tanimi_sozlukten_uretilenle_ayni(self):
        sema = json.loads(_oku("schema", "ders.schema.json"))["$defs"]["command"]
        self.assertEqual(sema, kd.ders_semasi_komutu(),
                         "schema/ders.schema.json ($defs/command) ile schema/tahta-komutlari.json ayrılmış")

    def test_sekil_turleri_board_js_ile_ayni(self):
        js = _oku("js", "board.js")
        govde = js[js.index("_shapeNode(sh) {"):]
        govde = govde[:govde.index("default:")]
        board = set(re.findall(r"case '([a-z]+)':", govde))
        self.assertEqual(board, set(kd.sekil_adlari()), "board.js (_shapeNode) ile sözlük farklı şekil türleri tanıyor")

    def test_board_js_komutlarin_okudugu_alanlar_sozlukte(self):
        """board.js'te bir cmd_… işlevi c.<alan> okuyorsa o alan sözlükte tanımlıdır (yeni alan sözlüğe de yazılsın)."""
        js = _oku("js", "board.js")
        parcalar = re.split(r"^    cmd_([a-z_]+)\s*\(", js, flags=re.M)
        s = kd.sozluk()
        for ad, govde in zip(parcalar[1::2], parcalar[2::2]):
            govde = re.split(r"^    [_a-zA-Z]+\([^)]*\) \{$", govde, flags=re.M)[0]  # sonraki yardımcı işleve kadar
            okunan = set(re.findall(r"(?<![\w.])c\.([a-zA-Z_]+)", govde))
            tanimli = set(s["komutlar"][ad]["alanlar"]) | set(s["ortak_alanlar"]) | {"type"}
            self.assertFalse(okunan - tanimli, "%s: board.js okuyor ama sözlükte yok: %s" % (ad, sorted(okunan - tanimli)))

    def test_varsayilanlar_board_js_ile_ayni(self):
        js = _oku("js", "board.js")
        s = kd.sozluk()
        self.assertIn("c.viewBox || '%s'" % s["komutlar"]["draw"]["alanlar"]["viewBox"]["varsayilan"], js)
        self.assertIn("sh.anchor || '%s'" % s["sekiller"]["text"]["alanlar"]["anchor"]["varsayilan"], js)
        self.assertIn("sh.size || %s" % s["sekiller"]["text"]["alanlar"]["size"]["varsayilan"], js)

    def test_arac_aciklamasi_her_sekli_ve_artimli_cizimi_anlatir(self):
        aciklama = mcp_araclar.KOMUT_SEMASI["description"]
        for tur in kd.sekil_adlari():
            self.assertRegex(aciklama, r"(?<![a-z_])%s(?![a-z_])" % tur, "açıklamada şekil yok: %s" % tur)
        self.assertIn("kind:" + "|".join(kd.sekil_adlari()), aciklama)
        for alan in ("ekle:true", "sil:[id]"):
            self.assertIn(alan, aciklama)

    def test_sozluk_sablon_adi_tasimaz(self):
        sablonlar = json.loads(_oku("tools", "sablonlar.json"))
        ham = _oku("schema", "tahta-komutlari.json")
        for ad in sablonlar:
            self.assertNotIn('"%s"' % ad, ham, "şablon adı sözlükte: %s (şablonlar tools/sablonlar.json'da durur)" % ad)


class Denetleyici(unittest.TestCase):
    def test_ornek_derslerin_hicbir_komutu_uyari_almaz(self):
        dosyalar = glob.glob(os.path.join(KOK, "ornek-dersler", "*", "ders.json"))
        self.assertTrue(dosyalar)
        for yol in dosyalar:
            with open(yol, encoding="utf-8") as f:
                ders = json.load(f)
            adimlar = [{"komutlar": a.get("board") or []} for b in ders["sections"] for a in b["steps"]]
            self.assertGreater(sum(len(a["komutlar"]) for a in adimlar), 50)
            self.assertEqual(kd.komut_uyarilari(adimlar), [], yol)
            self.assertEqual(kd.cizim_uyarilari(adimlar), [], yol)
            self.assertIsNone(kd.ders_gereken_surumu(ders))

    def test_belgelerdeki_ornek_komutlar_uyari_almaz(self):
        """Örnek derste draw yok; çizim denetimi belgelerdeki örneklerle (şablon, canlandırma, kutu, ekle/sil) sınanır."""
        m = _mcp()
        cizim = 0
        for yol in glob.glob(os.path.join(KOK, "belgeler", "*.md")):
            with open(yol, encoding="utf-8") as f:
                bloklar = re.findall(r"```json\n(.*?)```", f.read(), re.S)
            for blok in bloklar:
                try:
                    o = json.loads(blok)
                except ValueError:
                    continue
                if not isinstance(o, dict):
                    continue
                adimlar = o.get("adimlar") or ([{"komutlar": [o]}] if o.get("type") in kd.komut_adlari() else [])
                cizim += sum(1 for a in adimlar for c in a.get("komutlar") or [] if c.get("type") == "draw")
                self.assertEqual(m.cizim_uyarilari(adimlar), [], yol)
                self.assertEqual(kd.komut_uyarilari(adimlar), [], yol)
        self.assertGreaterEqual(cizim, 6)

    def test_gecerli_komutlar_uyari_almaz(self):
        iyi = _adimlar(
            {"type": "clear"}, {"type": "title", "text": "a", "subtitle": "b"}, {"type": "bullets", "items": ["a"]},
            {"type": "point", "text": "a", "cue": 2}, {"type": "text", "text": "a", "style": "key"},
            {"type": "term", "term": "a", "definition": "b"}, {"type": "image", "asset": "sekil-1"},
            {"type": "highlight", "region": [0, 0, 1, 1], "id": 3}, {"type": "unhighlight"}, {"type": "zoom", "region": [0, 0, 1, 1]},
            {"type": "unzoom"}, {"type": "table", "headers": ["a"], "rows": [["?"]], "dogru": {"1,1": "x"}},
            {"type": "flow", "nodes": ["a", "b"], "direction": "column"}, {"type": "compare", "columns": [{"title": "a"}]},
            {"type": "tree", "nodes": [{"id": "k", "text": "a"}]}, {"type": "video", "youtube": "abc", "baslangic": "12"},
            {"type": "video_kontrol", "eylem": "git", "saniye": 3}, {"type": "kaynak", "text": "a", "sayfa": "8"},
            {"type": "draw", "shapes": [{"kind": "rect", "x": "1", "y": 2, "w": 3, "h": 4, "fill": True, "id": 1},
                                        {"kind": "text", "x": 1, "y": 2, "text": 5, "anchor": "start"}]},
            {"type": "draw", "template": "dis", "variant": "saglikli", "labels": "hepsi", "gecis": 3, "olcu": False})
        self.assertEqual(kd.komut_uyarilari(iyi), [])
        self.assertEqual(kd.cizim_uyarilari(iyi), [])

    def test_bilinmeyen_komut_eksik_alan_yanlis_tur(self):
        u = kd.komut_uyarilari(_adimlar({"type": "bullets"}, {"type": "liste", "items": []},
                                        {"type": "text", "text": "a", "style": "buyuk"},
                                        {"type": "table", "headers": "a", "rows": []}, "clear"))
        self.assertEqual(len(u), 5)
        self.assertIn("adım 1, komut 1: bullets için eksik alan items", u[0])
        self.assertIn("bilinmeyen komut 'liste'", u[1])
        self.assertIn("bullets|point", u[1])                    # geçerli adlar listelenir
        self.assertIn("style 'buyuk' tanınmıyor (geçerli: note|key|warn)", u[2])
        self.assertIn("headers alanı liste olmalı", u[3])
        self.assertIn("nesne olmalı", u[4])

    def test_draw_komut_uyarilarina_girmez_cizim_uyarilarina_girer(self):
        a = _adimlar({"type": "draw", "shapes": [{"kind": "kare"}]})
        self.assertEqual(kd.komut_uyarilari(a), [])
        self.assertEqual(len(kd.cizim_uyarilari(a)), 1)

    def test_bos_draw_ve_sekil_turu(self):
        u = kd.cizim_uyarilari(_adimlar({"type": "draw"}, {"type": "draw", "shapes": [{"kind": "rect", "x": 1, "y": 2, "w": "geniş", "h": 4}]}))
        self.assertEqual(len(u), 2)
        self.assertIn("alanlarından biri gerekli", u[0])
        self.assertIn("rect için w alanı sayı olmalı", u[1])

    def test_denetleyici_bozuk_girdide_hata_firlatmaz(self):
        for bozuk in (None, [], [None], [{"komutlar": None}], [{"komutlar": [None, 3, [], {"type": None}]}],
                      [{"komutlar": [{"type": "draw", "shapes": "x"}, {"type": "draw", "shapes": [None, 1, {"kind": []}]}]}], "x", [3]):
            self.assertIsInstance(kd.komut_uyarilari(bozuk), list)
            self.assertIsInstance(kd.cizim_uyarilari(bozuk), list)

    def test_sozluk_yoksa_uyari_uretilmez(self):
        eski_yol, eski = kd.SOZLUK_YOLU, kd._SOZLUK
        try:
            kd.SOZLUK_YOLU, kd._SOZLUK = os.path.join(KOK, "schema", "yok.json"), None
            a = _adimlar({"type": "bullets"}, {"type": "draw", "shapes": [{"kind": "kare"}]})
            self.assertEqual(kd.komut_uyarilari(a), [])
            self.assertEqual(kd.cizim_uyarilari(a), [])
            self.assertIsNone(kd.gereken_surum(a[0]["komutlar"]))
        finally:
            kd.SOZLUK_YOLU, kd._SOZLUK = eski_yol, eski


class AracBaglantisi(unittest.TestCase):
    """ar_tahta her komutu denetler; komut değişmeden gider, uyarı sonuca eklenir."""

    def test_ar_tahta_komutu_degistirmez_uyariyi_sonuca_ekler(self):
        m = _mcp()
        giden = []
        m.gonder = lambda komut, bekle=True: (giden.append(json.loads(json.dumps(komut))) or {"durum": "bitti"})
        m._anlatim_izle = lambda *a, **k: None
        adimlar = [{"komutlar": [{"type": "bullets"}, {"type": "draw", "shapes": [{"kind": "kare"}]}], "anlat": "a"}]
        once = json.loads(json.dumps(adimlar))
        r = json.loads(m.ar_tahta({"adimlar": adimlar})["content"][0]["text"])
        self.assertEqual(giden[0]["adimlar"], once)                      # komut olduğu gibi gitti
        self.assertEqual(r["durum"], "bitti")
        self.assertIn("eksik alan items", r["komut_uyarilari"][0])
        self.assertIn("bilinmeyen kind", r["cizim_uyarilari"][0])

    def test_uyari_yoksa_sonuca_alan_eklenmez(self):
        m = _mcp()
        m.gonder = lambda komut, bekle=True: {"durum": "bitti"}
        m._anlatim_izle = lambda *a, **k: None
        r = json.loads(m.ar_tahta({"adimlar": [{"komutlar": [{"type": "title", "text": "a"}]}]})["content"][0]["text"])
        self.assertEqual(r, {"durum": "bitti"})


if __name__ == "__main__":
    unittest.main()

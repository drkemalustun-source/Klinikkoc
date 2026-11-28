"""Nilgün'ün öğrencinin kendi makalelerinden ("Kendi makalelerim") yaptığı sınav (4.1.3, Aşama 8).

Kemal Üstün'ün kararları (29 Kasım 2026): hedefleri Nilgün önerir, program sayfaların o makalede olduğunu denetler ve
rapor "Hedefleri öğretmen değil, Nilgün belirledi." diye başlar; dayanağı zayıf soru bu sınav türünde girer ve
"program doğrulayamadı" diye işaretlenir; dayanağı olmayan soru hiçbir sınavda girmez; ders paketlerinden yapılan
sınav eskisi gibi dayanağı zayıf soruyu reddeder.
Çalıştırma:  python -m unittest discover -s tools/testler -v   (internete çıkmaz)
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import unittest

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))
import ortak  # noqa: E402
import sinav  # noqa: E402

KENDI = "kendi-makalelerim"
MAKALELER = [{"id": "ek-1", "kisa": "Birinci makale", "sayfalar": [1, 2, 3, 5]},
             {"id": "ek-2", "kisa": "İkinci makale", "sayfalar": [1, 2]}]


def oneri(hid="N1", makale="ek-1", sayfalar=(2, 3), bloom="anla", baslik="Makalenin ana bulgusunu açıklar"):
    return {"id": hid, "makale": makale, "baslik": baslik, "bloom": bloom, "sayfalar": list(sayfalar)}


def soru(hedef, duzey, sayfa=3, madde=None):
    return {"ders": KENDI, "hedef": hedef, "duzey": duzey, "soru": "%s hedefi için %s düzeyinde soru?" % (hedef, duzey),
            "anahtar": [{"madde": madde or "%s %s beklenen cevap maddesi" % (hedef, duzey), "sayfa": sayfa}],
            "olcutler": [{"metin": "ölçüt %d" % i, "zorunlu": i == 0} for i in range(3)]}


def etiketle(ders, madde):
    """Maddede YOK geçerse dayanak yok, ZAYIF geçerse zayıf, yoksa güçlü."""
    return ("yok", []) if "YOK" in madde else (("zayif", [3]) if "ZAYIF" in madde else ("guclu", [3]))


class HedefDenetimi(unittest.TestCase):
    def denetle(self, oneriler, sure="kisa"):
        return sinav.hedef_denetle(oneriler, MAKALELER, KENDI, sure, ortak.BLOOM)

    def test_gecerli_hedefler(self):
        h, hata = self.denetle([oneri(), oneri("N2", "ek-2", [1])])
        self.assertEqual(hata, [])
        self.assertEqual([(x["ders"], x["id"], x["makale"], x["sayfalar"], x["belirleyen"]) for x in h],
                         [(KENDI, "N1", "ek-1", [2, 3], "nilgun"), (KENDI, "N2", "ek-2", [1], "nilgun")])
        self.assertEqual(h[0]["makale_adi"], "Birinci makale")

    def test_makalede_olmayan_sayfa_reddedilir(self):
        """Sayfa 4'ün metni yok (aralıkta ama dosyası yok), sayfa 9 makalenin dışında."""
        for sayfalar in ([4], [9], [2, 4]):
            h, hata = self.denetle([oneri(sayfalar=sayfalar)])
            self.assertEqual(h, [])
            self.assertIn("bu makalede yok", hata[0])
        # sayfa başka makalede var ama hedefin makalesinde yok
        h, hata = self.denetle([oneri(makale="ek-2", sayfalar=[3])])
        self.assertEqual(h, [])
        self.assertIn("bu makalede yok", hata[0])

    def test_eksik_ve_hatali_alanlar(self):
        kotu = [oneri(sayfalar=[]), oneri("N2", sayfalar=["2"]), oneri("N3", makale="baska"),
                oneri("N4", bloom="ezberle"), oneri("N5", baslik="kısa"), oneri("", sayfalar=[1]),
                oneri("N1", sayfalar=[1]), oneri("N1", sayfalar=[1]), oneri("N9", sayfalar=[True])]
        for o in kotu[:6] + [kotu[8]]:
            h, hata = self.denetle([o])
            self.assertEqual((h, len(hata)), ([], 1), o)
        h, hata = self.denetle(kotu[6:8])
        self.assertIn("iki kez", hata[0])
        self.assertEqual(self.denetle([])[0], [])
        self.assertTrue(self.denetle(None)[1])

    def test_hedef_sayisi_siniri(self):
        cok = [oneri("N%d" % i, sayfalar=[1]) for i in range(1, 8)]
        self.assertIn("En çok 6 hedef", self.denetle(cok, "kisa")[1][0])
        self.assertEqual(len(self.denetle(cok, "tam")[0]), 7)
        self.assertIn("En çok 12 hedef", self.denetle([oneri("N%d" % i, sayfalar=[1]) for i in range(13)], "tam")[1][0])


class DayanakKurali(unittest.TestCase):
    def setUp(self):
        self.hedefler, hata = sinav.hedef_denetle([oneri("N1"), oneri("N2", "ek-2", [1, 2])], MAKALELER, KENDI, "kisa")
        self.assertEqual(hata, [])
        self.sayfalar = {sinav.anahtar(KENDI, "N1"): [1, 2, 3, 5], sinav.anahtar(KENDI, "N2"): [1, 2]}

    def plan(self, sorular, **ek):
        ek.setdefault("dayanak_fn", etiketle)
        ek.setdefault("gecerli_sayfalar", self.sayfalar)
        return sinav.plan_denetle(sorular, self.hedefler, {KENDI: None}, **ek)

    def test_kendi_makalesinde_zayif_girer_ve_isaretlenir(self):
        r = self.plan([soru("N1", "hedef", madde="ZAYIF madde"), soru("N2", "hedef", sayfa=2)], zayif_kabul=True)
        self.assertEqual([(q["hedef"], q["dayanak"]) for q in r["sorular"]], [("N1", "zayif"), ("N2", "guclu")])
        self.assertEqual((r["reddedilen"], r["eksik_hedefler"]), ([], []))

    def test_yok_iki_kuralda_da_reddedilir(self):
        for kabul in (True, False, None):
            r = self.plan([soru("N1", "hedef", madde="YOK madde"), soru("N2", "hedef", sayfa=2)], zayif_kabul=kabul)
            self.assertEqual([q["hedef"] for q in r["sorular"]], ["N2"], kabul)
            self.assertIn("kaynakta bulunamadı", r["reddedilen"][0]["nedenler"][0])
            self.assertEqual([e["hedef"] for e in r["eksik_hedefler"]], ["N1"])

    def test_ders_paketi_kurali_zayifi_reddeder(self):
        """Kural verilmezse (ders paketi) ve açıkça False verilirse dayanağı zayıf soru girmez: 4.1.2 davranışı."""
        self.assertFalse(sinav.ZAYIF_KABUL)
        for ek in ({}, {"zayif_kabul": False}, {"zayif_kabul": None}):
            r = self.plan([soru("N1", "hedef", madde="ZAYIF madde"), soru("N2", "hedef", sayfa=2)], **ek)
            self.assertEqual([q["hedef"] for q in r["sorular"]], ["N2"])
            self.assertIn("dayanağı zayıf", r["reddedilen"][0]["nedenler"][0])

    def test_kural_adlari(self):
        self.assertEqual((sinav.dayanak_kurali(), sinav.dayanak_kurali(False), sinav.dayanak_kurali(True)),
                         ("zayif-reddedilir", "zayif-reddedilir", "zayif-isaretlenir"))

    def test_anahtar_sayfasi_hedefin_makalesinde_olmali(self):
        r = self.plan([soru("N1", "hedef", sayfa=4), soru("N2", "hedef", sayfa=3), soru("N1", "alt", sayfa=None),
                       soru("N2", "alt", sayfa=2)], zayif_kabul=True)
        self.assertEqual([(q["hedef"], q["duzey"]) for q in r["sorular"]], [("N2", "alt")])
        self.assertEqual(len(r["reddedilen"]), 3)
        self.assertIn("hedefin makalesinde böyle bir sayfa yok", r["reddedilen"][0]["nedenler"][0])


class Rapor(unittest.TestCase):
    def sinav_kur(self, kendi=True):
        hedefler, _ = sinav.hedef_denetle([oneri("N1"), oneri("N2", "ek-2", [1, 2])], MAKALELER, KENDI, "kisa")
        r = sinav.plan_denetle([soru("N1", "hedef", madde="ZAYIF madde"), soru("N2", "hedef", sayfa=2)], hedefler,
                               {KENDI: None}, dayanak_fn=etiketle, zayif_kabul=True)
        s = {"sure": "kisa", "dersler": [KENDI], "hedefler": hedefler, "sorular": r["sorular"], "cevaplar": [],
             "tarih": "2026-11-29"}
        if kendi:
            s.update(hedef_belirleyen="nilgun", dayanak_kurali=sinav.KURAL_ZAYIF_ISARET)
        sinav.cevap_isle(s, 1, ["o1", "o2", "o3"], "emin", "cevap bir")
        sinav.cevap_isle(s, 2, ["o1"], "biraz", "cevap iki")
        return s

    def test_baslik_cumlesi_ve_isaretler(self):
        s = self.sinav_kur()
        r = sinav.sonuc(s)
        self.assertEqual(r["dogrulanamayan_sorular"], {"isaret": "program doğrulayamadı", "sorular": [1]})
        self.assertEqual([x.get("isaret") for x in r["sorular"]], ["program doğrulayamadı", None])
        md = sinav.rapor_md(s, r, {KENDI: "Kendi makalelerim"})
        satirlar = md.split("\n")
        # raporun başında: başlıktan hemen sonra, tarih satırından önce
        self.assertEqual(satirlar[:3], ["# Sözlü sınav raporu — Nilgün", "", "Hedefleri öğretmen değil, Nilgün belirledi."])
        self.assertLess(md.index("Hedefleri öğretmen değil, Nilgün belirledi."), md.index("Tarih:"))
        # özet: puanın hemen altında; soru: kendi başlığında
        self.assertIn("**1 soruda program doğrulayamadı** (soru 1)", md)
        self.assertLess(md.index("1 soruda program doğrulayamadı"), md.index("## Hedefler"))
        baslik1 = next(x for x in satirlar if x.startswith("### 1."))
        baslik2 = next(x for x in satirlar if x.startswith("### 2."))
        self.assertTrue(baslik1.endswith("— program doğrulayamadı"))
        self.assertNotIn("doğrulayamadı", baslik2)
        self.assertEqual(md.count("program doğrulayamadı"), 2)

    def test_dayanagi_guclu_sinavda_isaret_ve_baslik_cumlesi_yok(self):
        """Ders paketi sınavının sonucu ve raporu değişmedi: yeni alan, yeni satır yok."""
        hedefler = [{"ders": "d", "id": "H1", "baslik": "Bir", "bloom": "anla"}]
        q = dict(soru("H1", "hedef"), ders="d")
        r = sinav.plan_denetle([q], hedefler, {"d": 10}, dayanak_fn=etiketle)
        s = {"sure": "kisa", "dersler": ["d"], "hedefler": hedefler, "sorular": r["sorular"], "cevaplar": [], "tarih": "x"}
        sinav.cevap_isle(s, 1, ["o1"], None, "c")
        sonuc = sinav.sonuc(s)
        self.assertNotIn("dogrulanamayan_sorular", sonuc)
        self.assertNotIn("isaret", sonuc["sorular"][0])
        md = sinav.rapor_md(s, sonuc, {"d": "Ders"})
        self.assertNotIn("Nilgün belirledi", md)
        self.assertNotIn("doğrulayamadı", md)
        self.assertEqual(md.split("\n")[2], "Tarih: x · Süre: kısa · Dersler: Ders")


if __name__ == "__main__":
    unittest.main()

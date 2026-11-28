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
import importlib.util
import json
import tempfile
import unittest

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bilgi_bankasi  # noqa: E402
import ornek_ders  # noqa: E402
import ortak  # noqa: E402
import sinav  # noqa: E402

DERS = ornek_ders.DERS


def setUpModule():
    ornek_ders.kur()


def tearDownModule():
    ornek_ders.kaldir()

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
        # hedeflerin makalesi ve sayfaları raporda
        self.assertIn("- N1: Birinci makale, s. 2, 3", md)
        self.assertIn("- N2: İkinci makale, s. 1, 2", md)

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
        self.assertNotIn("Hedeflerin dayandığı sayfalar", md)
        self.assertEqual(md.split("\n")[2], "Tarih: x · Süre: kısa · Dersler: Ders")


class Araclar(unittest.TestCase):
    """sinav_hazirla → sinav_plani_kaydet → … → sinav_bitir, öğrencinin kendi makaleleriyle (yapay makale metni)."""

    def setUp(self):
        import kayit_aktar
        self.ka = kayit_aktar
        self.gecici = tempfile.TemporaryDirectory()
        spec = importlib.util.spec_from_file_location("tahta_mcp_sinav_kendi", os.path.join(KOK, "tools", "tahta-mcp.py"))
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)
        self.m.KAYIT_KOK = os.path.join(self.gecici.name, "kayitlar")
        self.m.ESKI_KAYIT_KOK = os.path.join(self.gecici.name, "eski")
        self.m._DEPO = None
        self.m.sinav_modu = lambda *a, **k: None
        # Kitaplıkta üç makale var; sınav için yalnız seçilenler kullanılır.
        kitaplik = [dict(m, klasor=m["id"]) for m in MAKALELER] + \
            [{"id": "ek-3", "kisa": "Seçilmeyen makale", "klasor": "ek-3", "sayfalar": [1]}]
        asil = self.m.makale_metinleri
        self.m.makale_metinleri = lambda ders: kitaplik if ders == KENDI else asil(ders)
        self.aranan = []

        def kendi_dayanak(adlar):
            self.aranan.append(list(adlar))
            return etiketle
        self.m._sinav_dayanak_makale = kendi_dayanak
        self.m._sinav_dayanak = etiketle  # ders paketi sınavı
        self._eski = (self.m.bilgi_bankasi.dizinle, self.m.ders_sonu.depo)
        self.m.bilgi_bankasi.dizinle = lambda *a, **k: None
        self.m.ders_sonu.depo = self.m.depo
        self.eski_ortam = os.environ.pop("KLINIK_KOC_KAYIT", None)

    def tearDown(self):
        self.m.bilgi_bankasi.dizinle, self.m.ders_sonu.depo = self._eski
        if self.eski_ortam is not None:
            os.environ["KLINIK_KOC_KAYIT"] = self.eski_ortam
        self.gecici.cleanup()

    def arac(self, ad, **a):
        r = self.m.ISLEYICILER[ad](a)
        t = r["content"][0]["text"]
        if r.get("isError"):
            raise AssertionError(t)
        return json.loads(t)

    def dosya(self, kim, no):
        with open(os.path.join(self.m.sinav_klasoru(kim), no + ".json"), encoding="utf-8") as f:
            return json.load(f)

    def hazirla(self, makaleler=("ek-1", "ek-2"), sure="kisa"):
        h = self.arac("sinav_hazirla", dersler=[KENDI], makaleler=list(makaleler), ogrenci="Ada Gün", ayirt="271", sure=sure)
        return h["ogrenci"]["kimlik"], h

    HEDEFLER = [oneri("N1"), oneri("N2", "ek-2", [1, 2])]

    def test_kendi_makalelerinden_sinav_acilir(self):
        kim, h = self.hazirla()
        s = h["sinav"]
        self.assertIn("Sen Nilgün'sün", h["kurallar"])
        self.assertEqual((s["hedefler"], s["hedef_sayisi"], s["hedefleri_belirleyen"], s["en_cok_hedef"]), ([], 0, "Nilgün", 6))
        self.assertEqual(s["dayanak_kurali"], "zayif-isaretlenir")
        self.assertEqual([(m["makale"], m["metinli_sayfalar"]) for m in s["makaleler"]], [("ek-1", [1, 2, 3, 5]), ("ek-2", [1, 2])])
        d = self.dosya(kim, s["sinav"])
        # sınav dosyası hangi kuralla yapıldığını ve hangi makalelerden yapıldığını söyler
        self.assertEqual((d["kaynak_turu"], d["dayanak_kurali"], d["hedef_belirleyen"], d["dersler"]),
                         ("kendi-makaleleri", "zayif-isaretlenir", "nilgun", [KENDI]))
        self.assertEqual([m["id"] for m in d["makaleler"]], ["ek-1", "ek-2"])
        # kitaplığın iki genel hedefi (K1, K2) sınav hedefi olmaz
        self.assertNotIn("K1", json.dumps(h, ensure_ascii=False))
        self.assertEqual(self.arac("sinav_hazirla", dersler=[KENDI], makaleler=["ek-1"], ogrenci_kimligi=kim,
                                   sure="tam")["sinav"]["en_cok_hedef"], 12)

    def test_talimat_ders_paketi_talimatina_ek_alir(self):
        """Kendi makalelerinden sınavda ders paketi talimatı aynen durur; sonuna bu sınav türünün bölümü eklenir."""
        m = self.m
        kim, h = self.hazirla()
        self.assertEqual(h["talimat"], m.SINAV_HAZIRLIK_TALIMAT + "\n\n" + m.SINAV_HAZIRLIK_KENDI_EK)
        self.assertEqual(m.sinav_hazirlik_talimati(), m.SINAV_HAZIRLIK_TALIMAT)
        self.assertEqual(m.sinav_sonuc_talimati(), m.SINAV_SONUC_TALIMAT)
        self.assertEqual(m.sinav_sonuc_talimati(True), m.SINAV_SONUC_TALIMAT + "\n\n" + m.SINAV_SONUC_KENDI_EK)
        for parca in ("hedefleri sen önerirsin", "Dayanağı zayıf soru bu sınavda reddedilmez", "'program doğrulayamadı'",
                      "Dayanağı olmayan soru bu sınavda da reddedilir"):
            self.assertIn(parca, m.SINAV_HAZIRLIK_KENDI_EK)
        # onaylı cümle Nilgün'ün metninde (kelimesi kelimesine)
        self.assertIn("Dayanağı zayıf olan soru ders paketlerinden yapılan sınavda sorulmaz; öğrencinin kendi "
                      "makalelerinden yapılan sınavda sorulabilir ve raporda 'program doğrulayamadı' diye işaretlenir. "
                      "Dayanağı olmayan soru hiçbir sınavda sorulmaz.", h["kurallar"])

    def test_makale_secimi_zorunlu_ve_paketle_karismaz(self):
        kim, _ = self.hazirla()
        for a in ({"dersler": [KENDI]}, {"dersler": [KENDI], "makaleler": []}, {"dersler": [KENDI], "makaleler": ["yok-boyle"]},
                  {"dersler": [KENDI, DERS], "makaleler": ["ek-1"]}):
            with self.assertRaises(Exception, msg=a):
                self.arac("sinav_hazirla", ogrenci_kimligi=kim, **a)

    def test_hedef_sayfasi_makalede_yoksa_plan_kaydedilmez(self):
        kim, h = self.hazirla()
        no = h["sinav"]["sinav"]
        sorular = [soru("N1", "hedef"), soru("N2", "hedef", sayfa=2)]
        for kotu in ([oneri("N1", sayfalar=[4]), self.HEDEFLER[1]],        # sayfa 4'ün metni yok
                     [oneri("N1", "ek-3", [1]), self.HEDEFLER[1]],         # seçilmeyen makale
                     None):                                               # hedefsiz plan
            r = self.arac("sinav_plani_kaydet", ogrenci=kim, sinav=no, sorular=sorular, hedefler=kotu)
            self.assertEqual((r["durum"], r["kaydedilmedi"]), ("eksik", True))
            self.assertTrue(r["hedef_hatalari"])
            self.assertEqual(self.dosya(kim, no)["durum"], "hazirlaniyor")
        r = self.arac("sinav_plani_kaydet", ogrenci=kim, sinav=no, sorular=sorular, hedefler=self.HEDEFLER)
        self.assertEqual((r["durum"], r["hedef_sayisi"]), ("hazir", 2))
        d = self.dosya(kim, no)
        self.assertEqual([(x["id"], x["makale"], x["sayfalar"], x["belirleyen"]) for x in d["hedefler"]],
                         [("N1", "ek-1", [2, 3], "nilgun"), ("N2", "ek-2", [1, 2], "nilgun")])

    def test_tam_akis_zayif_isaretlenir_yok_reddedilir(self):
        kim, h = self.hazirla()
        no = h["sinav"]["sinav"]
        sorular = [soru("N1", "hedef", madde="ZAYIF dayanaklı madde"), soru("N1", "alt", madde="YOK dayanaksız madde"),
                   soru("N2", "hedef", sayfa=2), soru("N2", "alt", sayfa=1)]
        p = self.arac("sinav_plani_kaydet", ogrenci=kim, sinav=no, sorular=sorular, hedefler=self.HEDEFLER)
        self.assertEqual((p["durum"], p["soru_sayisi"]), ("hazir", 3))
        # dayanak yalnız seçilen makalelerde arandı (kitaplıktaki üçüncü makale aramaya girmedi)
        self.assertEqual(self.aranan, [["Birinci makale", "İkinci makale"]])
        # "yok": reddedildi; "zayif": girdi ve işaretlendi
        self.assertEqual([(x["hedef"], x["duzey"]) for x in p["plana_girmeyen_sorular"]], [("N1", "alt")])
        self.assertIn("kaynakta bulunamadı", p["plana_girmeyen_sorular"][0]["nedenler"][0])
        self.assertEqual(p["dogrulanamayan_sorular"], {"isaret": "program doğrulayamadı",
                                                       "sorular": [{"no": 1, "hedef": "N1", "duzey": "hedef"}]})
        self.assertEqual([q["dayanak"] for q in self.dosya(kim, no)["sorular"]], ["zayif", "guclu", "guclu"])
        b = self.arac("sinav_baslat", ogrenci=kim, sinav=no, tahmin=50)
        self.assertEqual((b["soru"]["no"], b["soru"]["hedef_sirasi"]), (1, "1 / 2"))
        c = self.arac("sinav_cevap", ogrenci=kim, sinav=no, no=1, cevap="eksik cevap bir", karsilanan=[], guven="emin")
        c = self.arac("sinav_cevap", ogrenci=kim, sinav=no, no=c["soru"]["no"], cevap="eksik cevap iki", karsilanan=["o1"])
        self.assertEqual((c["soru"]["hedef"], c["soru"]["duzey"]), ("N2", "alt"))
        c = self.arac("sinav_cevap", ogrenci=kim, sinav=no, no=c["soru"]["no"], cevap="c", karsilanan=["o1", "o2", "o3"])
        self.assertTrue(c["bitti"])
        s = self.arac("sinav_bitir", ogrenci=kim, sinav=no)
        r = s["sonuc"]
        # özet: sonuçta, sınav dosyasında ve raporda
        self.assertEqual(r["dogrulanamayan_sorular"], {"isaret": "program doğrulayamadı", "sorular": [1]})
        self.assertEqual(r["sorular"][0]["isaret"], "program doğrulayamadı")
        self.assertEqual(s["hedefleri_belirleyen"], "Hedefleri öğretmen değil, Nilgün belirledi.")
        self.assertEqual(s["dayanak_kurali"], "zayif-isaretlenir")
        self.assertIsNone(s["onceki_sinavla_karsilastirma"])
        with open(s["rapor_dosyasi"], encoding="utf-8") as f:
            rapor = f.read()
        self.assertEqual(rapor.split("\n")[2], "Hedefleri öğretmen değil, Nilgün belirledi.")
        self.assertIn("**1 soruda program doğrulayamadı** (soru 1)", rapor)
        self.assertIn("(N1, hedef düzeyi) — program doğrulayamadı", rapor)
        self.assertIn("Kendi makalelerim (Birinci makale; İkinci makale)", rapor)
        d = self.dosya(kim, no)
        self.assertEqual((d["sonuc_ozeti"]["dayanak_kurali"], d["sonuc_ozeti"]["dogrulanamayan_sorular"]), ("zayif-isaretlenir", [1]))
        # doğrulanamayan soru tekrar kartına yazılmaz; ötekiler yazılır (N2'nin hedef düzeyi sorusu)
        kartlar = self.m.ders_sonu.kartlari_oku(kim)["kartlar"].get(KENDI) or []
        self.assertEqual([k["hedef"] for k in kartlar], ["N2"])
        self.assertEqual(s["tekrar_karti"], 1)
        # gizlilik değişmedi: ders kaydına sınav özeti yazılmaz, anonim aktarıma sınavdan hiçbir şey girmez
        self.assertFalse(self.m.kayit_yukle(kim, KENDI).get("sinavlar"))
        anonim = json.dumps(self.ka.anonim(self.m.depo()), ensure_ascii=False)
        for yasak in ("sinav", "eksik cevap", "zayif", "doğrulayamadı", "Birinci makale", "N1"):
            self.assertNotIn(yasak, anonim)
        # ikinci sınav: önceki kendi-makale sınavıyla karşılaştırılmaz, hedefler yine boş gelir
        h2 = self.arac("sinav_hazirla", dersler=[KENDI], makaleler=["ek-1"], ogrenci_kimligi=kim)["sinav"]
        self.assertEqual((h2["hedefler"], "onceki_sinav" in h2), ([], False))

    def test_ders_paketi_sinavi_degismedi(self):
        """Ders paketinden sınav: talimat aynı, hedefler paketten, dayanağı zayıf soru reddedilir, yeni alan yok."""
        h = self.arac("sinav_hazirla", dersler=[DERS], ogrenci="Ada Gün", ayirt="271", sure="kisa")
        kim, no, hedefler = h["ogrenci"]["kimlik"], h["sinav"]["sinav"], h["sinav"]["hedefler"]
        self.assertEqual(h["talimat"], self.m.SINAV_HAZIRLIK_TALIMAT)
        self.assertEqual(sorted(h["sinav"]), ["bloom_sirasi", "bu_sinavda_sorulmayan_hedefler", "dersler", "hedef_sayisi",
                                              "hedefler", "onceki_sinav", "sinav", "sure"])
        d = self.dosya(kim, no)
        self.assertEqual((d["kaynak_turu"], d["dayanak_kurali"]), ("ders-paketi", "zayif-reddedilir"))
        self.assertNotIn("makaleler", d)
        self.assertNotIn("hedef_belirleyen", d)

        def sorular(zayif=False):
            out = []
            for i, x in enumerate(hedefler):
                for z in ("hedef", "alt"):
                    q = dict(soru(x["id"], z), ders=DERS)
                    if zayif and i == 0 and z == "hedef":
                        q["anahtar"] = [{"madde": "ZAYIF dayanaklı madde", "sayfa": 3}]
                    out.append(q)
            return out
        # Nilgün ders paketinin hedeflerini değiştiremez
        with self.assertRaises(Exception):
            self.arac("sinav_plani_kaydet", ogrenci=kim, sinav=no, sorular=sorular(), hedefler=self.HEDEFLER)
        r = self.arac("sinav_plani_kaydet", ogrenci=kim, sinav=no, sorular=sorular(zayif=True))
        self.assertEqual((r["durum"], r["kaydedilmedi"]), ("eksik", True))
        self.assertIn("dayanağı zayıf", r["reddedilen"][0]["nedenler"][0])
        self.assertEqual(self.aranan, [])  # makale süzgeçli arama ders paketinde kullanılmaz
        r = self.arac("sinav_plani_kaydet", ogrenci=kim, sinav=no, sorular=sorular())
        self.assertEqual(set(r) - {"uyarilar"}, {"durum", "hedef_sayisi", "not", "sinav", "soru_sayisi", "yaklasik_sure_dk"})
        c = self.arac("sinav_baslat", ogrenci=kim, sinav=no)
        while not c.get("bitti"):
            c = self.arac("sinav_cevap", ogrenci=kim, sinav=no, no=c["soru"]["no"], cevap="c", karsilanan=["o1", "o2", "o3"])
        s = self.arac("sinav_bitir", ogrenci=kim, sinav=no)
        self.assertEqual(sorted(s), ["durum", "onceki_sinavla_karsilastirma", "rapor_dosyasi", "sinav", "sonuc", "talimat",
                                     "tavsiye", "tekrar_karti"])
        self.assertEqual(s["talimat"], self.m.SINAV_SONUC_TALIMAT)
        self.assertNotIn("dogrulanamayan_sorular", s["sonuc"])
        with open(s["rapor_dosyasi"], encoding="utf-8") as f:
            rapor = f.read()
        self.assertNotIn("Nilgün belirledi", rapor)
        self.assertNotIn("doğrulayamadı", rapor)
        self.assertTrue(self.m.kayit_yukle(kim, DERS).get("sinavlar"))  # ders kaydına özet eskisi gibi yazılır
        self.assertNotIn("dogrulanamayan_sorular", self.dosya(kim, no)["sonuc_ozeti"])


class DayanakAramasiYalnizSecilenMakalede(unittest.TestCase):
    """Gerçek dizinle: seçilmeyen makalede yazan bilgi, seçilen makale için dayanak sayılmaz."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.eski = bilgi_bankasi.KOK
        bilgi_bankasi.KOK = os.path.join(self.tmp.name, "program")
        k = os.path.join(bilgi_bankasi.KOK, "lessons", KENDI)
        os.makedirs(k)
        with open(os.path.join(k, "egitmen.json"), "w", encoding="utf-8") as f:
            json.dump({"baslik": "Kendi makalelerim", "hedefler": []}, f)
        # Yapay metin (hiçbir makaleden alınmadı).
        for kid, ad, metin in (("ek-a", "A makalesi 100%_deneme", "Deneme metni: zeytin ağacı kuraklığa dayanıklıdır ve yavaş büyür."),
                               ("ek-b", "B makalesi", "Deneme metni: kutup ayısı buzul üzerinde fok avlar ve yüzer.")):
            mk = os.path.join(k, "makale-metin", kid)
            os.makedirs(mk)
            with open(os.path.join(mk, "bilgi.json"), "w", encoding="utf-8") as f:
                json.dump({"id": kid, "kisa": ad}, f, ensure_ascii=False)
            with open(os.path.join(mk, "sayfa-01.txt"), "w", encoding="utf-8") as f:
                f.write((metin + " ") * 4)
        self.yol = os.path.join(self.tmp.name, "dizin.sqlite")
        bilgi_bankasi.dizinle([KENDI], sessiz=True, yol=self.yol)

    def tearDown(self):
        bilgi_bankasi.KOK = self.eski
        self.tmp.cleanup()

    def dayanak(self, sorgu, makaleler):
        sonuclar, oz = bilgi_bankasi.ara_ve_dayanak(sorgu, KENDI, "kaynak", 4, yol=self.yol, makaleler=makaleler)
        return oz["dayanak"], sorted({x["kaynak"] for x in sonuclar})

    def test_suzgec(self):
        sorgu = "kutup ayısı buzul üzerinde fok avlar"
        self.assertEqual(self.dayanak(sorgu, None)[0], "guclu")                    # süzgeçsiz: bulunur
        self.assertEqual(self.dayanak(sorgu, ["B makalesi"]), ("guclu", ["B makalesi, s. 1"]))
        self.assertEqual(self.dayanak(sorgu, ["A makalesi 100%_deneme"]), ("yok", []))   # yalnız seçilmeyen makalede yazıyor
        self.assertEqual(self.dayanak(sorgu, []), ("yok", []))
        # adında % ve _ geçen makale de tam adıyla süzülür; ad başka bir adın ön eki sayılmaz
        self.assertEqual(self.dayanak("zeytin ağacı kuraklığa dayanıklıdır", ["A makalesi 100%_deneme"]),
                         ("guclu", ["A makalesi 100%_deneme, s. 1"]))
        self.assertEqual(self.dayanak("zeytin ağacı kuraklığa dayanıklıdır", ["A makalesi"])[0], "yok")
        self.assertEqual(self.dayanak("zeytin ağacı kuraklığa dayanıklıdır", ["A makalesi 100x_deneme"])[0], "yok")


class GercekKitaplik(unittest.TestCase):
    """Geçici bir program klasöründe gerçek dosyalarla: sayfa numaraları ve ana ekranın makale kimlikleri."""

    def setUp(self):
        import makale_bulucu
        self.mb = makale_bulucu
        self.tmp = tempfile.TemporaryDirectory()
        self.kok = os.path.join(self.tmp.name, "program")
        os.makedirs(os.path.join(self.kok, "lessons"))
        spec = importlib.util.spec_from_file_location("tahta_mcp_sinav_kitaplik", os.path.join(KOK, "tools", "tahta-mcp.py"))
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)
        self.eski = (makale_bulucu.KOK, bilgi_bankasi.KOK)
        self.m.KOK = makale_bulucu.KOK = bilgi_bankasi.KOK = self.kok
        self.ortam = {k: os.environ.get(k) for k in ("KLINIK_KOC_VERI", "KLINIK_KOC_MAKALE")}
        os.environ["KLINIK_KOC_VERI"] = os.path.join(self.tmp.name, "veri")
        os.environ["KLINIK_KOC_MAKALE"] = os.path.join(self.tmp.name, "makaleler")

    def tearDown(self):
        self.mb.KOK, bilgi_bankasi.KOK = self.eski
        for k, v in self.ortam.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def test_yuzuncu_sayfadan_sonrasi_da_sayilir(self):
        """Uzun PDF: sayfa-100.txt ve sonrası hedef sayfası olabilir (dosya adından bütün sayı okunur)."""
        mk = os.path.join(self.kok, "lessons", KENDI, "makale-metin", "uzun")
        os.makedirs(mk)
        with open(os.path.join(mk, "bilgi.json"), "w", encoding="utf-8") as f:
            json.dump({"id": "uzun", "kisa": "Uzun makale"}, f)
        for n in (1, 99, 100, 105):
            with open(os.path.join(mk, "sayfa-%02d.txt" % n), "w", encoding="utf-8") as f:
                f.write("Deneme metni, sayfa %d." % n)
        secilen = self.m.sinav_makaleleri({"makaleler": ["uzun"]})
        self.assertEqual(secilen, [{"id": "uzun", "kisa": "Uzun makale", "sayfalar": [1, 99, 100, 105]}])
        h, hata = sinav.hedef_denetle([oneri("N1", "uzun", [100, 105])], secilen, KENDI, "kisa", ortak.BLOOM)
        self.assertEqual((hata, h[0]["sayfalar"]), ([], [100, 105]))
        self.assertTrue(sinav.hedef_denetle([oneri("N1", "uzun", [101])], secilen, KENDI, "kisa", ortak.BLOOM)[1])

    def test_ders_oku_uzun_makalede_sayfa_listesi_dogru(self):
        """makale_metinleri (ders_oku'nun sayfa listesi) 99'dan uzun PDF'te de dosya adındaki bütün sayıyı okur.
        Eskiden son iki hane okunurdu: sayfa-100.txt 0, sayfa-105.txt 5 sayılırdı."""
        mk = os.path.join(self.kok, "lessons", KENDI, "makale-metin", "uzun")
        os.makedirs(mk)
        with open(os.path.join(mk, "bilgi.json"), "w", encoding="utf-8") as f:
            json.dump({"id": "uzun", "kisa": "Uzun makale"}, f)
        sayfalar = [1, 2, 9, 10, 99, 100, 101, 105, 250, 1000]
        for n in sayfalar:
            with open(os.path.join(mk, "sayfa-%02d.txt" % n), "w", encoding="utf-8") as f:
                f.write("Deneme metni, sayfa %d." % n)
        for ad in ("sayfa-.txt", "sayfa-x1.txt", "sayfa-07.txt.bak", "notlar.txt"):  # sayfa olmayan dosyalar sayılmaz
            with open(os.path.join(mk, ad), "w", encoding="utf-8") as f:
                f.write("x")
        m = self.m.makale_metinleri(KENDI)
        self.assertEqual([(x["id"], x["sayfalar"]) for x in m], [("uzun", sayfalar)])
        # ders_oku: olmayan sayfada "metinli_sayfalar" doğru listeyi verir; 100. sayfa okunur
        yok = json.loads(self.m.ar_ders_oku({"ders": KENDI, "makale": "uzun", "sayfa": 3})["content"][0]["text"])
        self.assertEqual((yok["durum"], yok["metinli_sayfalar"]), ("okunamadı", sayfalar))
        var = json.loads(self.m.ar_ders_oku({"ders": KENDI, "makale": "uzun", "sayfa": 100})["content"][0]["text"])
        self.assertEqual((var["sayfa"], var["metin"].strip()), (100, "Deneme metni, sayfa 100."))

    @unittest.skipUnless(importlib.util.find_spec("pypdf") is not None, "pypdf yok")
    def test_ana_ekranin_makale_kimligi_sinavda_bulunur(self):
        """Ana ekranda işaretlenen PDF'in kimliği, sinav_hazirla'nın makaleler alanında aynen kullanılabilir."""
        import ana_ekran
        from test_makale import makale_pdf
        r = self.mb.elle_ekle(KENDI, makale_pdf("10.5/sinav", "exam fixture"), "Deneme 2026.pdf", dizinle=False)
        self.assertEqual(r["durum"], "hazir")
        pdfler = ana_ekran.pdfler()
        self.assertEqual(len(pdfler), 1)
        secilen = self.m.sinav_makaleleri({"makaleler": [pdfler[0]["id"]]})
        self.assertEqual((len(secilen), secilen[0]["id"]), (1, str(pdfler[0]["id"])))
        self.assertTrue(secilen[0]["sayfalar"])
        # dayanak süzgecinin kullandığı kısa ad, dizindeki kaynak adının başıdır
        yol = os.path.join(self.tmp.name, "dizin.sqlite")
        bilgi_bankasi.dizinle([KENDI], sessiz=True, yol=yol)
        sonuclar, oz = bilgi_bankasi.ara_ve_dayanak("surgical therapy exam fixture", KENDI, "kaynak", 4, yol=yol,
                                                    makaleler=[secilen[0]["kisa"]])
        self.assertNotEqual(oz["dayanak"], "yok")
        self.assertTrue(all(x["kaynak"].startswith(secilen[0]["kisa"] + ", s. ") for x in sonuclar))


class AracAciklamasi(unittest.TestCase):
    def test_yalniz_ekleme(self):
        """Araç açıklamalarının 4.1.2 metni aynen durur; kendi makaleleri için yalnız ek cümle ve iki alan geldi."""
        import mcp_araclar
        d = {a["name"]: a for a in mcp_araclar.ARACLAR}
        h, p = d["sinav_hazirla"], d["sinav_plani_kaydet"]
        self.assertIn("hazırlık adımlarını verir. Sınav öğrencinin kendisi içindir; sonuç bu bilgisayarda kalır. ", h["description"])
        self.assertTrue(h["description"].endswith("o sınavda hedefleri Nilgün önerir."))
        self.assertIn("Program her soruyu denetler: anahtarın kaynakta dayanağı zayıfsa, sayfası yoksa ya da soru pilot ölçme "
                      "sorusuna benziyorsa soruyu reddeder. Her hedefin hedef düzeyinde kabul edilmiş bir sorusu olmadan plan "
                      "kaydedilmez. Öğrencinin kendi makalelerinden", p["description"])
        self.assertIn("'program doğrulayamadı' diye işaretlenir", p["description"])
        self.assertEqual(h["inputSchema"]["properties"]["makaleler"]["type"], "array")
        self.assertEqual(h["inputSchema"]["required"], ["dersler"])
        hedef = p["inputSchema"]["properties"]["hedefler"]["items"]
        self.assertEqual(hedef["required"], ["id", "makale", "baslik", "bloom", "sayfalar"])
        self.assertEqual(p["inputSchema"]["required"], ["ogrenci", "sinav", "sorular"])


if __name__ == "__main__":
    unittest.main()

"""Oturum nesnesi (tools/oturum.py): oturum durumu tek yerde ve diskte. Kural içermez; yalnız durumu tutar.
"Önce anlat" denetiminin davranışı test_once_anlat.py'dedir.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import importlib.util
import json
import tempfile
import threading
import time
import unittest

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ornek_ders  # noqa: E402
import oturum  # noqa: E402

DERS = ornek_ders.DERS


def setUpModule():
    ornek_ders.kur()


def tearDownModule():
    ornek_ders.kaldir()


class OturumNesnesi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = oturum.Oturum(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def dosya(self, kimlik="buse-123", ders="akut"):
        with open(os.path.join(self.tmp.name, kimlik, ders + ".json"), encoding="utf-8") as f:
            return json.load(f)

    def test_ac_alanlari_isler_ve_diske_yazar(self):
        self.o.ac(ders="akut")
        self.assertEqual((self.o.ders, self.o.ogrenci, self.o.kimlik), ("akut", None, None))
        self.assertEqual(os.listdir(self.tmp.name), [], "öğrenci bilinmeden diske yazılmaz")
        self.o.egitmenler["akut"] = "mercan"
        once = time.time()
        self.o.ac(ogrenci="Buse", kimlik="buse-123")
        d = self.dosya()
        self.assertEqual((d["surum"], d["ogrenci"], d["ders"], d["egitmen"], d["anlatilan"]),
                         (oturum.SURUM, "buse-123", "akut", "mercan", []))
        self.assertTrue(once - 1 <= d["baslangic_t"] <= time.time())
        self.assertEqual(self.o.baslangic("buse-123", "akut"), d["baslangic_t"])
        self.o.ac(ders="baska")  # öğrenci verilmezse eskisi kalır
        self.assertEqual((self.o.ders, self.o.ogrenci, self.o.kimlik), ("baska", "Buse", "buse-123"))

    def test_baslangic_korunur_son_etkinlik_ilerler(self):
        self.o.ac(ogrenci="Buse", ders="akut", kimlik="buse-123")
        d1 = self.dosya()
        time.sleep(0.02)
        self.o.anlatildi("buse-123", "akut", ["H2", "H1"])
        self.o.anlatildi("buse-123", "akut", ["H1"])
        d2 = self.dosya()
        self.assertEqual(d2["baslangic_t"], d1["baslangic_t"])
        self.assertGreater(d2["son_etkinlik_t"], d1["son_etkinlik_t"])
        self.assertEqual(d2["anlatilan"], ["H1", "H2"])
        # Yeni nesne (Claude yeniden açıldı): diskteki oturum sürer, başlangıç aynı kalır.
        yeni = oturum.Oturum(self.tmp.name)
        yeni.ac(ogrenci="Buse", ders="akut", kimlik="buse-123")
        self.assertEqual(yeni.anlatilanlar("buse-123", "akut"), {"H1", "H2"})
        self.assertEqual(yeni.baslangic("buse-123", "akut"), d1["baslangic_t"])
        self.assertEqual((yeni.egitmenler, yeni.aktif, yeni.sessizlik_bas), ({}, {}, None), "bellekteki durum geri yüklenmez")

    def test_suresi_dolan_ya_da_bozuk_dosya_yeni_oturum_demektir(self):
        self.o.ac(ogrenci="Buse", ders="akut", kimlik="buse-123")
        self.o.anlatildi("buse-123", "akut", ["H1"])
        yol = os.path.join(self.tmp.name, "buse-123", "akut.json")
        d = self.dosya()
        d["son_etkinlik_t"] -= oturum.OMUR_SN + 1
        with open(yol, "w", encoding="utf-8") as f:
            json.dump(d, f)
        yeni = oturum.Oturum(self.tmp.name)
        self.assertEqual(yeni.anlatilanlar("buse-123", "akut"), set())
        self.assertIsNone(yeni.baslangic("buse-123", "akut"))
        yeni.ac(ogrenci="Buse", ders="akut", kimlik="buse-123")
        self.assertGreater(self.dosya()["baslangic_t"], d["baslangic_t"], "yeni oturum yeni başlangıç")
        for bozuk in ("{bozuk", "[]", '{"son_etkinlik_t": "x"}'):
            with open(yol, "w", encoding="utf-8") as f:
                f.write(bozuk)
            self.assertEqual(oturum.Oturum(self.tmp.name).anlatilanlar("buse-123", "akut"), set(), bozuk)

    def test_guvensiz_ad_diske_yazilmaz(self):
        for kimlik, ders in (("../x", "akut"), ("buse", "a/b"), ("buse", ".."), ("", "akut")):
            self.o.anlatildi(kimlik, ders, ["H1"])
        self.assertEqual(os.listdir(self.tmp.name), [])
        self.assertEqual(self.o.anlatilanlar(None, "a/b"), {"H1"}, "bellekte yine tutulur")

    def test_bekleyen_anlatimlar(self):
        self.o.anlatim_bekliyor(5, "akut", ["H1"])
        self.o.anlatim_bekliyor(6, "akut", [])        # hedefsiz komut izlenmez
        self.assertEqual(self.o.anlatim_al(5), ("akut", ["H1"]))
        self.assertIsNone(self.o.anlatim_al(5), "iz bir kez alınır")
        self.assertIsNone(self.o.anlatim_al(6))
        self.o.anlatim_bekliyor(7, "akut", ["H2"])
        self.o.anlatim_bekliyor(7, "akut", [])        # aynı numara hedefsiz yeniden kullanıldı: eski iz silinir
        self.assertIsNone(self.o.anlatim_al(7))
        for no in range(100, 100 + oturum.EN_COK_BEKLEYEN + 10):
            self.o.anlatim_bekliyor(no, "akut", ["H"])
        self.assertIsNone(self.o.anlatim_al(100), "en eski izler düşer")
        self.assertIsNotNone(self.o.anlatim_al(100 + oturum.EN_COK_BEKLEYEN + 9))
        self.o.bekleyenleri_birak()
        self.assertIsNone(self.o.anlatim_al(100 + oturum.EN_COK_BEKLEYEN + 8))

    def test_is_parcaciklari_birbirini_ezmez(self):
        self.o.ac(ogrenci="Buse", ders="akut", kimlik="buse-123")
        isler = [threading.Thread(target=lambda i=i: self.o.anlatildi("buse-123", "akut", ["H%d" % i])) for i in range(20)]
        for t in isler:
            t.start()
        for t in isler:
            t.join()
        self.assertEqual(len(self.dosya()["anlatilan"]), 20)


class AraclardaOturum(unittest.TestCase):
    """Araç sürecinin eski dört genel değişkeni (OTURUM, _SON_EGITMEN, _AKTIF, _sessizlik) artık tek nesnede."""

    def setUp(self):
        self.gecici = tempfile.TemporaryDirectory()
        spec = importlib.util.spec_from_file_location("tahta_mcp_oturum", os.path.join(KOK, "tools", "tahta-mcp.py"))
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)
        self.m.KAYIT_KOK = os.path.join(self.gecici.name, "kayitlar")
        self.m.ESKI_KAYIT_KOK = os.path.join(self.gecici.name, "eski")
        self.m._DEPO = None
        self._eski = (self.m.bilgi_bankasi.dizinle, self.m.ders_sonu.depo)
        self.m.bilgi_bankasi.dizinle = lambda *a, **k: None
        self.m.ders_sonu.depo = self.m.depo
        self.m.OTURUM.kok = os.path.join(self.gecici.name, "oturum")

    def tearDown(self):
        self.m.bilgi_bankasi.dizinle, self.m.ders_sonu.depo = self._eski
        self.gecici.cleanup()

    def arac(self, ad, **a):
        return json.loads(self.m.ISLEYICILER[ad](a)["content"][0]["text"])

    def test_eski_genel_degiskenler_kalmadi(self):
        for ad in ("_SON_EGITMEN", "_AKTIF", "_sessizlik"):
            self.assertFalse(hasattr(self.m, ad), ad)
        self.assertIsInstance(self.m.OTURUM, self.m.oturum_.Oturum)

    def test_egitmen_hazirla_oturumu_diske_isler(self):
        r = self.arac("egitmen_hazirla", ders=DERS, ogrenci="Buse", ayirt="123", egitmen="mercan")
        kimlik = r["ogrenci"]["kimlik"]
        o = self.m.OTURUM
        self.assertEqual((o.ders, o.ogrenci, o.kimlik), (DERS, kimlik, kimlik))
        secilen = o.egitmenler[DERS]
        self.assertEqual(self.m.surum_damgasi(DERS)["egitmen"], secilen, "sürüm damgası seçilen eğitmeni kullanır")
        with open(os.path.join(o.klasor(), kimlik, DERS + ".json"), encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual((d["ogrenci"], d["ders"], d["egitmen"]), (kimlik, DERS, secilen))
        self.assertEqual(o.baslangic(kimlik, DERS), d["baslangic_t"])

    def test_kayit_oku_adi_kimlige_cozer(self):
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        o = self.m.OTURUM
        self.assertEqual((o.ogrenci, o.kimlik, o.ders), ("Buse", "buse", DERS))
        self.assertTrue(os.path.isfile(os.path.join(o.klasor(), "buse", DERS + ".json")))

    def test_son_cagri_hata_formu_icin_tutulur(self):
        yazilan = []
        self.m.degerlendirme.otomatik_not = lambda kimlik, ders, n: yazilan.append((kimlik, ders, n["tur"]))
        cagir = lambda ad, **a: self.m.isle({"method": "tools/call", "id": 1, "params": {"name": ad, "arguments": a}})  # noqa: E731
        cagir("kayit_oku", ogrenci="Buse", ders=DERS)
        self.assertEqual(self.m.OTURUM.aktif, {"ogrenci": "Buse", "ders": DERS})
        r = cagir("tahta", adimlar=[])  # hata verir: "adimlar boş"
        self.assertTrue(r.get("isError"))
        self.assertEqual(yazilan, [("buse", DERS, "teknik")])


if __name__ == "__main__":
    unittest.main()

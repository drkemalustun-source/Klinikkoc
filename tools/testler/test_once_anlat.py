""""Önce anlat" denetimi (Kemal'in kararı, 28 Kasım 2026; Buse'nin raporu): önce-anlat kipinde, bu oturumda
anlatılmamış ve daha önce hiç çalışılmamış bir hedefin sorusu tahtaya gönderilmez.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import yalitim  # noqa: F401  (ilk içe aktarma: test yalıtımı)
import importlib.util
import json
import os
import sys
import tempfile
import unittest

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ornek_ders  # noqa: E402

DERS = ornek_ders.DERS


def setUpModule():
    ornek_ders.kur()


def tearDownModule():
    ornek_ders.kaldir()


class OnceAnlat(unittest.TestCase):
    def setUp(self):
        self.gecici = tempfile.TemporaryDirectory()
        spec = importlib.util.spec_from_file_location("tahta_mcp_once_anlat", os.path.join(KOK, "tools", "tahta-mcp.py"))
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)
        self.m.KAYIT_KOK = os.path.join(self.gecici.name, "kayitlar")
        self.m.ESKI_KAYIT_KOK = os.path.join(self.gecici.name, "eski")
        self.m._DEPO = None
        self._eski = (self.m.bilgi_bankasi.dizinle, self.m.ders_sonu.depo)
        self.m.bilgi_bankasi.dizinle = lambda *a, **k: None
        self.m.ders_sonu.depo = self.m.depo
        self.eski_ortam = os.environ.pop("KLINIK_KOC_KAYIT", None)
        self.gonderilen = []
        self.m.gonder = lambda komut, bekle=True: (self.gonderilen.append(komut) or {"durum": "bitti", "no": len(self.gonderilen)})

    def tearDown(self):
        self.m.bilgi_bankasi.dizinle, self.m.ders_sonu.depo = self._eski
        if self.eski_ortam is not None:
            os.environ["KLINIK_KOC_KAYIT"] = self.eski_ortam
        self.gecici.cleanup()

    def arac(self, ad, **a):
        r = self.m.ISLEYICILER[ad](a)
        return json.loads(r["content"][0]["text"])

    def soru(self, **a):
        return self.arac("soru_sor", soru="Hangisi?", secenekler=["A", "B"], **a)

    def test_anlatilmamis_hedefin_sorusu_gitmez(self):
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        r = self.soru(hedef="H1.a")
        self.assertEqual(r["durum"], "gonderilmedi")
        self.assertEqual(r["hedef"], ["H1.a"])
        self.assertEqual([k for k in self.gonderilen if k["tur"] == "soru"], [])

    def test_anlatilinca_gider(self):
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        self.arac("tahta", adimlar=[{"komutlar": [{"type": "title", "text": "H1.a"}], "anlat": "Anlatım."}],
                  hedef="H1.a", ders=DERS)
        r = self.soru(hedef="H1.a")
        self.assertNotEqual(r.get("durum"), "gonderilmedi")
        self.assertEqual(self.gonderilen[-1]["tur"], "soru")
        self.assertEqual(self.soru(hedef="H1.b")["durum"], "gonderilmedi", "başka hedef hâlâ anlatılmadı")

    def test_daha_once_calisilan_hedef_tekrar_sorulabilir(self):
        self.arac("kayit_yaz", ogrenci="Buse", ders=DERS,
                  hedefler=[{"id": "H2.a", "duzey": "anla", "yardim": "yardimsiz", "dogru": True}])
        self.assertNotEqual(self.soru(hedef="H2.a").get("durum"), "gonderilmedi")

    def test_once_yanitla_kipinde_ve_on_testte_engel_yok(self):
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        self.assertNotEqual(self.soru(hedef="H1.a", etiket="Ön test · 1/12").get("durum"), "gonderilmedi")
        self.arac("kayit_yaz", ogrenci="Buse", ders=DERS, mod="once_yanitla")
        self.assertNotEqual(self.soru(hedef="H1.a").get("durum"), "gonderilmedi")

    def test_hedef_verilmezse_engellemez(self):
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        self.assertNotEqual(self.soru().get("durum"), "gonderilmedi")


if __name__ == "__main__":
    unittest.main()

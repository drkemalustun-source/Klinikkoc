"""Tek JSON deposu (tools/depo_json.py): tek okuyucu, atomik tek yazar, kilitli oku–değiştir–yaz.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import json
import subprocess
import tempfile
import threading
import time
import unittest

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))

import depo_json  # noqa: E402
import ders_sonu  # noqa: E402


class DepoJson(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.yol = os.path.join(self.tmp.name, "alt", "veri.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_oku_iki_kip(self):
        self.assertIsNone(depo_json.oku(self.yol))
        self.assertEqual(depo_json.oku(self.yol, {}), {})
        with self.assertRaises(OSError):
            depo_json.oku_kati(self.yol)
        os.makedirs(os.path.dirname(self.yol))
        with open(self.yol, "w", encoding="utf-8") as f:
            f.write("{bozuk")
        self.assertEqual(depo_json.oku(self.yol, []), [])
        with self.assertRaises(ValueError):
            depo_json.oku_kati(self.yol)

    def test_yaz_atomik_ve_bicim_ayni(self):
        veri = {"ad": "Ayşe", "liste": [1, 2]}
        depo_json.yaz(self.yol, veri)  # klasörü kendisi açar
        with open(self.yol, encoding="utf-8") as f:
            self.assertEqual(f.read(), json.dumps(veri, ensure_ascii=False, indent=1))
        self.assertEqual(os.listdir(os.path.dirname(self.yol)), ["veri.json"], "geçici dosya kalmaz")
        with self.assertRaises(TypeError):
            depo_json.yaz(self.yol, {"x": object()})  # yazılamayan veri eski dosyayı bozmaz
        self.assertEqual(depo_json.oku_kati(self.yol), veri)
        self.assertEqual(os.listdir(os.path.dirname(self.yol)), ["veri.json"])

    def test_guncelle_iki_yazarda_kayip_olmaz(self):
        depo_json.yaz(self.yol, {})

        def yazar(onek):
            for i in range(40):
                depo_json.guncelle(self.yol, lambda a: a.update({"%s%d" % (onek, i): i}), {})
        isler = [threading.Thread(target=yazar, args=(o,)) for o in "abcd"]
        for t in isler:
            t.start()
        for t in isler:
            t.join()
        self.assertEqual(len(depo_json.oku_kati(self.yol)), 160)
        self.assertFalse(os.path.exists(self.yol + depo_json.KILIT_EKI), "kilit bırakılır")

    def test_guncelle_iki_surecte_kayip_olmaz(self):
        depo_json.yaz(self.yol, {})
        betik = ("import sys; sys.path.insert(0, %r); import depo_json\n"
                 "for i in range(40): depo_json.guncelle(%r, lambda a: a.update({sys.argv[1] + str(i): i}), {})\n"
                 % (os.path.join(KOK, "tools"), self.yol))
        surecler = [subprocess.Popen([sys.executable, "-c", betik, o]) for o in "ab"]
        for p in surecler:
            self.assertEqual(p.wait(60), 0)
        self.assertEqual(len(depo_json.oku_kati(self.yol)), 80)

    def test_kilit_ic_ice_ve_bayat(self):
        depo_json.yaz(self.yol, {})
        with depo_json.kilit(self.yol):
            with depo_json.kilit(self.yol):  # aynı iş parçacığı kendini beklemez
                self.assertTrue(os.path.exists(self.yol + depo_json.KILIT_EKI))
            self.assertTrue(os.path.exists(self.yol + depo_json.KILIT_EKI), "iç kilit dıştakini bırakmaz")
        self.assertFalse(os.path.exists(self.yol + depo_json.KILIT_EKI))
        # Çökmüş süreçten kalan kilit: bayatsa hemen, değilse kısa bekleyişten sonra devralınır; işlem yine yapılır.
        with open(self.yol + depo_json.KILIT_EKI, "w"):
            pass
        eski = time.time() - depo_json.KILIT_BAYAT_SN - 5
        os.utime(self.yol + depo_json.KILIT_EKI, (eski, eski))
        bas = time.time()
        depo_json.guncelle(self.yol, lambda a: a.update(x=1), {})
        self.assertLess(time.time() - bas, 1.0)
        with open(self.yol + depo_json.KILIT_EKI, "w"):
            pass
        with depo_json.kilit(self.yol, bekleme_sn=0.2):
            pass
        self.assertEqual(depo_json.oku_kati(self.yol), {"x": 1})
        # Klasör yoksa kilit hata vermez (asıl işlem kendi hatasını verir).
        with depo_json.kilit(os.path.join(self.tmp.name, "yok", "x.json")):
            pass

    def test_ayarlarin_tek_yazari(self):
        eski = os.environ.get("KLINIK_KOC_VERI")
        os.environ["KLINIK_KOC_VERI"] = self.tmp.name
        try:
            ders_sonu.ayar_guncelle(lambda a: a.update(profil="ogretmen"))
            self.assertEqual(ders_sonu.sinir_ayarla(3), 3.0)
            ders_sonu.ayar_guncelle(lambda a: a.update(arac_bekleme_sn=120))
            self.assertEqual(ders_sonu.ayarlar(), {"profil": "ogretmen", "depolama_siniri_gb": 3.0, "arac_bekleme_sn": 120})
            with open(ders_sonu.ayar_yolu(), "w", encoding="utf-8") as f:
                f.write("[]")  # nesne olmayan (bozuk) ayar dosyası: boş ayarlardan sürer
            ders_sonu.ayar_guncelle(lambda a: a.update(otomatik_uyandirma=False))
            self.assertEqual(ders_sonu.ayarlar(), {"otomatik_uyandirma": False})
        finally:
            os.environ["KLINIK_KOC_VERI"] = eski


if __name__ == "__main__":
    unittest.main()

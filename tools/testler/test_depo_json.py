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

    @unittest.skipIf(os.name == "nt", "Windows'ta izin biti yok")
    def test_izinler_kisisel_veri_ozel_otekiler_olagan(self):
        # İnceleme k3: ders, taslak ve ayar dosyaları olağan izinle (elle yazılmış dosya gibi); kişisel veri 0600.
        with open(os.path.join(self.tmp.name, "elle.txt"), "w") as f:
            f.write("x")
        olagan = os.stat(os.path.join(self.tmp.name, "elle.txt")).st_mode & 0o777
        izin = lambda yol: os.stat(yol).st_mode & 0o777  # noqa: E731
        depo_json.yaz(self.yol, {"a": 1})
        self.assertEqual(izin(self.yol), olagan)
        depo_json.guncelle(self.yol, lambda a: a.update(b=2), {})
        self.assertEqual(izin(self.yol), olagan)
        ozel = os.path.join(self.tmp.name, "ozel.json")
        depo_json.yaz(ozel, {"a": 1}, ozel=True)
        self.assertEqual(izin(ozel), 0o600)
        depo_json.guncelle(ozel, lambda a: a.update(b=2), {}, ozel=True)
        self.assertEqual(izin(ozel), 0o600)
        import kayit_deposu
        kayit = os.path.join(self.tmp.name, "kayitlar", "ada-123", "ders.json")
        kayit_deposu.atomik_yaz(kayit, {"ogrenci": "Ada"})
        self.assertEqual(izin(kayit), 0o600, "öğrenci kaydını yalnız sahibi okur")
        eski = (os.environ.get("KLINIK_KOC_VERI"), os.environ.get("KLINIK_KOC_KAYIT"))
        os.environ["KLINIK_KOC_VERI"] = os.path.join(self.tmp.name, "veri")
        os.environ["KLINIK_KOC_KAYIT"] = os.path.join(self.tmp.name, "veri", "kayitlar")
        try:
            ders_sonu.ayar_guncelle(lambda a: a.update(arac_bekleme_sn=120))
            self.assertEqual(izin(ders_sonu.ayar_yolu()), olagan, "ayar dosyası olağan izinle")
        finally:
            for k, v in zip(("KLINIK_KOC_VERI", "KLINIK_KOC_KAYIT"), eski):
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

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
        # Çökmüş süreçten kalan kilit: bayatsa hemen devralınır; işlem yine yapılır.
        with open(self.yol + depo_json.KILIT_EKI, "w"):
            pass
        eski = time.time() - depo_json.KILIT_BAYAT_SN - 5
        os.utime(self.yol + depo_json.KILIT_EKI, (eski, eski))
        bas = time.time()
        depo_json.guncelle(self.yol, lambda a: a.update(x=1), {})
        self.assertLess(time.time() - bas, 1.0)
        self.assertFalse(os.path.exists(self.yol + depo_json.KILIT_EKI))
        # Bayat olmayan kilit devralınmaz: bayatlayana kadar beklenir (burada 0,4 sn), sonra devralınır.
        with open(self.yol + depo_json.KILIT_EKI, "w"):
            pass
        bas = time.time()
        with depo_json.kilit(self.yol, bekleme_sn=0.1, bayat_sn=0.4) as k:
            self.assertTrue(k.benim)
            self.assertGreaterEqual(time.time() - bas, 0.35)
        self.assertEqual(depo_json.oku_kati(self.yol), {"x": 1})
        # Klasör yoksa kilit hata vermez (asıl işlem kendi hatasını verir).
        with depo_json.kilit(os.path.join(self.tmp.name, "yok", "x.json")):
            pass

    def test_canli_yazarin_kilidi_devralinmaz(self):
        # İnceleme Ö3 (kilit_dene.py): A kilidi 7 sn tutar (başta okur, sonda yazar); B 1. saniyede yazmak ister.
        # Eskiden B 5 sn sonra kilidi devralıp yazıyor, A eski kopyasını yazınca B'nin yazdığı kayboluyordu.
        depo_json.yaz(self.yol, {"ilk": 1})
        betik = ("import sys, time; sys.path.insert(0, %r); import depo_json\n"
                 "yol = %r\n"
                 "if sys.argv[1] == 'A':\n"
                 "    with depo_json.kilit(yol):\n"
                 "        t = depo_json.oku(yol, {})\n"
                 "        time.sleep(7)\n"
                 "        t['A'] = 'video eklendi'\n"
                 "        depo_json.yaz(yol, t)\n"
                 "else:\n"
                 "    time.sleep(1)\n"
                 "    depo_json.guncelle(yol, lambda d: d.update(B='claude önerisi') or d, {})\n"
                 % (os.path.join(KOK, "tools"), self.yol))
        surecler = [subprocess.Popen([sys.executable, "-c", betik, o]) for o in "AB"]
        for p in surecler:
            self.assertEqual(p.wait(60), 0)
        self.assertEqual(depo_json.oku_kati(self.yol), {"ilk": 1, "A": "video eklendi", "B": "claude önerisi"})
        self.assertFalse(os.path.exists(self.yol + depo_json.KILIT_EKI))

    def test_devralinan_kilidin_eski_sahibi_yeni_kilidi_silmez(self):
        depo_json.yaz(self.yol, {})
        kilit_yolu = self.yol + depo_json.KILIT_EKI
        a = depo_json.kilit(self.yol)
        sonuc = {}

        def b_isi():  # başka iş parçacığı: A'nın kilidi bayatlayınca devralır ve bir süre tutar
            with depo_json.kilit(self.yol, bayat_sn=0.3) as b:
                sonuc["b_aldi"] = b.benim
                sonuc["jeton"] = b.jeton
                time.sleep(0.6)
                sonuc["b_cikarken_kilit_duruyor"] = os.path.exists(kilit_yolu)
        with a:
            self.assertTrue(a.benim)
            with open(kilit_yolu, encoding="ascii") as f:
                self.assertEqual(f.read(), a.jeton, "kilit dosyasında sahibinin jetonu yazar")
            t = threading.Thread(target=b_isi)
            t.start()
            time.sleep(0.6)  # A "çöktü": kilidi bayatladı, B devraldı
            with open(kilit_yolu, encoding="ascii") as f:
                self.assertEqual(f.read(), sonuc["jeton"])
        # A çıktı: B'nin kilidine dokunmadı.
        self.assertTrue(os.path.exists(kilit_yolu), "eski sahip, devralanın kilidini silmez")
        t.join()
        self.assertEqual((sonuc["b_aldi"], sonuc["b_cikarken_kilit_duruyor"]), (True, True))
        self.assertFalse(os.path.exists(kilit_yolu))

    def test_bir_an_okunamayan_kilit_yine_birakilir(self):
        # Windows'ta virüs tarayıcı kilit dosyasını bir an tutarsa çıkışta yeniden denenir; kilit geride kalmaz.
        depo_json.yaz(self.yol, {})
        k = depo_json.kilit(self.yol)
        asil, sayac = k._sahibi, []

        def bir_an_okunamaz():
            sayac.append(1)
            return None if len(sayac) <= 2 else asil()
        with k:
            k._sahibi = bir_an_okunamaz
        self.assertFalse(os.path.exists(self.yol + depo_json.KILIT_EKI))
        self.assertEqual(len(sayac), 3)

    def test_kilit_dosyasi_olusturulamiyorsa_kisa_bekleyip_surer(self):
        # Yazılamayan klasör (Windows'ta PermissionError): kilit bayatlama süresi kadar değil, kısa süre beklenir.
        depo_json.yaz(self.yol, {})
        k = depo_json.kilit(self.yol, bekleme_sn=0.2)
        k._al = lambda: False
        bas = time.time()
        with k:
            self.assertFalse(k.benim)
        self.assertLess(time.time() - bas, 1.5)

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

"""PDF okuyucu kendi klasörüne kurulur (Kemal'in 1 Aralık 2026 raporu).

KUR'un indirdiği uv Python'u "EXTERNALLY-MANAGED" işaretlidir; düz "pip install" orada reddedilir. ek_paketler
pip'i --target ile kalıcı veri klasörüne kurar ve o klasörü yola ekler. Testler internete çıkmaz: pip çağrısı
sahte bir paket yazan bir işlevle değiştirilir.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import shutil
import unittest
from unittest import mock

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))

import ek_paketler  # noqa: E402
import makale_bulucu  # noqa: E402

SAHTE = "klinikkoc_sahte_paket"
SAHTE_P = ((SAHTE, SAHTE),)


def _sahte_pip(komut, **_):
    """pip yerine: --target klasörüne paketi yazar."""
    hedef = komut[komut.index("--target") + 1]
    os.makedirs(os.path.join(hedef, komut[-1]), exist_ok=True)
    with open(os.path.join(hedef, komut[-1], "__init__.py"), "w", encoding="utf-8") as f:
        f.write("")
    return 0


class EkPaketler(unittest.TestCase):
    def setUp(self):
        self.k = ek_paketler.klasor()
        shutil.rmtree(self.k, ignore_errors=True)
        self.addCleanup(shutil.rmtree, self.k, True)
        self.addCleanup(lambda: sys.path.remove(self.k) if self.k in sys.path else None)

    def test_windowsta_turkce_harfli_yolda_programdata(self):
        with mock.patch.object(ek_paketler.os, "name", "nt"), \
                mock.patch.dict(os.environ, {"PROGRAMDATA": "C:\\ProgramData"}), \
                mock.patch.object(ek_paketler.veri_yeri, "veri_kok", return_value="C:\\Users\\Gülşen\\KlinikKoc"):
            self.assertEqual(ek_paketler.taban(), os.path.join("C:\\ProgramData", "KlinikKoc"))
        with mock.patch.object(ek_paketler.os, "name", "nt"), \
                mock.patch.object(ek_paketler.veri_yeri, "veri_kok", return_value="C:\\Users\\ali\\KlinikKoc"):
            self.assertEqual(ek_paketler.taban(), "C:\\Users\\ali\\KlinikKoc")
        with mock.patch.object(ek_paketler.veri_yeri, "veri_kok", return_value="/Users/gülşen/KlinikKoc"):
            if os.name != "nt":
                self.assertEqual(ek_paketler.taban(), "/Users/gülşen/KlinikKoc")  # Mac ve Linux'ta sorun yok

    def test_klasor_kalici_veride_ve_python_surumune_gore(self):
        self.assertTrue(self.k.startswith(yalitim.VERI))
        self.assertTrue(self.k.endswith("py%d%d" % sys.version_info[:2]))

    def test_pip_target_ile_cagrilir_ve_paket_bulunur(self):
        with mock.patch("subprocess.call", side_effect=_sahte_pip) as pip:
            kalan = ek_paketler.kur(SAHTE_P, yaz=lambda *_: None)
        self.assertEqual(kalan, [])
        komut = pip.call_args[0][0]
        self.assertEqual(komut[-1], SAHTE)
        self.assertEqual(komut[:4], [sys.executable, "-m", "pip", "install"])
        self.assertEqual(komut[komut.index("--target") + 1], self.k)
        self.assertNotIn("--break-system-packages", komut)  # kullanıcının Python'una dokunulmaz
        self.assertNotIn("--upgrade", komut)  # klasörde olan (başka sürecin yüklediği) paket değiştirilmez
        self.assertTrue(ek_paketler.var(SAHTE))

    def test_surec_acildiktan_sonra_kurulan_paket_yeniden_baslatmadan_gorulur(self):
        # Açık sunucu: klasör yokken bakıldı, sonra başka bir süreç (KUR) kurdu
        self.assertFalse(ek_paketler.var(SAHTE))
        _sahte_pip(["--target", self.k, SAHTE])
        self.assertTrue(ek_paketler.var(SAHTE))

    def test_kurulamayan_bildirilir(self):
        with mock.patch("subprocess.call", return_value=1):
            self.assertEqual(ek_paketler.kur(SAHTE_P, yaz=lambda *_: None), [SAHTE])

    def test_kurulu_olan_yeniden_indirilmez(self):
        with mock.patch("subprocess.call") as pip:
            self.assertEqual(ek_paketler.kur((("json", "json"),), yaz=lambda *_: None), [])
        pip.assert_not_called()

    def test_hata_yazisi_tek_ve_tam_yollu(self):
        y = makale_bulucu.okuyucu_yok_yazisi()
        self.assertIn(sys.executable, y)
        self.assertIn(os.path.join(KOK, "tools", "makale_bulucu.py"), y)
        self.assertIn("KUR", y)
        self.assertIn(os.path.join(KOK, "tools", "makale_bulucu.py"), makale_bulucu.cizici_yok_yazisi())


class KendiligindenKurulum(unittest.TestCase):
    def setUp(self):
        self.k = ek_paketler.klasor()
        shutil.rmtree(self.k, ignore_errors=True)
        self.addCleanup(shutil.rmtree, self.k, True)
        self.addCleanup(ek_paketler._BASARISIZ.clear)
        self.addCleanup(lambda: sys.path.remove(self.k) if self.k in sys.path else None)

    def test_testlerde_kapali(self):
        with mock.patch("subprocess.call") as pip:
            self.assertFalse(ek_paketler.gerekirse_kur(SAHTE_P))
            self.assertIsNone(ek_paketler.arka_planda((SAHTE_P, None)))
        pip.assert_not_called()

    def test_eksikse_kurar_basarisizsa_hemen_yinelemez(self):
        with mock.patch.dict(os.environ, {"KLINIK_KOC_PAKET_KURMA": ""}):
            with mock.patch("subprocess.call", return_value=1) as pip:
                self.assertFalse(ek_paketler.gerekirse_kur(SAHTE_P))
                self.assertFalse(ek_paketler.gerekirse_kur(SAHTE_P))  # internet yokken her istekte beklemesin
            self.assertEqual(pip.call_count, 1)
            ek_paketler._BASARISIZ.clear()
            with mock.patch("subprocess.call", side_effect=_sahte_pip):
                self.assertTrue(ek_paketler.gerekirse_kur(SAHTE_P))

    def test_arka_planda_kurar_ve_haber_verir(self):
        olan = []
        with mock.patch.dict(os.environ, {"KLINIK_KOC_PAKET_KURMA": ""}):
            with mock.patch("subprocess.call", side_effect=_sahte_pip):
                t = ek_paketler.arka_planda((SAHTE_P, lambda: olan.append(1)), ((("json", "json"),), lambda: olan.append(2)))
                t.join(10)
        self.assertEqual(olan, [1])  # eksik olmayan grup atlanır
        self.assertTrue(ek_paketler.var(SAHTE))

    def test_hepsi_birlikte_olmazsa_tek_tek(self):
        def pip(komut, **_):
            if len(komut) - komut.index("--target") - 2 > 1:
                return 1  # birlikte kurulum başarısız
            return _sahte_pip(komut) if komut[-1] == "bir" else 1
        with mock.patch("subprocess.call", side_effect=pip):
            kalan = ek_paketler.kur((("bir", "bir"), ("iki", "iki")), yaz=lambda *_: None)
        self.assertEqual(kalan, ["iki"])
        self.assertTrue(ek_paketler.var("bir"))

    def test_piper_ve_anlam_da_ayni_yoldan(self):
        for ad in ("ses-uret.py", "bilgi_bankasi.py", "dizin-uret.py"):
            with open(os.path.join(KOK, "tools", ad), encoding="utf-8") as f:
                metin = f.read()
            self.assertRegex(metin, r"(ek_paketler|ek)\.kur\(", ad)
            self.assertNotIn('"--upgrade"] + PAKETLER', metin, ad)
            self.assertNotIn('"onnxruntime", "tokenizers", "numpy"]', metin, ad)


class SurecKilidi(unittest.TestCase):
    def setUp(self):
        self.yol = os.path.join(os.path.dirname(ek_paketler.klasor()), ".kuruluyor")
        self.addCleanup(lambda: os.path.exists(self.yol) and os.remove(self.yol))

    def test_kilit_alinir_ve_birakilir(self):
        with ek_paketler._surec_kilidi():
            self.assertTrue(os.path.exists(self.yol))
        self.assertFalse(os.path.exists(self.yol))

    def test_bayat_kilit_yok_sayilir(self):
        os.makedirs(os.path.dirname(self.yol), exist_ok=True)
        with open(self.yol, "w") as f:
            f.write("1")
        eski = os.path.getmtime(self.yol) - ek_paketler.KILIT_BAYAT_SN - 5
        os.utime(self.yol, (eski, eski))
        with ek_paketler._surec_kilidi():
            pass
        self.assertFalse(os.path.exists(self.yol))

    def test_dolu_kilitte_bekler_sure_dolunca_kilitsiz_surer(self):
        os.makedirs(os.path.dirname(self.yol), exist_ok=True)
        with open(self.yol, "w") as f:
            f.write("1")
        with mock.patch.object(ek_paketler, "KILIT_BEKLE_SN", 0), mock.patch("time.sleep"):
            with ek_paketler._surec_kilidi():
                pass
        self.assertTrue(os.path.exists(self.yol))  # başkasının kilidi silinmez

    def test_klasor_yolun_sonuna_eklenir(self):
        k = ek_paketler.klasor()
        os.makedirs(k, exist_ok=True)
        self.addCleanup(lambda: sys.path.remove(k) if k in sys.path else None)
        ek_paketler.yolu_ekle()
        self.assertEqual(sys.path[-1], k)  # bilgisayardaki ve Duyu'daki paketler önce gelir


class KisaKomutKalmadi(unittest.TestCase):
    def test_python_tools_makale_bulucu_yazisi_yok(self):
        for ad in ("makale_bulucu.py", "sihirbaz.py", "sunucu.py", "tahta-mcp.py", "makale_sekil.py"):
            if not os.path.exists(os.path.join(KOK, "tools", ad)):
                continue  # öğrenci sürümünde sihirbaz.py yok
            with open(os.path.join(KOK, "tools", ad), encoding="utf-8") as f:
                metin = f.read()
            self.assertNotIn('"PDF okuyucu kurulu değil. Kurmak için: python', metin, ad)
            self.assertNotIn("python tools/makale_bulucu.py --kur\")", metin, ad)
            self.assertNotIn('"pip", "install", "--upgrade"] + eksik', metin, ad)


if __name__ == "__main__":
    unittest.main()

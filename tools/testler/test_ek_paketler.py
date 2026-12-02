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

    def test_klasor_kalici_veride_ve_python_surumune_gore(self):
        self.assertTrue(self.k.startswith(yalitim.VERI))
        self.assertTrue(self.k.endswith("py%d%d" % sys.version_info[:2]))

    def test_pip_target_ile_cagrilir_ve_paket_bulunur(self):
        with mock.patch("subprocess.call", side_effect=_sahte_pip) as pip:
            kalan = ek_paketler.kur([SAHTE], yaz=lambda *_: None)
        self.assertEqual(kalan, [])
        komut = pip.call_args[0][0]
        self.assertEqual(komut[:4], [sys.executable, "-m", "pip", "install"])
        self.assertEqual(komut[komut.index("--target") + 1], self.k)
        self.assertNotIn("--break-system-packages", komut)  # kullanıcının Python'una dokunulmaz
        self.assertTrue(ek_paketler.var(SAHTE))

    def test_surec_acildiktan_sonra_kurulan_paket_yeniden_baslatmadan_gorulur(self):
        # Açık sunucu: klasör yokken bakıldı, sonra başka bir süreç (KUR) kurdu
        self.assertFalse(ek_paketler.var(SAHTE))
        _sahte_pip(["--target", self.k, SAHTE])
        self.assertTrue(ek_paketler.var(SAHTE))

    def test_kurulamayan_bildirilir(self):
        with mock.patch("subprocess.call", return_value=1):
            self.assertEqual(ek_paketler.kur([SAHTE], yaz=lambda *_: None), [SAHTE])

    def test_kurulu_olan_yeniden_indirilmez(self):
        with mock.patch("subprocess.call") as pip:
            self.assertEqual(ek_paketler.kur(["json"], yaz=lambda *_: None), [])
        pip.assert_not_called()

    def test_hata_yazisi_tek_ve_tam_yollu(self):
        y = makale_bulucu.okuyucu_yok_yazisi()
        self.assertIn(sys.executable, y)
        self.assertIn(os.path.join(KOK, "tools", "makale_bulucu.py"), y)
        self.assertIn("KUR", y)
        self.assertIn(os.path.join(KOK, "tools", "makale_bulucu.py"), makale_bulucu.cizici_yok_yazisi())


class KisaKomutKalmadi(unittest.TestCase):
    def test_python_tools_makale_bulucu_yazisi_yok(self):
        for ad in ("makale_bulucu.py", "sihirbaz.py", "sunucu.py", "tahta-mcp.py", "makale_sekil.py"):
            with open(os.path.join(KOK, "tools", ad), encoding="utf-8") as f:
                metin = f.read()
            self.assertNotIn('"PDF okuyucu kurulu değil. Kurmak için: python', metin, ad)
            self.assertNotIn("python tools/makale_bulucu.py --kur\")", metin, ad)
            self.assertNotIn('"pip", "install", "--upgrade"] + eksik', metin, ad)


if __name__ == "__main__":
    unittest.main()

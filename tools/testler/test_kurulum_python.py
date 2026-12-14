"""Windows kurulumu: uygun Python (3.10–3.13) seçimi ve gerekirse KlinikKoç'un kendi Python'unu indirmesi.
Betik Windows'ta denenir; bu testler yalnız metnin bozulmadığını ve indirilen Python'un korunduğunu denetler.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import unittest

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))


def _oku(ad):
    with open(os.path.join(KOK, ad), "rb") as f:
        return f.read()


class KurulumPython(unittest.TestCase):
    def setUp(self):
        self.kur = _oku("KUR-Windows.bat").decode("ascii")

    def test_satir_sonlari_ve_ascii(self):
        for ad in ("KUR-Windows.bat", "BASLAT-Windows.bat"):
            ham = _oku(ad)
            ham.decode("ascii")  # cmd UTF-8 olmayan harfte bozulur
            self.assertNotIn(b"\n", ham.replace(b"\r\n", b""), ad + ": yalnız CRLF")

    def test_once_bilgisayardaki_uygun_python(self):
        k = self.kur
        self.assertIn("for %%v in (3.14 3.13 3.12 3.11 3.10)", k)
        self.assertLess(k.index("for %%v in (3.14 3.13 3.12 3.11 3.10)"), k.index("Invoke-WebRequest"))
        self.assertIn("(3, 10) <= sys.version_info[:2] <= (3, 14)", k)
        # Eski kurulumlar "python" ile kayıtlı: uygunsa o önce seçilir (Duyu paketleri o Python'a kurulu)
        self.assertLess(k.index('set "PY=python"'), k.index("for %%v in (3.14 3.13 3.12 3.11 3.10)"))
        # Gizli denemeler girdi beklemesin
        self.assertIn('<nul >nul 2>nul && set "PY=python"', k)

    def test_indirme_sabit_surum_ve_sisteme_dokunmaz(self):
        k = self.kur
        self.assertIn("astral-sh/uv/releases/download/0.9.0/", k)
        self.assertNotIn("latest", k)
        self.assertNotIn("| iex", k)
        self.assertIn('--install-dir "%KOK%.python" --no-bin --no-registry', k)

    def test_alt_yordam_ana_akistan_ayri(self):
        k = self.kur
        self.assertIn("call :python_bul", k)
        self.assertLess(k.index("exit /b 0\r\n\r\n:python_bul"), len(k))
        # indirme başarısız olursa eski "3.12 kurun" mesajına düşer
        self.assertIn("if not defined PY (", k)
        self.assertIn("python.org/downloads", k)

    def test_secilen_python_kaydedilir_ve_baslat_kullanir(self):
        self.assertIn('> "%KOK%.python\\secilen.txt"', self.kur)
        b = _oku("BASLAT-Windows.bat").decode("ascii")
        self.assertIn('set /p PYYOL=<".python\\secilen.txt"', b)
        self.assertIn('if defined PYYOL if exist "%PYYOL%" set PY="%PYYOL%"', b)

    def test_sunucu_araligi_pocketi_kapsar(self):
        """Sunucu için 3.10–3.14 (bugün çalışan 3.14 kurulumları değişmesin; Kemal'in bilgisayarı 3.14). Pocket
        kendi ortamını 3.10–3.13 ile ayrıca kurar (pocket_ses.UYGUN); sunucu aralığı onu kapsamalı."""
        import pocket_ses
        (a1, a2), (u1, u2) = pocket_ses.UYGUN
        self.assertEqual((a1, a2), (3, 10))
        self.assertLessEqual((u1, u2), (3, 14))
        self.assertIn("(3, 10) <= sys.version_info[:2] <= (3, 14)", self.kur)

    def test_python_klasoru_korunur(self):
        import eski_surumler
        import surum
        import yayin_denetimi
        self.assertIn(".python/", surum.KORUNAN)
        self.assertIn(".python", eski_surumler.YEDEGE_GIRMEZ)
        self.assertIn(".python", eski_surumler.ATLA)
        self.assertIn(".python/", yayin_denetimi.YASAK_KLASORLER)
        with open(os.path.join(KOK, ".gitignore"), encoding="utf-8") as f:
            self.assertIn(".python/", f.read().split())




class KurulumMac(unittest.TestCase):
    """Mac'te de Windows'taki seçim: 3.15 (Homebrew'un en yenisi) atlanır, uygun yoksa kendi Python'u indirilir."""
    def setUp(self):
        self.kur = _oku("KUR-Mac.command").decode("utf-8")
        self.bul = _oku("tools/python-bul.sh").decode("utf-8")

    def test_kur_secilen_pythonu_kullanir_ve_kaydeder(self):
        self.assertIn('PY="$(bash tools/python-bul.sh)"', self.kur)
        self.assertIn('echo "$PY" > .python/secilen.txt', self.kur)
        self.assertNotIn("python3 tools/", self.kur)
        b = _oku("BASLAT-Mac.command").decode("utf-8")
        self.assertIn(".python/secilen.txt", b)
        self.assertIn('"$PY" tools/sunucu.py', b)
        self.assertNotIn("\npython3 tools/", b)

    def test_aralik_ve_sabit_indirme(self):
        self.assertIn("(3, 10) <= sys.version_info[:2] <= (3, 14)", self.bul)  # Duyu 3.10 ister; 3.15'te paket yok
        self.assertIn("astral-sh/uv/releases/download/0.9.0/", self.bul)
        self.assertNotIn("latest", self.bul)
        self.assertIn('--install-dir "$KOK/.python"', self.bul)
        # Önce bilgisayardaki Python; indirme en sonda
        self.assertLess(self.bul.index("python3.$v"), self.bul.index("curl"))

    def test_satir_sonlari_lf(self):
        for ad in ("KUR-Mac.command", "BASLAT-Mac.command", "tools/python-bul.sh"):
            self.assertNotIn(b"\r\n", _oku(ad), ad)


if __name__ == "__main__":
    unittest.main()

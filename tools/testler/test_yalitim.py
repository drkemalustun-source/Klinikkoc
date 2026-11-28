"""Test yalıtımının kendisi (tools/testler/yalitim.py): testler gerçek veriye, internete ve depoya dokunmaz.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import socket
import unittest
import urllib.error
import urllib.request

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))

import veri_yeri  # noqa: E402


class Yalitim(unittest.TestCase):
    def test_veri_klasorleri_gecici_yerde(self):
        for yol in (veri_yeri.veri_kok(), veri_yeri.kayit_kok(), veri_yeri.makale_kok(), veri_yeri.indirilenler(),
                    veri_yeri.paylasilan_kok()):
            self.assertTrue(os.path.abspath(yol).startswith(yalitim.GECICI + os.sep), yol)
        self.assertIsNone(veri_yeri.ortak_klasor())
        self.assertFalse(veri_yeri.kayit_ortamdan_mi())

    def test_yerel_olmayan_baglanti_acilmaz(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            with self.assertRaises(OSError):
                s.connect(("192.0.2.1", 80))  # belgeleme için ayrılmış adres; istek yalıtımda kesilir
        finally:
            s.close()
        with self.assertRaises(OSError):
            socket.getaddrinfo("ornek.invalid", 443)

    def test_internet_istegi_hemen_reddedilir(self):
        with self.assertRaises((urllib.error.URLError, OSError)):
            urllib.request.urlopen("https://ornek.invalid/", timeout=5)
        for ad in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
            self.assertEqual(os.environ[ad], "http://127.0.0.1:%d" % yalitim.KAPALI_KAPI)

    def test_yerel_baglanti_calisir(self):
        d = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        d.bind(("127.0.0.1", 0))
        d.listen(1)
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.connect(d.getsockname())
        finally:
            s.close()
            d.close()


if __name__ == "__main__":
    unittest.main()

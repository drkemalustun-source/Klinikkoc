"""4.1.3 küçük düzeltmeleri (Kanıta dayalı diş hekimliği raporları, 28 Kasım 2026).
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import ssl
import unittest
import urllib.error

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))

import makale_bulucu as mb  # noqa: E402


def _oku(*yol):
    with open(os.path.join(KOK, *yol), encoding="utf-8") as f:
        return f.read()


class AgHatasiNedeni(unittest.TestCase):
    def test_sertifika_hatasi_internet_yok_denmez(self):
        ag = mb.Ag()
        e = urllib.error.URLError(ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed"))
        n = ag.neden(e)
        self.assertIn("SSL", n)
        self.assertNotIn("internet yok", n)

    def test_site_yanit_verdi(self):
        ag = mb.Ag()
        ag.ulasildi = True
        n = ag.neden(urllib.error.HTTPError("https://api.crossref.org/works/x", 404, "Not Found", {}, None))
        self.assertIn("404", n)

    def test_ulasilamadi(self):
        n = mb.Ag().neden(urllib.error.URLError(OSError("Name or service not known")))
        self.assertIn("ulaşılamadı", n)


class TahtaDuzeltmeleri(unittest.TestCase):
    def test_kesikli_sekilde_pathlength_yok(self):
        js = _oku("js", "board.js")
        self.assertIn("const pl = sh.dashed ? null : 1;", js)
        self.assertNotIn("class: cls, pathLength: 1", js)

    def test_arac_aciklamasi_sira_yerlesim_ve_hiza(self):
        import mcp_araclar
        tahta = next(a for a in mcp_araclar.ARACLAR if a["name"] == "tahta")["description"]
        self.assertIn("bekle:false ile gönderilen tahta çağrıları sıraya girer", tahta)
        self.assertIn("iki sütuna geçer", tahta)
        self.assertIn("varsayılan middle", mcp_araclar.KOMUT_SEMASI["description"])

    def test_sihirbaz_kimlik_uyarisi_temizlenir(self):
        self.assertIn("$('#genelMesaj').replaceChildren();", _oku("js", "sihirbaz.js"))


class HazirlaniyorIsareti(unittest.TestCase):
    """Kemal'in seçimi (28 Kasım 2026): C, kendini çizen diş."""

    def test_isaret_ve_davranis(self):
        html = _oku("canli.html")
        self.assertIn('id="hazirlaniyor"', html)
        self.assertIn("Sıradaki bölüm hazırlanıyor…", html)
        js = _oku("js", "canli.js")
        self.assertIn("if (sonTur) hazirlaniyorKur(sonTur);", js)
        self.assertIn("if (k.tur !== 'goruntu') hazirlaniyorGizle();", js)
        for kosul in ("qEl.hidden", "!durak.aktif", "!claudeDinliyor", "AT.molada"):
            self.assertIn(kosul, js[js.index("function hazirlaniyorUygun"):js.index("function hazirlaniyorKur")])
        css = _oku("css", "canli.css")
        self.assertIn("@keyframes hazirlaniyor-ciz", css)
        self.assertIn("prefers-reduced-motion", css)


if __name__ == "__main__":
    unittest.main()

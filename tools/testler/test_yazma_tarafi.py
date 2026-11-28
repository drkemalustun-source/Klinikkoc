"""Aşama 5 (4.1.3) testleri: ders hazırlamanın yazma tarafı.

Öneriler eklenir (silinmez), Claude'un eklediği not onaya kadar hiçbir pakete girmez, serbest çizim ve kaydedilmiş
anlatım bölümleri öğretmen onayıyla pakete girer, Paketle onaylı bölümlerden ders.json üretir.
Öğrenci sürümünde ders hazırlama dosyaları yoktur; bu testler orada atlanır.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import io
import json
import tempfile
import unittest
import zipfile

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))

import ders_paketi  # noqa: E402
import vaka_denetle  # noqa: E402
try:
    import sihirbaz as sh  # noqa: E402
except ImportError:  # öğrenci sürümü
    sh = None

UZUN = "Plak birikimi ve konak yanıtı birlikte değerlendirilir; klinik tablo hastadan hastaya değişir. "
NOT_METNI = ("# Nekrotizan gingivitisi ayırt et\n\nPapil nekrozu, ağrı ve kanama üçlüsü tanı koydurur. " + UZUN +
             "\n\n# Tedaviyi açıkla\n\nMekanik temizlik ve ağız gargarası ilk basamaktır. " + UZUN).encode("utf-8")


@unittest.skipIf(sh is None, "öğrenci sürümü: ders hazırlama dosyaları yok")
class Temel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.kok = os.path.join(t, "program")
        os.makedirs(os.path.join(self.kok, "lessons"))
        self.eski = (ders_paketi.KOK, vaka_denetle.KOK)
        ders_paketi.KOK = vaka_denetle.KOK = self.kok
        self.ortam = {k: os.environ.get(k) for k in ("KLINIK_KOC_VERI", "KLINIK_KOC_MAKALE")}
        os.environ["KLINIK_KOC_VERI"] = os.path.join(t, "veri")
        os.environ["KLINIK_KOC_MAKALE"] = os.path.join(t, "Makaleler")
        self.cikis = os.path.join(t, "paketler")

    def tearDown(self):
        ders_paketi.KOK, vaka_denetle.KOK = self.eski
        for k, v in self.ortam.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def taslak(self, ders="akut", notlu=True):
        sh.yeni(ders, "Akut lezyonlar")
        if notlu:
            sh.not_ekle(ders, NOT_METNI, "not.md", "fakulte")
        sh.oge_kaydet(ders, "hedefler", {"baslik": "NG'yi ayırt eder", "bloom": "cozumle", "sayfalar": [1]})
        return ders

    def paket_dosyalari(self, ders="akut"):
        """{paket adı: {zip içindeki yol: bayt}} (açık ve fakülte)."""
        out = {}
        for ad in ("acik", "fakulte"):
            with zipfile.ZipFile(os.path.join(self.cikis, "%s-%s.zip" % (ders, ad))) as z:
                out[ad] = {n: z.read(n) for n in z.namelist()}
        return out


class OnerilerEklenir(Temel):
    """S6: oneri_yaz bekleyen önerileri silmez; yenileri sona ekler, kimlikler çakışmaz."""

    def test_ikinci_gonderim_bekleyenleri_silmez(self):
        d = self.taslak()
        sh.oneri_yaz(d, {"hedefler": [{"baslik": "A eder"}, {"baslik": "B eder"}]})
        o = sh.oneri_yaz(d, {"hedefler": [{"baslik": "C eder"}]})
        self.assertEqual([(x["baslik"], x["oneri_id"]) for x in o["hedefler"]],
                         [("A eder", "claude-h-1"), ("B eder", "claude-h-2"), ("C eder", "claude-h-3")])

    def test_kural_onerileri_claudeunkileri_ezmez(self):
        d = self.taslak()
        sh.oneri_yaz(d, {"hedefler": [{"baslik": "Claude'un hedefi"}], "sorular": [{"metin": "Claude'un sorusu"}]})
        o = sh.kural_onerileri(d)
        self.assertEqual(o["hedefler"][0]["baslik"], "Claude'un hedefi")
        self.assertIn("kural", {x["kim"] for x in o["hedefler"]})
        self.assertEqual(o["sorular"][0]["metin"], "Claude'un sorusu")
        # Hızlı önerilere ikinci kez basmak aynı önerileri çoğaltmaz.
        n = {k: len(v) for k, v in o.items() if isinstance(v, list)}
        o2 = sh.kural_onerileri(d)
        self.assertEqual({k: len(v) for k, v in o2.items() if isinstance(v, list)}, n)

    def test_kimlik_yeniden_kullanilmaz(self):
        d = self.taslak()
        o = sh.oneri_yaz(d, {"hedefler": [{"baslik": "A eder"}, {"baslik": "B eder"}]})
        sh.oneri_reddet(d, "hedefler", o["hedefler"][1]["oneri_id"])
        sh.oneri_kabul(d, "hedefler", o["hedefler"][0]["oneri_id"])
        o = sh.oneri_yaz(d, {"hedefler": [{"baslik": "C eder"}]})
        self.assertEqual([x["oneri_id"] for x in o["hedefler"]], ["claude-h-3"],
                         "silinen ya da kabul edilen önerinin kimliği yeni öneriye verilmemeli")
        # Sayfada eski kalmış kart (claude-h-2) başka bir öneriyi kabul edemez.
        with self.assertRaises(ValueError):
            sh.oneri_kabul(d, "hedefler", "claude-h-2")

    def test_sayacsiz_eski_taslak(self):
        d = self.taslak()
        t = sh.taslak_oku(d)
        t["oneriler"] = {"hedefler": [{"baslik": "Eski", "oneri_id": "claude-h-7", "kim": "claude"}]}
        sh.taslak_yaz(d, t)
        o = sh.oneri_yaz(d, {"hedefler": [{"baslik": "Yeni"}]})
        self.assertEqual([x["oneri_id"] for x in o["hedefler"]], ["claude-h-7", "claude-h-8"])

    def test_oneri_onay_bilgisi_tasiyamaz(self):
        d = self.taslak()
        o = sh.oneri_yaz(d, {"cizimler": [{"baslik": "X", "sablon": "dis", "onay": {"tarih": "2026"}, "onayla": True}]})
        self.assertNotIn("onay", o["cizimler"][0])
        self.assertNotIn("onayla", o["cizimler"][0])


if __name__ == "__main__":
    unittest.main()

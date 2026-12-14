"""Duyu dikte modeli Türkçe harfli yolda da açılır (2 Aralık 2026).

Windows'ta sentencepiece yolunda Türkçe harf olan dosyayı açamıyor; Windows kullanıcı adı Türkçe harfliyse
(C:\\Users\\Gülşen\\AppData\\...) dikte modeli açılmıyordu. sunucu.sentencepiece_yolu_yamasi böyle yolda dosyayı
kendisi okuyup içeriği bellekten verir. Gerçek sentencepiece ile Windows'ta CI'ın "kurulum" işi dener; burada sahte
bir sentencepiece ile mantık denenir.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import tempfile
import types
import unittest
from unittest import mock

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))

import sunucu  # noqa: E402


class SahteIslemci:
    """sentencepiece.SentencePieceProcessor yerine: Türkçe harfli yolu açamayan (Windows'taki gibi) bir yükleyici."""
    def LoadFromFile(self, dosya):
        if any(ord(c) > 127 for c in dosya):
            raise RuntimeError('NOT_FOUND: "%s": No such file or directory' % dosya)
        self.yuklenen = ("yol", dosya)
        return True

    def LoadFromSerializedProto(self, veri):
        self.yuklenen = ("bellek", veri)
        return True


class DuyuYolu(unittest.TestCase):
    def setUp(self):
        sinif = type("SentencePieceProcessor", (SahteIslemci,), {})
        self.mod = types.SimpleNamespace(SentencePieceProcessor=sinif)
        yama = mock.patch.dict(sys.modules, {"sentencepiece": self.mod})
        yama.start()
        self.addCleanup(yama.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _dosya(self, klasor):
        k = os.path.join(self.tmp.name, klasor)
        os.makedirs(k)
        yol = os.path.join(k, "spm.model")
        with open(yol, "wb") as f:
            f.write(b"model-baytlari")
        return yol

    def test_turkce_harfli_yol_bellekten_yuklenir(self):
        self.assertTrue(sunucu.sentencepiece_yolu_yamasi())
        yol = self._dosya("Gülşen ğüşİ")
        p = self.mod.SentencePieceProcessor()
        self.assertTrue(p.LoadFromFile(yol))
        self.assertEqual(p.yuklenen, ("bellek", b"model-baytlari"))

    def test_ascii_yolda_davranis_aynen(self):
        sunucu.sentencepiece_yolu_yamasi()
        yol = self._dosya("ascii")
        p = self.mod.SentencePieceProcessor()
        p.LoadFromFile(yol)
        self.assertEqual(p.yuklenen, ("yol", yol))

    def test_iki_kez_yamanmaz(self):
        sunucu.sentencepiece_yolu_yamasi()
        ilk = self.mod.SentencePieceProcessor.LoadFromFile
        sunucu.sentencepiece_yolu_yamasi()
        self.assertIs(self.mod.SentencePieceProcessor.LoadFromFile, ilk)

    def test_sentencepiece_yoksa_sessiz(self):
        with mock.patch.dict(sys.modules, {"sentencepiece": None}):
            self.assertFalse(sunucu.sentencepiece_yolu_yamasi())

    def test_model_yuklenmeden_once_yamanir(self):
        with open(os.path.join(KOK, "tools", "sunucu.py"), encoding="utf-8") as f:
            metin = f.read()
        self.assertLess(metin.index("            sentencepiece_yolu_yamasi()"),
                        metin.index("from duyu_small import DuyuSmall"))


if __name__ == "__main__":
    unittest.main()

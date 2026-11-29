"""Claude'un iki sihirbaz aracı (4.1.3, Aşama 5): sihirbaz_taslak_ac ve sihirbaz_not_ekle.

Gerçek sunucu ve gerçek araç süreci çalışır: araçlar taslağa kendileri yazmaz, sunucunun sihirbaz uçlarını çağırır.
Not, öğretmenin gösterdiği dosyadan eklenir ve onay bekler. Öğrenci sürümünde bu araçlar yoktur; testler atlanır.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import json
import shutil
import unittest

from test_canli_akis import AkisTemeli  # noqa: E402

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))
try:
    import sihirbaz as sh  # noqa: E402
except ImportError:  # öğrenci sürümü
    sh = None

NOT = ("# Cerrahi karar\n\nCep derinliği altı milimetreyi geçince cerrahi düşünülür. Plak birikimi ve konak yanıtı "
       "birlikte değerlendirilir; klinik tablo hastadan hastaya değişir.\n")


@unittest.skipIf(sh is None, "öğrenci sürümü: ders hazırlama dosyaları yok")
class SihirbazAraclari(AkisTemeli):
    DERSLER = ("arac-taslagi", "arac-taslagi-2")

    def setUp(self):
        super().setUp()
        self.temizle()
        self.cl = self.sahte_claude()

    def tearDown(self):
        super().tearDown()
        self.temizle()

    def temizle(self):
        for d in self.DERSLER:
            shutil.rmtree(sh.taslak_klasoru(d), ignore_errors=True)

    def arac(self, ad, arg):
        y = self.cl.yanit(self.cl.arac(ad, arg), 20)
        return bool(y["result"].get("isError")), y["result"]["content"][0]["text"]

    def test_araclar_ogretmen_profilinde_ve_tam_iki_tane(self):
        y = self.cl.cagir_bekle("tools/list")
        adlar = {a["name"] for a in y["result"]["tools"]}
        yeni = {a for a in adlar if a.startswith("sihirbaz_")}
        self.assertEqual(yeni, {"sihirbaz_oku", "sihirbaz_oner", "sihirbaz_taslak_ac", "sihirbaz_not_ekle"},
                         "sihirbaz araçları büyümemeli: ders hazırlama yardımcısı ayrı iştir")

    def test_taslak_acar_karti_yazar(self):
        hata, y = self.arac("sihirbaz_taslak_ac", {"ders": "arac-taslagi", "baslik": "Akut lezyonlar",
                                                   "duzey": "Uzmanlık", "egitmen": "mercan"})
        self.assertFalse(hata, y)
        y = json.loads(y)
        self.assertEqual((y["durum"], y["duzey"], y["egitmen"]), ("açıldı", "Uzmanlık", "mercan"))
        t = sh.taslak_oku("arac-taslagi")
        self.assertEqual((t["baslik"], t["duzey"], t["egitmen"]), ("Akut lezyonlar", "Uzmanlık", "mercan"))
        # İçerik eklemez: boş taslak.
        self.assertEqual([t[k] for k in ("notlar", "hedefler", "sorular", "kaynaklar")], [[], [], [], []])
        # Aynı kimlikle ikinci kez açmaz, var olanı ezmez.
        hata, y = self.arac("sihirbaz_taslak_ac", {"ders": "arac-taslagi", "baslik": "Başka başlık"})
        self.assertTrue(hata)
        self.assertIn("zaten var", y)
        self.assertEqual(sh.taslak_oku("arac-taslagi")["baslik"], "Akut lezyonlar")

    def test_gecersiz_kart_yarim_taslak_birakmaz(self):
        for arg in ({"ders": "arac-taslagi-2", "baslik": "X", "duzey": "Doktora"},
                    {"ders": "arac-taslagi-2", "baslik": "X", "egitmen": "nilgun"},
                    {"ders": "arac-taslagi-2", "baslik": ""},
                    {"ders": "ozel-arac", "baslik": "X"}):
            hata, _ = self.arac("sihirbaz_taslak_ac", arg)
            self.assertTrue(hata, arg)
        self.assertFalse(os.path.exists(sh.taslak_klasoru("arac-taslagi-2")))

    def test_not_dosyadan_eklenir_ve_onay_bekler(self):
        self.arac("sihirbaz_taslak_ac", {"ders": "arac-taslagi", "baslik": "Akut lezyonlar"})
        yol = os.path.join(self.gecici.name, "ders notum.md")
        with open(yol, "w", encoding="utf-8") as f:
            f.write(NOT)
        hata, y = self.arac("sihirbaz_not_ekle", {"ders": "arac-taslagi", "dosya": yol, "kademe": "acik"})
        self.assertFalse(hata, y)
        y = json.loads(y)
        self.assertEqual((y["kademe"], y["onerilen_kademe"]), ("paylasilmaz", "acik"))
        self.assertIn("onay", y["durum"])
        n = sh.taslak_oku("arac-taslagi")["notlar"][0]
        self.assertEqual((n["ekleyen"], n["onay_bekliyor"], n["kademe"], n["ad"]), ("claude", True, "paylasilmaz", "ders notum.md"))

    def test_not_yalniz_dosyadan(self):
        """Aracın metin alanı yoktur: Claude kendi yazdığı metni not olarak ekleyemez."""
        self.arac("sihirbaz_taslak_ac", {"ders": "arac-taslagi", "baslik": "Akut lezyonlar"})
        y = self.cl.cagir_bekle("tools/list")
        arac = next(a for a in y["result"]["tools"] if a["name"] == "sihirbaz_not_ekle")
        self.assertEqual(sorted(arac["inputSchema"]["properties"]), ["ders", "dosya", "kademe"])
        for arg in ({"ders": "arac-taslagi", "metin": NOT},
                    {"ders": "arac-taslagi", "dosya": os.path.join(self.gecici.name, "yok.md")},
                    {"ders": "arac-taslagi", "dosya": NOT}):
            hata, _ = self.arac("sihirbaz_not_ekle", arg)
            self.assertTrue(hata, arg)
        yol = os.path.join(self.gecici.name, "betik.py")
        with open(yol, "w", encoding="utf-8") as f:
            f.write(NOT)
        hata, y = self.arac("sihirbaz_not_ekle", {"ders": "arac-taslagi", "dosya": yol})
        self.assertTrue(hata)
        self.assertIn(".docx", y)
        self.assertEqual(sh.taslak_oku("arac-taslagi")["notlar"], [])

    def test_taslagi_olmayan_derse_not_eklenmez(self):
        yol = os.path.join(self.gecici.name, "not.md")
        with open(yol, "w", encoding="utf-8") as f:
            f.write(NOT)
        hata, y = self.arac("sihirbaz_not_ekle", {"ders": "arac-taslagi-2", "dosya": yol})
        self.assertTrue(hata)
        self.assertIn("taslağı yok", y)

    def test_araclar_taslaga_kendileri_yazmaz(self):
        """Tek yazar: iki araç da sunucunun uçlarını çağırır; araç sürecinde taslağa yazan sihirbaz çağrısı yoktur."""
        with open(os.path.join(KOK, "tools", "tahta-mcp.py"), encoding="utf-8") as f:
            kod = f.read()
        for ad in ("ar_sihirbaz_taslak_ac", "ar_sihirbaz_not_ekle"):
            govde = kod[kod.index("def %s(" % ad):]
            govde = govde[:govde.index("\ndef ", 10)] if "\ndef " in govde[10:] else govde
            self.assertIn("sihirbaz_istegi(", govde)
            for yazan in ("sihirbaz.yeni(", "sihirbaz.not_ekle(", "sihirbaz.kart_guncelle(", "taslak_yaz("):
                self.assertNotIn(yazan, govde, ad)


if __name__ == "__main__":
    unittest.main()

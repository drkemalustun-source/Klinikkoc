"""Kural tablosu (tools/kurallar.py; satırları tools/tahta-mcp.py'de KURALLAR): 4.1.3, Aşama 6.
Her kural: ne zaman bakılır (hangi araçtan önce / sonra), koşul, etki (aracı durdur | sonuca `hatirlatma` ekle).
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import importlib.util
import json
import tempfile
import unittest

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import depo_json  # noqa: E402
import kurallar  # noqa: E402
import ornek_ders  # noqa: E402

DERS = ornek_ders.DERS


def setUpModule():
    ornek_ders.kur()


def tearDownModule():
    ornek_ders.kaldir()


class AracTesti(unittest.TestCase):
    """Gerçek araç süreci modülü (tahta-mcp.py), sunucusuz: gonder ve bekleme taklit edilir, saat elle ilerletilir."""

    def setUp(self):
        self.gecici = tempfile.TemporaryDirectory()
        spec = importlib.util.spec_from_file_location("tahta_mcp_kurallar", os.path.join(KOK, "tools", "tahta-mcp.py"))
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)
        self.m.KAYIT_KOK = os.path.join(self.gecici.name, "kayitlar")
        self.m.ESKI_KAYIT_KOK = os.path.join(self.gecici.name, "eski")
        self.m._DEPO = None
        self._eski = (self.m.bilgi_bankasi.dizinle, self.m.ders_sonu.depo, self.m.ders_sonu.ayar_yolu)
        self.m.bilgi_bankasi.dizinle = lambda *a, **k: None
        self.m.ders_sonu.depo = self.m.depo
        self.ayar_dosyasi = os.path.join(self.gecici.name, "ayarlar.json")
        self.m.ders_sonu.ayar_yolu = lambda: self.ayar_dosyasi
        self.eski_ortam = os.environ.pop("KLINIK_KOC_KAYIT", None)
        self.m.OTURUM.kok = os.path.join(self.gecici.name, "oturum")
        self.gonderilen = []
        self.tahta_sonucu = {"durum": "bitti"}
        self.bekleme_sonucu = {"durum": "bitti"}
        self.soru_sonucu = {"durum": "cevaplandi", "secim": 0, "harf": "A", "metin": "A", "dogru": True}
        self.m.gonder = self.sahte_gonder
        self.m.uzun_bekle = lambda no=None, ilk=None: dict(self.bekleme_sonucu, **({"no": no} if no is not None else {}))
        self.m.sayfayi_ac = lambda adres: None
        self.m.sinav_modu = self.sahte_sinav_modu(self.m.sinav_modu)

    def sahte_sinav_modu(self, asil):
        return asil

    def sahte_gonder(self, komut, bekle=True):
        self.gonderilen.append(komut)
        if komut["tur"] == "devam":
            return {"durum": "birakildi"} if komut.get("birak") else {"durum": "devam_ediyor", "anlatim_no": self.son_no}
        if komut["tur"] == "adimlar":
            self.son_no = len(self.gonderilen)
            return dict(self.tahta_sonucu, no=len(self.gonderilen))
        if komut["tur"] == "soru":
            return dict(self.soru_sonucu, no=len(self.gonderilen))
        return {"durum": "bitti", "no": len(self.gonderilen)}

    def tearDown(self):
        self.m.bilgi_bankasi.dizinle, self.m.ders_sonu.depo, self.m.ders_sonu.ayar_yolu = self._eski
        if self.eski_ortam is not None:
            os.environ["KLINIK_KOC_KAYIT"] = self.eski_ortam
        self.gecici.cleanup()

    def arac(self, ad, **a):
        r = self.m.ISLEYICILER[ad](a)
        return json.loads(r["content"][0]["text"])

    def soru(self, **a):
        return self.arac("soru_sor", soru="Hangisi?", secenekler=["A", "B"], **a)

    def anlat(self, hedef=None, ders=DERS, komutlar=None, **a):
        if hedef:
            a["hedef"] = hedef
        return self.arac("tahta", ders=ders, adimlar=[{"komutlar": komutlar or [{"type": "title", "text": "x"}],
                                                       "anlat": "Anlatım."}], **a)

    def ayar(self, **alanlar):
        depo_json.yaz(self.ayar_dosyasi, alanlar)


class Duzenek(unittest.TestCase):
    """tools/kurallar.py: sıra, açma-kapama, hata yutma."""

    def tablo(self, ayarlar=None, **kosullar):
        k = [kurallar.Kural("dur", kurallar.ONCE, ("a",), kosullar.get("dur", lambda *x: None), kurallar.DURDUR),
             kurallar.Kural("bir", kurallar.SONRA, ("a", "b"), kosullar.get("bir", lambda *x: "Bir."), kurallar.HATIRLAT),
             kurallar.Kural("iki", kurallar.SONRA, ("a",), kosullar.get("iki", lambda *x: ["İki.", None]), kurallar.HATIRLAT)]
        return kurallar.Tablo(k, lambda anahtar, varsayilan=None: (ayarlar or {}).get(anahtar, varsayilan))

    def test_durduran_kural_sozlugu_aynen_verir(self):
        engel = {"durum": "gonderilmedi"}
        t = self.tablo(dur=lambda arac, a, s: engel)
        self.assertIs(t.once("a", {})[0], engel)
        self.assertEqual(t.once("b", {}), (None, []), "kural yalnız kendi aracında bakılır")

    def test_hatirlatmalar_tablo_sirasiyla_ve_tek_satirda(self):
        t = self.tablo()
        self.assertEqual(t.sonra("a", {}, {}), ["Bir.", "İki."])
        self.assertEqual(t.sonra("b", {}, {}), ["Bir."])
        self.assertEqual(t.sonra("c", {}, {}), [])
        self.assertEqual(kurallar.birlestir(["Bir.", "İki.", "Bir."]), "Bir. İki.")

    def test_her_kural_tek_tek_kapatilir(self):
        for deger in (False, 0, "kapali", "Hayır"):
            with self.subTest(deger=deger):
                t = self.tablo({"kural_bir": deger}, dur=lambda *x: {"durum": "gonderilmedi"})
                self.assertEqual(t.sonra("a", {}, {}), ["İki."])
                self.assertIsNotNone(t.once("a", {})[0], "öteki kurallar açık kalır")
        t = self.tablo({"kural_dur": False}, dur=lambda *x: {"durum": "gonderilmedi"})
        self.assertEqual(t.once("a", {}), (None, []))
        for deger in (True, 1, "acik", None):
            self.assertEqual(self.tablo({"kural_bir": deger}).sonra("b", {}, {}), ["Bir."], deger)

    def test_kosul_hata_verirse_kural_yok_sayilir(self):
        def bozuk(*x):
            raise RuntimeError("x")
        t = self.tablo(dur=bozuk, bir=bozuk)
        self.assertEqual(t.once("a", {}), (None, []))
        self.assertEqual(t.sonra("a", {}, {}), ["İki."])

    def test_yalniz_onceki_kural_durdurabilir(self):
        with self.assertRaises(ValueError):
            kurallar.Kural("x", kurallar.SONRA, ("a",), lambda *x: None, kurallar.DURDUR)
        with self.assertRaises(ValueError):
            kurallar.Tablo([kurallar.Kural("x", kurallar.ONCE, ("a",), lambda *x: None, kurallar.DURDUR)] * 2)


class OnceAnlatTabloda(AracTesti):
    """"Önce anlat" tablonun ilk satırıdır; davranışı aynıdır (asıl testler: test_once_anlat.py, değişmedi)."""

    def test_ilk_satir_ve_tek_durduran(self):
        ilk = self.m.KURALLAR.kurallar[0]
        self.assertEqual((ilk.ad, ilk.an, ilk.araclar, ilk.etki), ("once_anlat", "once", ("soru_sor",), "durdur"))
        self.assertEqual([k.ad for k in self.m.KURALLAR.kurallar if k.etki == "durdur"], ["once_anlat"],
                         "ilk sürümde yalnız 'önce anlat' durdurur")

    def test_sonuc_eskisiyle_ayni(self):
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        r = self.soru(hedef="H1.a")
        self.assertEqual(r, self.m.once_anlat_denetle({"hedef": "H1.a"}), "durduran sözlük olduğu gibi döner")
        self.assertEqual(sorted(r), ["durum", "hedef", "neden", "not"])
        self.assertEqual((r["durum"], r["neden"], r["hedef"]), ("gonderilmedi", "once_anlat", ["H1.a"]))
        self.assertEqual([k for k in self.gonderilen if k["tur"] == "soru"], [])

    def test_ayardan_kapatilir(self):
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        self.ayar(kural_once_anlat=False)
        self.assertNotEqual(self.soru(hedef="H1.a").get("durum"), "gonderilmedi")
        self.assertEqual(self.gonderilen[-1]["tur"], "soru")
        self.ayar(kural_once_anlat=True)
        self.assertEqual(self.soru(hedef="H1.b")["durum"], "gonderilmedi")

    def test_kuralsiz_aracin_sonucu_degismez(self):
        self.assertIs(self.m.ISLEYICILER["dersler"], self.m.ar_dersler, "tabloda satırı olmayan araç sarılmaz")


if __name__ == "__main__":
    unittest.main()

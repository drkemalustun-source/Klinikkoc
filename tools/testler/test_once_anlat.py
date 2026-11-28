""""Önce anlat" denetimi (Kemal'in kararı, 28 Kasım 2026; Buse'nin raporu): önce-anlat kipinde, bu oturumda
anlatılmamış ve daha önce hiç çalışılmamış bir hedefin sorusu tahtaya gönderilmez.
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

import ornek_ders  # noqa: E402

DERS = ornek_ders.DERS


def setUpModule():
    ornek_ders.kur()


def tearDownModule():
    ornek_ders.kaldir()


class OnceAnlat(unittest.TestCase):
    def setUp(self):
        self.gecici = tempfile.TemporaryDirectory()
        spec = importlib.util.spec_from_file_location("tahta_mcp_once_anlat", os.path.join(KOK, "tools", "tahta-mcp.py"))
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)
        self.m.KAYIT_KOK = os.path.join(self.gecici.name, "kayitlar")
        self.m.ESKI_KAYIT_KOK = os.path.join(self.gecici.name, "eski")
        self.m._DEPO = None
        self._eski = (self.m.bilgi_bankasi.dizinle, self.m.ders_sonu.depo)
        self.m.bilgi_bankasi.dizinle = lambda *a, **k: None
        self.m.ders_sonu.depo = self.m.depo
        self.eski_ortam = os.environ.pop("KLINIK_KOC_KAYIT", None)
        self.m.OTURUM.kok = os.path.join(self.gecici.name, "oturum")  # her test kendi oturum klasöründe
        self.gonderilen = []
        self.tahta_sonucu = {"durum": "bitti"}   # tahta/soru komutunun ilk sonucu
        self.bekleme_sonucu = {"durum": "bitti"}  # bekle(no), tahta_durumu(no), anlatima_devam'ın gördüğü sonuç
        self.m.gonder = self.sahte_gonder
        self.m.uzun_bekle = lambda no=None, ilk=None: dict(self.bekleme_sonucu, no=no)

    def sahte_gonder(self, komut, bekle=True):
        self.gonderilen.append(komut)
        if komut["tur"] == "devam":
            if komut.get("birak"):
                return {"durum": "birakildi"}
            return {"durum": "devam_ediyor", "anlatim_no": self.son_anlatim_no}
        if komut["tur"] == "adimlar":
            self.son_anlatim_no = len(self.gonderilen)
            return dict(self.tahta_sonucu, no=len(self.gonderilen))
        return {"durum": "bitti", "no": len(self.gonderilen)}

    def tearDown(self):
        self.m.bilgi_bankasi.dizinle, self.m.ders_sonu.depo = self._eski
        if self.eski_ortam is not None:
            os.environ["KLINIK_KOC_KAYIT"] = self.eski_ortam
        self.gecici.cleanup()

    def arac(self, ad, **a):
        r = self.m.ISLEYICILER[ad](a)
        return json.loads(r["content"][0]["text"])

    def soru(self, **a):
        return self.arac("soru_sor", soru="Hangisi?", secenekler=["A", "B"], **a)

    def test_vaka_sorulari_muaf(self):
        """Kemal, 29 Kasım: vaka çalışması uygulamadır; vaka kartı açılan derste karar soruları engellenmez."""
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        self.assertEqual(self.soru(hedef="H1.a")["durum"], "gonderilmedi")
        # Etiketinde "vaka" geçen soru (ör. "Vaka · 2/5") muaf.
        self.assertNotEqual(self.soru(hedef="H1.a", etiket="Vaka · 1/3").get("durum"), "gonderilmedi")
        # Vaka kartı açıldıktan sonra etiketsiz soru da muaf.
        import vaka_denetle
        eski = (self.m.vaka_yolu, vaka_denetle.denetle)
        yol = os.path.join(self.gecici.name, "vaka.json")
        with open(yol, "w", encoding="utf-8") as f:
            f.write("{}")
        try:
            self.m.vaka_yolu = lambda ders, vaka: yol
            vaka_denetle.denetle = lambda y: ([], [], {"kimlik": "v1"})
            self.arac("vaka_oku", ders=DERS, vaka="v1")
        finally:
            self.m.vaka_yolu, vaka_denetle.denetle = eski
        self.assertNotEqual(self.soru(hedef="H1.a").get("durum"), "gonderilmedi")
        # Vakadan derse dönülünce (hedefli anlatım) muafiyet biter: anlatılmamış başka hedef yine engellenir.
        self.tahta_sonucu = {"durum": "sürüyor"}
        self.arac("tahta", ders=DERS, hedef="H1.a", adimlar=[{"komutlar": [{"type": "title", "text": "x"}]}])
        self.assertEqual(self.soru(hedef="H1.b").get("durum"), "gonderilmedi")

    def test_anlatilmamis_hedefin_sorusu_gitmez(self):
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        r = self.soru(hedef="H1.a")
        self.assertEqual(r["durum"], "gonderilmedi")
        self.assertEqual(r["hedef"], ["H1.a"])
        self.assertEqual([k for k in self.gonderilen if k["tur"] == "soru"], [])

    def test_anlatilinca_gider(self):
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        self.arac("tahta", adimlar=[{"komutlar": [{"type": "title", "text": "H1.a"}], "anlat": "Anlatım."}],
                  hedef="H1.a", ders=DERS)
        r = self.soru(hedef="H1.a")
        self.assertNotEqual(r.get("durum"), "gonderilmedi")
        self.assertEqual(self.gonderilen[-1]["tur"], "soru")
        self.assertEqual(self.soru(hedef="H1.b")["durum"], "gonderilmedi", "başka hedef hâlâ anlatılmadı")

    def test_daha_once_calisilan_hedef_tekrar_sorulabilir(self):
        self.arac("kayit_yaz", ogrenci="Buse", ders=DERS,
                  hedefler=[{"id": "H2.a", "duzey": "anla", "yardim": "yardimsiz", "dogru": True}])
        self.assertNotEqual(self.soru(hedef="H2.a").get("durum"), "gonderilmedi")

    def test_once_yanitla_kipinde_ve_on_testte_engel_yok(self):
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        self.assertNotEqual(self.soru(hedef="H1.a", etiket="Ön test · 1/12").get("durum"), "gonderilmedi")
        self.arac("kayit_yaz", ogrenci="Buse", ders=DERS, mod="once_yanitla")
        self.assertNotEqual(self.soru(hedef="H1.a").get("durum"), "gonderilmedi")

    # ---- B3 (Fable incelemesi): denetimin üç açığı ----
    def anlat(self, hedef="H1.a", **sonuc):
        self.tahta_sonucu = sonuc or {"durum": "bitti"}
        return self.arac("tahta", adimlar=[{"komutlar": [{"type": "title", "text": hedef}], "anlat": "Anlatım."}],
                         hedef=hedef, ders=DERS)

    def engellendi(self, hedef="H1.a"):
        return self.soru(hedef=hedef).get("durum") == "gonderilmedi"

    def test_egitmen_hazirla_oturumu_acar(self):
        # Açık 1: denetim ilk kayit_oku / kayit_yaz'a kadar sessizce devre dışıydı.
        r = self.arac("egitmen_hazirla", ders=DERS, ogrenci="Buse", ayirt="123")
        self.assertTrue(r["ogrenci"]["kimlik"])
        self.assertTrue(self.engellendi(), "egitmen_hazirla'dan sonraki ilk soru da denetlenir")
        self.anlat()
        self.assertFalse(self.engellendi())

    def test_bitmemis_anlatim_anlatilmis_sayilmaz(self):
        # Açık 2: "sürüyor", "iptal", "durduruldu", "duraklatildi" sonuçlarında da hedef işaretleniyordu.
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        for sonuc in ({"durum": "sürüyor"}, {"durum": "duraklatildi"}, {"durum": "iptal"}, {"durum": "durduruldu"},
                      {"durum": "hata", "hata": "x"}, {"durum": "iptal_edildi"}, {"durum": "kullanici_konustu"},
                      {"durum": "kullanici_konustu", "gonderilmedi": True}, {"durum": "bağlı değil"}):
            self.anlat(**sonuc)
            self.assertTrue(self.engellendi(), "anlatılmış sayılmamalı: %s" % sonuc)

    def test_suren_anlatim_bitisi_gorulunce_isaretlenir(self):
        for arac in ("bekle", "tahta_durumu"):
            with self.subTest(arac=arac):
                self.m.OTURUM = self.m.oturum_.Oturum(os.path.join(self.gecici.name, "oturum-" + arac))
                self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
                no = self.anlat(durum="sürüyor")["no"]
                self.bekleme_sonucu = {"durum": "sürüyor"}
                self.arac(arac, no=no)
                self.assertTrue(self.engellendi(), "hâlâ sürüyor")
                self.bekleme_sonucu = {"durum": "bitti"}
                self.arac(arac, no=no)
                self.assertFalse(self.engellendi(), "bitişi görülen anlatımın hedefi anlatılmıştır")

    def test_suren_anlatim_iptalle_biterse_isaretlenmez(self):
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        no = self.anlat(durum="sürüyor")["no"]
        self.bekleme_sonucu = {"durum": "durduruldu"}
        self.arac("bekle", no=no)
        self.bekleme_sonucu = {"durum": "bitti"}  # aynı numara sonradan "bitti" görünse de iz silinmiştir
        self.arac("bekle", no=no)
        self.assertTrue(self.engellendi())

    def test_araya_girilen_anlatim_devamla_bitince_isaretlenir(self):
        # Açık 3: öğrenci araya girince hedef hiç işaretlenmiyor, ardından gelen soru haksız yere duruyordu.
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        self.anlat(durum="kullanici_konustu", duraklatildi=True)
        self.assertTrue(self.engellendi(), "anlatım yarıda")
        r = self.arac("anlatima_devam")
        self.assertEqual((r["durum"], r["devam"]), ("bitti", "devam_ediyor"))
        self.assertFalse(self.engellendi(), "devamla biten anlatımın hedefi anlatılmıştır")

    def test_birakilan_ve_durdurulan_anlatim_isaretlenmez(self):
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        no = self.anlat(durum="kullanici_konustu")["no"]
        self.arac("anlatima_devam", birak=True)
        self.arac("bekle", no=no)
        self.assertTrue(self.engellendi(), "bırakılan anlatım")
        no = self.anlat(durum="sürüyor")["no"]
        self.arac("durdur")
        self.arac("bekle", no=no)
        self.assertTrue(self.engellendi(), "durdurulan anlatım")

    def test_oturum_diskte_durur_ve_suresi_dolunca_biter(self):
        r = self.arac("egitmen_hazirla", ders=DERS, ogrenci="Buse", ayirt="123")
        kimlik = r["ogrenci"]["kimlik"]
        self.anlat()
        yol = os.path.join(self.gecici.name, "oturum", kimlik, DERS + ".json")
        with open(yol, encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual((d["ogrenci"], d["ders"], d["anlatilan"]), (kimlik, DERS, ["H1.a"]))
        self.assertNotIn(os.path.join(self.gecici.name, "kayitlar"), yol, "oturum dosyası kayıt klasörüne girmez")
        # Claude yeniden açıldı: araç süreci baştan başlar, oturum diskten sürer.
        self.m.OTURUM = self.m.oturum_.Oturum(os.path.join(self.gecici.name, "oturum"))
        self.arac("egitmen_hazirla", ders=DERS, ogrenci_kimligi=kimlik, yalniz_ogrenci=True)
        self.assertFalse(self.engellendi("H1.a"))
        self.assertTrue(self.engellendi("H1.b"))
        # Başka öğrenci aynı dersi açarsa onun oturumu boştur.
        self.m.OTURUM = self.m.oturum_.Oturum(os.path.join(self.gecici.name, "oturum"))
        self.arac("egitmen_hazirla", ders=DERS, ogrenci="Ada", ayirt="456")
        self.assertTrue(self.engellendi("H1.a"))
        # Süresi dolan oturum yeniden başlar.
        d["son_etkinlik_t"] -= self.m.oturum_.OMUR_SN + 60
        with open(yol, "w", encoding="utf-8") as f:
            json.dump(d, f)
        self.m.OTURUM = self.m.oturum_.Oturum(os.path.join(self.gecici.name, "oturum"))
        self.arac("egitmen_hazirla", ders=DERS, ogrenci_kimligi=kimlik, yalniz_ogrenci=True)
        self.assertTrue(self.engellendi("H1.a"))

    def test_hedef_verilmezse_engellemez(self):
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        self.assertNotEqual(self.soru().get("durum"), "gonderilmedi")


if __name__ == "__main__":
    unittest.main()

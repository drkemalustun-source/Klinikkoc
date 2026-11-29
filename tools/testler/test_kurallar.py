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
import oturum  # noqa: E402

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
        self.simdi = 1000000.0   # etkin süre ve hatırlatmalar bu saate bakar; testler elle ilerletir
        self.etkin = True        # tahta bağlı ve mola yok
        self.m.OTURUM.saat = lambda: self.simdi
        self.m.tahta_etkin_mi = lambda: self.etkin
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

    def gecsin(self, dakika, etkin=None):
        """Saat ilerler; her dakikada bir araç çağrısı olmuş gibi örnek alınır (etkin: o süredeki tahta durumu)."""
        if etkin is not None:
            self.etkin = etkin
        self.m.etkin_ornekle()
        for _ in range(int(dakika)):
            self.simdi += 60
            self.m.etkin_ornekle()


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


class EtkinSure(unittest.TestCase):
    """Etkin süre = tahta sayfasının bağlı olduğu ve mola verilmediği süre (tools/oturum.py)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = self.yeni()
        self.o.ac(ogrenci="Buse", ders="akut", kimlik="buse-123")

    def yeni(self):
        o = oturum.Oturum(self.tmp.name)
        o.saat = lambda: self.t
        self.t = 5000.0
        return o

    def tearDown(self):
        self.tmp.cleanup()

    def ornek(self, sn, etkin):
        self.t += sn
        self.o.ornek(etkin)

    def test_iki_etkin_ornek_arasi_sayilir(self):
        self.o.ornek(True)
        self.assertEqual(self.o.etkin_sure(), 0)
        self.ornek(40, True)
        self.ornek(20, True)
        self.assertEqual(self.o.etkin_sure(), 60)

    def test_mola_ve_kopukluk_sayilmaz(self):
        self.o.ornek(True)
        self.ornek(60, True)        # 60 sn etkin
        self.ornek(30, False)       # bu aralığın sonunda mola (ya da sayfa kapalı): sayılmaz
        self.ornek(600, False)      # mola sürüyor
        self.ornek(10, True)        # moladan dönüş: önceki örnek etkin değildi, sayılmaz
        self.ornek(45, True)        # 45 sn etkin
        self.assertEqual(self.o.etkin_sure(), 105)

    def test_tek_araliktan_en_cok_sinir_kadar_sayilir(self):
        self.o.ornek(True)
        self.ornek(3 * 3600, True)  # öğrenci mola düğmesine basmadan gitti, üç saat araç çağrılmadı
        self.assertEqual(self.o.etkin_sure(), oturum.ARALIK_SINIRI_SN)

    def test_oturum_acik_degilse_olculmez(self):
        o = oturum.Oturum(self.tmp.name)
        o.ornek(True)
        o.ornek(True)
        self.assertEqual(o.etkin_sure(), 0)

    def test_diskte_durur_ve_yeniden_acilinca_surer(self):
        self.o.ornek(True)
        self.ornek(200, True)
        self.ornek(100, True)
        with open(os.path.join(self.tmp.name, "buse-123", "akut.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["etkin_sn"], 300)
        t = self.t
        self.o = self.yeni()        # Claude yeniden açıldı: araç süreci yeni
        self.t = t + 5000           # kapalı kaldığı süre sayılmaz
        self.o.ac(ogrenci="Buse", ders="akut", kimlik="buse-123")
        self.o.ornek(True)
        self.assertEqual(self.o.etkin_sure(), 300)
        self.ornek(30, True)
        self.assertEqual(self.o.etkin_sure(), 330)

    def test_ogrenci_bilinmeden_bellekte_olculur(self):
        o = self.yeni()
        o.ac(ders="akut")
        o.ornek(True)
        self.t += 50
        o.ornek(True)
        self.assertEqual(o.etkin_sure(), 50)
        self.assertEqual(os.listdir(self.tmp.name), ["buse-123"], "öğrenci bilinmeden diske yazılmaz")

    def test_suresi_dolan_oturumda_sifirdan_baslar(self):
        self.o.ornek(True)
        self.ornek(120, True)
        yol = os.path.join(self.tmp.name, "buse-123", "akut.json")
        d = depo_json.oku(yol)
        d["son_etkinlik_t"] -= oturum.OMUR_SN + 5
        depo_json.yaz(yol, d)
        self.o.ac(ogrenci="Buse", ders="akut", kimlik="buse-123")  # yeni oturum
        self.o.ornek(True)
        self.assertEqual(self.o.etkin_sure(), 0)


class EtkinSureAracta(AracTesti):
    def test_sunucunun_iki_bilgisi_birlikte_aranir(self):
        # setUp tahta_etkin_mi'yi taklit etti; asıl işlev için modül yeniden yüklenir.
        spec = importlib.util.spec_from_file_location("tahta_mcp_etkin", os.path.join(KOK, "tools", "tahta-mcp.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        istekler = []
        for durum, beklenen in (({"bagli": True, "sayfa": {"mola": False}}, True),
                                ({"bagli": True, "sayfa": {"mola": True}}, False),
                                ({"bagli": False, "sayfa": {"mola": False}}, False),
                                ({"bagli": True, "sayfa": {}}, False),      # sayfa durumunu henüz bildirmedi
                                ({"bagli": True}, False), ("bozuk", False)):
            m._ham_istek = lambda yol, govde=None, zaman=60, d=durum: (istekler.append(yol), d)[1]
            self.assertEqual(m.tahta_etkin_mi(), beklenen, durum)

        def kapali(*a, **k):
            raise OSError("sunucu kapalı")
        m._ham_istek = kapali
        self.assertFalse(m.tahta_etkin_mi())
        self.assertEqual(set(istekler), {"durum"}, "yalnız okur: bekleyen sözü almayan durum isteği")

    def test_arac_cagrilari_ornek_alir_ve_mola_sayilmaz(self):
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)

        def cagir():  # gerçek yol: tools/call → isle (başta ve sonda örnek alır)
            self.m.isle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                         "params": {"name": "tahta_durumu", "arguments": {"no": 1}}})
        cagir()
        self.simdi += 100
        cagir()
        self.assertEqual(self.m.OTURUM.etkin_sure(), 100)
        self.etkin = False          # öğrenci ⚙'den mola verdi
        self.simdi += 400
        cagir()
        self.simdi += 400
        cagir()
        self.etkin = True           # döndü
        self.simdi += 5
        cagir()
        self.simdi += 20
        cagir()
        self.assertEqual(self.m.OTURUM.etkin_sure(), 120)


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


class BitisOnerisi(AracTesti):
    """Etkin süre ~20 dakikayı geçtikten sonraki ilk tahta / bekle sonucunda, oturumda bir kez."""

    METIN = ("Oturum yaklaşık 20 dakikadır sürüyor. Doğal bir durakta bir kez mola ya da bitiş öner; cevapla aynı "
             "cümlede verme. Öğrenci 'devam' derse yeniden önerme.")  # Kemal Üstün, 29 Kasım 2026: kelimesi kelimesine

    def setUp(self):
        super().setUp()
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)

    def test_yirmi_dakikadan_once_yok_sonra_bir_kez(self):
        self.gecsin(19)
        self.assertNotIn("hatirlatma", self.anlat())
        self.gecsin(1)
        r = self.anlat()
        self.assertEqual(r["hatirlatma"], self.METIN)
        self.assertEqual(r["durum"], "bitti", "sonucun geri kalanı değişmez")
        self.gecsin(30)
        self.assertNotIn("hatirlatma", self.anlat(), "oturumda bir kez")
        self.assertNotIn("hatirlatma", self.arac("bekle"))

    def test_bekle_sonucunda_da_gelir(self):
        self.gecsin(21)
        self.bekleme_sonucu = {"durum": "konustu", "metin": "Devam edelim."}
        r = self.arac("bekle")
        self.assertEqual((r["hatirlatma"], r["metin"]), (self.METIN, "Devam edelim."))

    def test_mola_suresi_sayilmaz(self):
        self.gecsin(10)
        self.gecsin(30, etkin=False)   # 30 dakika mola
        self.gecsin(9, etkin=True)
        self.assertNotIn("hatirlatma", self.anlat(), "etkin süre 19 dakika")
        self.gecsin(2)
        self.assertEqual(self.anlat()["hatirlatma"], self.METIN)

    def test_tahta_moladayken_ya_da_komut_gitmediyse_sonraya_kalir(self):
        self.gecsin(25)
        self.etkin = False
        self.assertNotIn("hatirlatma", self.anlat(), "öğrenci molada: şimdi önerilmez")
        self.etkin = True
        for sonuc in ({"durum": "bağlı değil"}, {"durum": "kullanici_konustu", "gonderilmedi": True},
                      {"durum": "bekletildi", "bekletme": 4}):
            self.tahta_sonucu = sonuc
            self.assertNotIn("hatirlatma", self.anlat(), sonuc)
        self.tahta_sonucu = {"durum": "bitti"}
        self.assertEqual(self.anlat()["hatirlatma"], self.METIN, "harcanmadı: ilk gerçek sonuçta gelir")

    def test_ayardan_kapatilir_ve_onerildi_sayilmaz(self):
        self.gecsin(25)
        self.ayar(kural_bitis_onerisi=False)
        self.assertNotIn("hatirlatma", self.anlat())
        self.ayar()
        self.assertEqual(self.anlat()["hatirlatma"], self.METIN)

    def test_sinavda_ve_olcme_testinde_susar(self):
        self.gecsin(25)
        self.m.sinav_modu("Hedef 1/6")
        self.assertNotIn("hatirlatma", self.anlat())
        self.m.sinav_modu(kapat=True)
        self.m.OTURUM.sessize_al(True)   # olcme_testi böyle açar
        self.assertNotIn("hatirlatma", self.arac("bekle"))
        self.m.OTURUM.sessize_al(False)  # olcme_kaydet böyle kapatır
        self.assertEqual(self.anlat()["hatirlatma"], self.METIN)

    def test_claude_yeniden_acilinca_ikinci_kez_onerilmez(self):
        self.gecsin(25)
        self.assertIn("hatirlatma", self.anlat())
        kok = self.m.OTURUM.kok
        self.m.OTURUM = self.m.oturum_.Oturum(kok)   # araç süreci yeniden başladı
        self.m.OTURUM.saat = lambda: self.simdi
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        self.gecsin(5)
        self.assertGreaterEqual(self.m.OTURUM.etkin_sure(), 25 * 60)
        self.assertNotIn("hatirlatma", self.anlat())

    def test_once_anlat_durdurmasi_hatirlatma_tasimaz(self):
        self.gecsin(25)
        self.assertEqual(sorted(self.soru(hedef="H1.a")), ["durum", "hedef", "neden", "not"])


class KayitHatirlatmasi(AracTesti):
    """Cevaplanan üç soru kayit_yaz ile işlenmediyse üçüncü cevabın sonucunda hatırlatır."""

    METIN = "Son üç cevap kayda işlenmedi; kayit_yaz ile işle."  # Kemal Üstün, 29 Kasım 2026: kelimesi kelimesine

    def setUp(self):
        super().setUp()
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)

    def yaz(self, **a):
        return self.arac("kayit_yaz", ogrenci="Buse", ders=DERS, **a)

    def test_ucuncu_cevapta_bir_kez(self):
        self.assertNotIn("hatirlatma", self.soru())
        self.assertNotIn("hatirlatma", self.soru())
        r = self.soru()
        self.assertEqual((r["hatirlatma"], r["durum"], r["harf"]), (self.METIN, "cevaplandi", "A"))
        self.assertNotIn("hatirlatma", self.soru(), "aynı üç cevap için ikinci kez söylenmez")
        self.assertNotIn("hatirlatma", self.soru())
        self.assertEqual(self.soru()["hatirlatma"], self.METIN, "üç yeni cevap daha işlenmediyse yeniden")

    def test_kayit_yaz_sayaci_sifirlar(self):
        self.soru()
        self.soru()
        self.yaz(cevaplar=[{"soru": "s1", "dogru": True}])
        self.assertNotIn("hatirlatma", self.soru())
        self.assertNotIn("hatirlatma", self.soru())
        self.yaz(hedefler=[{"id": "H1.a", "duzey": "anla", "yardim": "yardimsiz", "dogru": True}])
        self.assertNotIn("hatirlatma", self.soru())
        self.soru()
        self.yaz(mola="H1.b'de kaldık")   # cevap işlemeyen kayit_yaz sayacı sıfırlamaz
        self.assertEqual(self.soru()["hatirlatma"], self.METIN)

    def test_cevaplanmayan_soru_sayilmaz(self):
        for sonuc in ({"durum": "kullanici_konustu"}, {"durum": "sürüyor"}, {"durum": "iptal"}, {"durum": "bağlı değil"}):
            self.soru_sonucu = sonuc
            for _ in range(4):
                self.assertNotIn("hatirlatma", self.soru(), sonuc)
        self.assertEqual(self.m.OTURUM.kayitsiz_cevap(*self.m._oturum_anahtari()), 0)

    def test_cevap_bekle_ile_gorulunce_de_sayilir_ve_bir_kez(self):
        self.soru()
        self.soru()
        self.soru_sonucu = {"durum": "sürüyor"}
        no = self.soru()["no"]
        self.bekleme_sonucu = {"durum": "cevaplandi", "secim": 1, "harf": "B"}
        self.assertEqual(self.arac("bekle", no=no)["hatirlatma"], self.METIN)
        self.assertNotIn("hatirlatma", self.arac("tahta_durumu", no=no), "aynı soru iki kez sayılmaz")
        self.assertEqual(self.m.OTURUM.kayitsiz_cevap(*self.m._oturum_anahtari()), 0)

    def test_olcme_testi_ve_sinav_sorulari_sayilmaz(self):
        for _ in range(4):
            self.assertNotIn("hatirlatma", self.soru(etiket="Ön test · 1/12"))
        self.m.sinav_modu("Hedef 1/6")
        for _ in range(4):
            self.assertNotIn("hatirlatma", self.soru())
        self.m.sinav_modu(kapat=True)
        self.assertEqual(self.m.OTURUM.kayitsiz_cevap(*self.m._oturum_anahtari()), 0)
        # Ölçme sorusu 'sürüyor' dönüp cevabı sonradan bekle(no) ile görülse de sayılmaz.
        self.soru_sonucu = {"durum": "sürüyor"}
        no = self.soru(etiket="Son test · 2/12")["no"]
        self.bekleme_sonucu = {"durum": "cevaplandi", "secim": 0}
        self.arac("bekle", no=no)
        self.assertEqual(self.m.OTURUM.kayitsiz_cevap(*self.m._oturum_anahtari()), 0)

    def test_vaka_sorulari_sayilir(self):
        # TALIMAT: "Her cevaplanan soruyu ve vaka adımını kayit_yaz'ın cevaplar alanına işle".
        self.m.OTURUM.vaka_dersleri.add(DERS)
        self.soru(etiket="Vaka · 1/5")
        self.soru(etiket="Vaka · 2/5")
        self.assertEqual(self.soru(etiket="Vaka · 3/5")["hatirlatma"], self.METIN)

    def test_ayardan_kapatilir(self):
        self.ayar(kural_kayit=False)
        for _ in range(5):
            self.assertNotIn("hatirlatma", self.soru())

    def test_iki_hatirlatma_ayni_sonuca_tek_satirda_duser(self):
        self.gecsin(25)
        self.soru()
        self.soru()
        self.soru_sonucu = {"durum": "sürüyor"}
        no = self.soru()["no"]
        self.bekleme_sonucu = {"durum": "cevaplandi", "secim": 0}
        r = self.arac("bekle", no=no)
        self.assertEqual(r["hatirlatma"], self.METIN + " " + BitisOnerisi.METIN)
        self.assertNotIn("\n", r["hatirlatma"])


if __name__ == "__main__":
    unittest.main()

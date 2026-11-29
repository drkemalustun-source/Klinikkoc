"""Makale şekilleri (4.1.3, Aşama 6; Fable incelemesi 4c): şeklin hedefe bağlanması, hatırlatma (sayfa okununca ya da
hedef anlatılınca, şekil başına bir kez), "gösterildi" bilgisi, kayıt alanı ve raporda gösterilmeyen şekiller.
Şeklin kendisi hiçbir pakete girmez; burada da gerçek makale ya da şekil yoktur (kurgusal ad ve yer).
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import json
import shutil
import unittest

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import depo_json  # noqa: E402
import ders_modeli  # noqa: E402
import makale_bulucu as mb  # noqa: E402
import ornek_ders  # noqa: E402
import test_kurallar  # noqa: E402

DERS = "test-sekilli-ders"
KLASOR = os.path.join(KOK, "lessons", DERS)
MAKALE = "ramanauskaite-2026"   # örnek dersin kaynağının kimliği
SERBEST = {"type": "draw", "title": "Akış", "shapes": [{"kind": "text", "x": 10, "y": 10, "text": "Şematik"}]}
GORSELLER = {
    "sekil1": {"src": "gorseller/sekil1.png", "baslik": "Şekil 1", "aciklama": "Karar akışı",
               "makaleden": {"kaynak": MAKALE, "sayfa": 3, "bolge": [0.1, 0.1, 0.9, 0.5]}, "hedef": "H1.a"},
    "sekil2": {"src": "gorseller/sekil2.png", "baslik": "Şekil 2", "makaleden": {"kaynak": MAKALE, "sayfa": 3}},
    "kusbakisi": {"src": "gorseller/kusbakisi.png", "baslik": "Genel görünüm",
                  "makaleden": {"kaynak": MAKALE, "sayfa": 5}, "hedef": "H1.b"},
    "fig-4": {"src": "gorseller/fig-4.png", "makaleden": {"kaynak": MAKALE, "sayfa": 7}, "hedef": "H2.a"},
}
CIZIMLER = [
    {"id": "C2", "baslik": "Akış", "tur": "serbest", "komut": SERBEST, "hedef": "H1.a"},
    {"id": "C1", "baslik": "Sağlıklı implant", "sablon": "implant", "varyant": "saglikli", "hedef": "H1.a"},
    {"id": "C3", "baslik": "Hedefsiz", "sablon": "dis"},
]


def setUpModule():
    ornek_ders.kur()
    shutil.rmtree(KLASOR, ignore_errors=True)
    shutil.copytree(ornek_ders.KAYNAK, KLASOR)
    yol = os.path.join(KLASOR, "egitmen.json")
    eg = depo_json.oku(yol)
    eg["gorseller"], eg["cizimler"] = GORSELLER, CIZIMLER
    depo_json.yaz(yol, eg)
    mm = os.path.join(KLASOR, "makale-metin", MAKALE)
    os.makedirs(mm)
    depo_json.yaz(os.path.join(mm, "bilgi.json"), {"id": MAKALE, "kisa": "Örnek 2026"})
    for n in (3, 4, 5, 7):
        with open(os.path.join(mm, "sayfa-%02d.txt" % n), "w", encoding="utf-8") as f:
            f.write("Test için yazılmış kurgusal sayfa metni %d." % n)


def tearDownModule():
    shutil.rmtree(KLASOR, ignore_errors=True)
    ornek_ders.kaldir()


def cumle(yer, no, ad):
    # Kemal Üstün, 29 Kasım 2026: kelimesi kelimesine; yalnız yer ("sayfada" / "hedefte"), N ve görsel adı doldurulur.
    ek = {"1": "i", "2": "si", "3": "ü", "4": "ü", "5": "i", "6": "sı", "7": "si", "8": "i", "9": "u"}.get(str(no), "si")
    return "Bu %s makalenin Şekil %s'%s var (görsel: %s). Bu bölümü anlatırken göster." % (yer, no, ek, ad)


class SekilTesti(test_kurallar.AracTesti):
    def setUp(self):
        super().setUp()
        self.addCleanup(mb.durum_yaz, DERS, {})
        mb.durum_yaz(DERS, {})
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)

    def anahtar(self):
        return self.m._oturum_anahtari()

    def goster(self, ad, **a):
        return self.anlat(ders=DERS, komutlar=[{"type": "image", "asset": ad}], **a)

    def kayit(self):
        return self.m.kayit_temiz(self.m.kayit_yukle("Buse", DERS))


class SekilNumarasi(SekilTesti):
    def test_yalniz_sekil_kalibindan(self):
        for ad, baslik, beklenen in (("sekil1", "Şekil 1", "1"), ("x", "Şekil 12. Karar akışı", "12"), ("x", "Figure 3", "3"),
                                     ("x", "Fig. 2b", "2b"), ("sekil-7", None, "7"), ("fig_4", "Genel görünüm", "4"),
                                     ("su2010-s3", None, None), ("kontur", "Kritik kontur", None), ("config3", None, None),
                                     ("sekil", "Şekil", None)):
            self.assertEqual(self.m.sekil_no(ad, baslik), beklenen, (ad, baslik))

    def test_dersin_sekilleri(self):
        s = self.m.ders_sekilleri(DERS)
        self.assertEqual(sorted(s), ["fig-4", "kusbakisi", "sekil1", "sekil2"])
        self.assertEqual(s["sekil1"], {"baslik": "Şekil 1", "no": "1", "hedef": "H1.a", "kaynak": MAKALE, "sayfa": 3})
        self.assertEqual((s["kusbakisi"]["no"], s["fig-4"]["no"], s["sekil2"]["hedef"]), (None, "4", None))
        self.assertEqual(self.m.ders_sekilleri(ornek_ders.DERS), {}, "şekli olmayan ders")
        self.assertEqual(self.m.ders_sekilleri("olmayan-ders"), {})


class SayfaOkununca(SekilTesti):
    """Yol 1: eğitmen makalenin PDF sayfasını okudu (ders_oku(makale, sayfa)) ve o sayfada şekil var."""

    def oku(self, sayfa, **a):
        return self.arac("ders_oku", ders=DERS, makale=MAKALE, sayfa=sayfa, **a)

    def test_sayfadaki_sekiller_bir_kez(self):
        r = self.oku(3)
        self.assertEqual(r["hatirlatma"], cumle("sayfada", "1", "sekil1") + " " + cumle("sayfada", "2", "sekil2"))
        self.assertIn("kurgusal sayfa metni 3", r["metin"], "sonucun geri kalanı değişmez")
        self.assertNotIn("hatirlatma", self.oku(3), "aynı şekil için oturumda bir kez")
        self.assertNotIn("hatirlatma", self.oku(4), "şekli olmayan sayfa")
        self.assertEqual(self.oku(7)["hatirlatma"], cumle("sayfada", "4", "fig-4"))

    def test_metni_olmayan_sayfada_da(self):
        os.rename(os.path.join(KLASOR, "makale-metin", MAKALE, "sayfa-07.txt"), os.path.join(KLASOR, "x.txt"))
        try:
            r = self.oku(7)   # şekil sayfası çoğu zaman resimdir, metni çıkmaz
        finally:
            os.rename(os.path.join(KLASOR, "x.txt"), os.path.join(KLASOR, "makale-metin", MAKALE, "sayfa-07.txt"))
        self.assertEqual((r["durum"], r["hatirlatma"]), ("okunamadı", cumle("sayfada", "4", "fig-4")))

    def test_numarasi_bilinmeyen_sekil_hatirlatilmaz(self):
        self.assertNotIn("hatirlatma", self.oku(5), "'Genel görünüm' başlıklı şeklin numarası yok: cümle kurulamaz")

    def test_pdf_kopyasi_baska_sayfadan_basliyorsa(self):
        mb.durum_yaz(DERS, {"kaynaklar": {MAKALE: {"sayfa_kaymasi": 1}}})   # bu kopyada dersin 3. sayfası 4. sayfa
        self.assertNotIn("hatirlatma", self.oku(3))
        self.assertIn("sekil1", self.oku(4)["hatirlatma"])

    def test_not_bolumu_sayfasi_pdf_sayfasi_sayilmaz(self):
        # Kaynağın paketteki sayfası (not bölümü sırası; hedeflerin `sayfalar` alanı bunu gösterir) PDF sayfası değildir.
        r = self.arac("ders_oku", ders=DERS, sayfa=3)
        self.assertNotIn("makale", r)
        self.assertNotIn("hatirlatma", r)
        self.assertNotIn("hatirlatma", self.arac("ders_oku", ders=DERS))
        self.assertIn("hatirlatma", self.oku(3), "harcanmadı")

    def test_gosterilen_sekil_hatirlatilmaz(self):
        self.goster("sekil1")
        self.assertEqual(self.oku(3)["hatirlatma"], cumle("sayfada", "2", "sekil2"))

    def test_baska_dersin_sayfasinda_ve_oturum_yokken_yok(self):
        self.arac("kayit_oku", ogrenci="Buse", ders=ornek_ders.DERS)   # açık oturum başka derste
        self.assertNotIn("hatirlatma", self.oku(3))
        self.m.OTURUM = self.m.oturum_.Oturum(self.m.OTURUM.kok)        # hiç oturum yok
        self.assertNotIn("hatirlatma", self.oku(3))

    def test_ayardan_kapatilir_sinavda_susar(self):
        self.ayar(kural_makale_sekli=False)
        self.assertNotIn("hatirlatma", self.oku(3))
        self.ayar()
        self.m.OTURUM.sessize_al(True)
        self.assertNotIn("hatirlatma", self.oku(3))
        self.m.OTURUM.sessize_al(False)
        self.assertIn("hatirlatma", self.oku(3))


class HedefAnlatilinca(SekilTesti):
    """Yol 2: eğitmen bir hedefi anlatıyor (tahta(hedef)) ve o hedefe bağlı şekil var."""

    def test_hedefin_sekli_bir_kez(self):
        self.assertNotIn("hatirlatma", self.anlat(ders=DERS), "hedefsiz anlatım")
        self.assertNotIn("hatirlatma", self.anlat("H3.a", ders=DERS), "şekli olmayan hedef")
        r = self.anlat("H1.a", ders=DERS)
        self.assertEqual(r["hatirlatma"], cumle("hedefte", "1", "sekil1"))
        self.assertNotIn("hatirlatma", self.anlat("H1.a", ders=DERS), "bir kez")
        self.assertEqual(self.anlat("H3.a, H2.a", ders=DERS)["hatirlatma"], cumle("hedefte", "4", "fig-4"))

    def test_sayfada_hatirlatilan_hedefte_yeniden_hatirlatilmaz(self):
        self.arac("ders_oku", ders=DERS, makale=MAKALE, sayfa=3)
        self.assertNotIn("hatirlatma", self.anlat("H1.a", ders=DERS))

    def test_ayni_cagri_sekli_gosteriyorsa_ya_da_gosterildiyse_yok(self):
        self.assertNotIn("hatirlatma", self.goster("sekil1", hedef="H1.a"))
        self.assertNotIn("hatirlatma", self.anlat("H1.a", ders=DERS))
        self.assertEqual(self.m.OTURUM.hatirlatilanlar(*self.anahtar()), [], "hatırlatma hiç yapılmadı")

    def test_gosterimi_bitmeyen_sekil_sonra_hatirlatilir(self):
        self.tahta_sonucu = {"durum": "iptal"}
        self.assertNotIn("hatirlatma", self.goster("sekil1", hedef="H1.a"), "bu çağrı gösteriyordu")
        self.tahta_sonucu = {"durum": "bitti"}
        self.assertEqual(self.anlat("H1.a", ders=DERS)["hatirlatma"], cumle("hedefte", "1", "sekil1"))

    def test_komut_gitmediyse_sonraya_kalir(self):
        for sonuc in ({"durum": "kullanici_konustu", "gonderilmedi": True}, {"durum": "bekletildi", "bekletme": 2},
                      {"durum": "bağlı değil"}):
            self.tahta_sonucu = sonuc
            self.assertNotIn("hatirlatma", self.anlat("H1.a", ders=DERS), sonuc)
        self.tahta_sonucu = {"durum": "bitti"}
        self.assertIn("hatirlatma", self.anlat("H1.a", ders=DERS))

    def test_numarasiz_sekil_ve_kapali_kural(self):
        self.assertNotIn("hatirlatma", self.anlat("H1.b", ders=DERS))
        self.ayar(kural_makale_sekli=False)
        self.assertNotIn("hatirlatma", self.anlat("H1.a", ders=DERS))

    def test_claude_yeniden_acilinca_ikinci_kez_hatirlatilmaz(self):
        self.assertIn("hatirlatma", self.anlat("H1.a", ders=DERS))
        self.m.OTURUM = self.m.oturum_.Oturum(self.m.OTURUM.kok)
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        self.assertNotIn("hatirlatma", self.anlat("H1.a", ders=DERS))


class Gosterildi(SekilTesti):
    """Şekli gösteren image komutunun anlatımı tahtada BİTİNCE oturuma işlenir."""

    def gosterilen(self):
        return self.m.OTURUM.gosterilenler(*self.anahtar())

    def test_komutlardaki_gorseller(self):
        adimlar = [{"komutlar": [{"type": "title", "text": "x"}, {"type": "image", "asset": "sekil1"}]},
                   {"komutlar": [{"type": "compare", "columns": [{"asset": "sekil2"}, {"text": "y"}, {"asset": "sekil1"}]}]},
                   {"anlat": "yalnız anlatım"}, "bozuk", {"komutlar": [{"type": "image"}, None]}]
        self.assertEqual(self.m.gosterilen_gorseller(adimlar), ["sekil1", "sekil2"])
        self.assertEqual(self.m.gosterilen_gorseller(None), [])

    def test_biten_gosterim_islenir_bitmeyen_islenmez(self):
        for sonuc in ({"durum": "iptal"}, {"durum": "durduruldu"}, {"durum": "hata"}, {"durum": "bağlı değil"},
                      {"durum": "kullanici_konustu", "gonderilmedi": True}):
            self.tahta_sonucu = sonuc
            self.goster("sekil1")
            self.assertEqual(self.gosterilen(), [], sonuc)
        self.tahta_sonucu = {"durum": "bitti"}
        self.goster("sekil1")
        self.goster("sekil2")
        self.goster("sekil1")
        self.assertEqual(self.gosterilen(), ["sekil1", "sekil2"])

    def test_suren_gosterim_bitisi_gorulunce_islenir(self):
        self.tahta_sonucu = {"durum": "sürüyor"}
        no = self.goster("sekil1")["no"]
        self.assertEqual(self.gosterilen(), [])
        self.bekleme_sonucu = {"durum": "bitti"}
        self.arac("bekle", no=no)
        self.assertEqual(self.gosterilen(), ["sekil1"])

    def test_beklenmeden_siraya_giren_gosterim_taranir(self):
        # bekle:false ile sıraya giren anlatımın bitişini kimse beklemez; kayıt ve hatırlatmadan önce sunucuya sorulur.
        self.tahta_sonucu = {"durum": "sürüyor"}
        no = self.goster("sekil1", bekle=False)["no"]
        sorulan = []

        def sonuclar(yol, govde=None, zaman=60):
            sorulan.append(yol)
            return {"sonuclar": {str(no): {"durum": "bitti"}}} if self.bitti else {"sonuclar": {}}
        self.m._ham_istek = sonuclar
        self.bitti = False
        self.tahta_sonucu = {"durum": "bitti"}
        self.assertIn("hatirlatma", self.anlat("H2.a", ders=DERS))   # tarama yapıldı, sekil1 henüz bitmedi
        self.assertEqual(self.gosterilen(), [])
        self.bitti = True
        self.assertNotIn("hatirlatma", self.anlat("H1.a", ders=DERS), "tarama gösterimin bittiğini gördü")
        self.assertEqual(self.gosterilen(), ["sekil1"])
        self.assertTrue(all(y.startswith("sonuclar?no=") for y in sorulan), sorulan)

    def test_bekletilen_gosterim_devamla_bitince_islenir(self):
        self.tahta_sonucu = {"durum": "bekletildi", "bekletme": 7}
        self.goster("sekil2")
        self.assertEqual(self.gosterilen(), [])
        self.m.gonder = lambda komut, bekle=True: {"durum": "devam_etti", "bekletilen": [{"bekletme": 7, "no": 41}]}
        self.bekleme_sonucu = {"durum": "bitti"}
        self.arac("anlatima_devam")
        self.assertEqual(self.gosterilen(), ["sekil2"])

    def test_durdurulan_gosterim_islenmez(self):
        self.tahta_sonucu = {"durum": "sürüyor"}
        no = self.goster("sekil1")["no"]
        self.arac("durdur")
        self.bekleme_sonucu = {"durum": "bitti"}
        self.arac("bekle", no=no)
        self.assertEqual(self.gosterilen(), [])


class KayitVeRapor(SekilTesti):
    def yaz(self, **a):
        return self.arac("kayit_yaz", ogrenci="Buse", ders=DERS, **a)

    def bitir(self):
        return self.arac("ders_bitir", ogrenci="Buse", ders=DERS, form=False)

    def rapor(self, r):
        with open(r["rapor"], encoding="utf-8") as f:
            return f.read()

    def test_kayda_ek_alan_olarak_yazilir(self):
        self.goster("sekil1")
        self.yaz(cevaplar=[{"soru": "s1", "dogru": True}])
        k = self.kayit()
        self.assertEqual(k["gosterilen_gorseller"], {"sekil1": self.m.bugun()})
        self.assertEqual(k["oturumlar"], [], "oturum özeti verilmediyse oturum satırı açılmaz")
        self.goster("sekil2")
        self.gecsin(25)
        self.anlat(ders=DERS)   # bitiş önerisi burada yapıldı
        self.yaz(oturum={"egitmen": "inci", "ozet": "İki şekil gösterildi.", "sure_dk": 25})
        k = self.kayit()
        self.assertEqual(sorted(k["gosterilen_gorseller"]), ["sekil1", "sekil2"])
        o = k["oturumlar"][-1]
        self.assertEqual(o["gosterilen_gorseller"], ["sekil1", "sekil2"])
        self.assertRegex(o["bitis_onerisi"], r"^\d\d:\d\d$")
        self.assertEqual(o["ozet"], "İki şekil gösterildi.")

    def test_hic_sekil_gosterilmeyen_oturumda_alan_bos_yazilir(self):
        self.yaz(mola=None)
        k = self.kayit()
        self.assertEqual(k["gosterilen_gorseller"], {}, "boş alan: 4.1.3 kaydı, hiçbir şekil gösterilmedi")
        self.yaz(oturum={"ozet": "x"})
        self.assertNotIn("gosterilen_gorseller", self.kayit()["oturumlar"][-1])
        self.assertNotIn("bitis_onerisi", self.kayit()["oturumlar"][-1])

    def test_eski_kayit_aynen_okunur(self):
        # 4.1.2'nin yazdığı kayıt: yeni alanlar yok.
        eski = {"ogrenci": "Buse", "ders": DERS, "olusturma": "2026-11-20", "mod": "once_anlat",
                "hedefler": {"H1.a": {"kutu": 2, "durum": "bagimsiz_yapti", "kanitlar": [], "son": "2026-11-20"}},
                "yanilgilar": {}, "guven": [], "sorular": [], "testler": [], "mola": None, "vakalar": [],
                "oturumlar": [{"tarih": "2026-11-20", "ozet": "İlk oturum", "sure_dk": 20}],
                "cevaplar": [{"soru": "s1", "hedef": "H1.a", "puan": 1.0, "en_yuksek": 1.0, "tarih": "2026-11-20"}]}
        kimlik = self.m.ogrenci_kimligi("Buse")
        self.m.depo().yaz(kimlik, DERS, dict(eski))
        k = self.kayit()
        self.assertNotIn("gosterilen_gorseller", k)
        for alan, deger in eski.items():
            self.assertEqual(k[alan], deger, alan)
        self.assertEqual(self.arac("kayit_oku", ogrenci="Buse", ders=DERS)["oturum_sayisi"], 1)
        self.assertTrue(self.arac("karne", ogrenci="Buse", ders=DERS))
        # Eski kayıtta gösterilenler bilinmiyor: arşivleme sırasında yeniden yazılan rapor bu bölümü yazmaz.
        r = self.m.ders_sonu.tamamlama_raporu(kimlik, DERS, isaretle=False)
        self.assertEqual(r["gosterilmeyen_sekiller"], [])
        self.assertNotIn("Gösterilmeyen şekiller", self.rapor({"rapor": r["dosya"]}))
        # 4.1.3 kayda dokununca yalnız ek alan gelir; eski alanlar yerinde.
        self.yaz(cevaplar=[{"soru": "s2", "hedef": "H1.a", "dogru": True}])
        k = self.kayit()
        self.assertEqual(k["gosterilen_gorseller"], {})
        self.assertEqual(k["oturumlar"], eski["oturumlar"])
        self.assertEqual(k["cevaplar"][0], eski["cevaplar"][0])
        self.assertEqual(k["hedefler"]["H1.a"]["kutu"], 2)

    def test_rapor_gosterilmeyen_sekilleri_listeler(self):
        self.yaz(cevaplar=[{"soru": "s1", "hedef": "H1.a", "dogru": True}])
        self.goster("sekil1")
        self.tahta_sonucu = {"durum": "iptal"}
        self.goster("sekil2")          # yarıda kaldı: gösterilmiş sayılmaz
        r = self.bitir()               # araya kayit_yaz girmeden: ders_bitir oturumu kayda kendisi işler
        self.assertEqual(r["gosterilmeyen_sekiller"], ["Şekil 2 (sekil2)", "Genel görünüm (kusbakisi)", "fig-4"])
        metin = self.rapor(r)
        bolum = metin.split("## Gösterilmeyen şekiller")[1].split("\n## ")[0]
        self.assertEqual([s for s in bolum.strip().splitlines() if s], [
            "Makalenin şu şekilleri bu derste tahtada gösterilmedi:",
            "- Şekil 2 (Ramanauskaite ve ark. 2026, s. 3)",
            "- Genel görünüm (Ramanauskaite ve ark. 2026, s. 5)",
            "- fig-4 (Ramanauskaite ve ark. 2026, s. 7)"])
        self.assertNotIn("Şekil 1", bolum)
        self.assertEqual(self.kayit()["gosterilen_gorseller"], {"sekil1": self.m.bugun()})

    def test_hepsi_gosterildiyse_ve_sekilsiz_derste_bolum_yok(self):
        self.yaz(cevaplar=[{"soru": "s1", "hedef": "H1.a", "dogru": True}])
        for ad in GORSELLER:
            self.goster(ad)
        r = self.bitir()
        self.assertNotIn("gosterilmeyen_sekiller", r)
        self.assertNotIn("Gösterilmeyen şekiller", self.rapor(r))
        self.arac("kayit_yaz", ogrenci="Buse", ders=ornek_ders.DERS, cevaplar=[{"soru": "s1", "dogru": True}])
        r = self.arac("ders_bitir", ogrenci="Buse", ders=ornek_ders.DERS, form=False)
        self.assertNotIn("gosterilmeyen_sekiller", r)
        self.assertNotIn("Gösterilmeyen şekiller", self.rapor(r))

    def test_onceki_oturumda_gosterilen_sonraki_raporda_sayilir(self):
        self.goster("sekil1")
        self.yaz(cevaplar=[{"soru": "s1", "dogru": True}])
        self.m.OTURUM = self.m.oturum_.Oturum(os.path.join(self.gecici.name, "yeni-oturum"))   # başka gün, yeni oturum
        self.arac("kayit_oku", ogrenci="Buse", ders=DERS)
        self.goster("sekil2")
        self.assertEqual(self.bitir()["gosterilmeyen_sekiller"], ["Genel görünüm (kusbakisi)", "fig-4"])

    def test_kaydi_olmayan_derste_ders_bitir_eskisi_gibi(self):
        with self.assertRaises(FileNotFoundError):
            self.m.ISLEYICILER["ders_bitir"]({"ogrenci": "Buse", "ders": DERS, "form": False})
        self.assertFalse(os.path.exists(self.m.kayit_yolu("Buse", DERS)), "kayıt dosyası ders_bitir yüzünden oluşmaz")


class HedefAlani(SekilTesti):
    """Şeklin isteğe bağlı `hedef` alanı ve egitmen_hazirla'da hedef başına görseller (öncelik sırasıyla)."""

    def test_model_hedefi_ve_oncelik_sirasini_verir(self):
        m = ders_modeli.oku(KLASOR)
        g = m.gorseller()
        self.assertEqual((g["sekil1"]["hedef"], g["sekil2"]["hedef"]), ("H1.a", None))
        hg = m.hedef_gorselleri()
        self.assertEqual(sorted(hg), ["H1.a", "H1.b", "H2.a"], "yalnız görseli olan hedefler")
        self.assertEqual([x["tur"] for x in hg["H1.a"]], ["makale_sekli", "sablon", "serbest_cizim"],
                         "önce makalenin şekli, sonra şablon, sonra serbest çizim (dosyadaki sıra ne olursa olsun)")
        self.assertEqual(hg["H1.a"][0], {"tur": "makale_sekli", "gorsel": "sekil1", "baslik": "Şekil 1", "kaynak": MAKALE, "sayfa": 3})
        self.assertEqual(hg["H1.a"][1], {"tur": "sablon", "cizim": "C1", "baslik": "Sağlıklı implant", "sablon": "implant",
                                         "varyant": "saglikli"})
        self.assertEqual(hg["H1.a"][2], {"tur": "serbest_cizim", "cizim": "C2", "baslik": "Akış"})
        self.assertNotIn("komut", json.dumps(hg), "çizimin komutu yinelenmez (hazir_cizimler'de)")
        self.assertEqual(ders_modeli.oku(ornek_ders.KAYNAK).hedef_gorselleri(), {})

    def test_egitmen_hazirla(self):
        r = self.arac("egitmen_hazirla", ders=DERS, ogrenci="Buse", ayirt="123")
        hg = r["ders"]["hedef_gorselleri"]
        self.assertEqual([x.get("gorsel") or x.get("cizim") for x in hg["hedefler"]["H1.a"]], ["sekil1", "C1", "C2"])
        self.assertEqual(hg["not"], self.m.HEDEF_GORSELLERI_NOTU)
        eski = self.arac("egitmen_hazirla", ders=ornek_ders.DERS, ogrenci="Buse", ayirt="123")
        self.assertNotIn("hedef_gorselleri", eski["ders"], "görseli hedefe bağlanmamış derste çıktı değişmez")


class SihirbazSayfasi(unittest.TestCase):
    def test_sekil_kartinda_hedef_secimi(self):
        yol = os.path.join(KOK, "js", "sihirbaz.js")
        if not os.path.exists(yol):
            self.skipTest("öğrenci sürümü: ders hazırlama dosyaları yok")
        with open(yol, encoding="utf-8") as f:
            js = f.read()
        govde = js.split("function gorselleriCiz()")[1].split("\n  function ")[0]
        self.assertIn("hedefSecimi(g.hedef, Infinity)", govde, "çizimlerdeki hedef seçiminin aynısı; başlık kesilmez")
        self.assertIn("liste: 'gorseller', oge: { id: g.id, hedef: h.value }", govde)
        # Seçim kutusu geniş: hedef başlığı kesilmez (tarayıcı testi: test_kopya_alanlari.SihirbazdaBildirim).
        self.assertIn("sh-hedef-genis", govde)
        with open(os.path.join(KOK, "css", "sihirbaz.css"), encoding="utf-8") as f:
            self.assertIn(".sh-satir.sh-hedef-genis > select { flex: 1 1 320px; }", f.read())


class GenelTalimat(unittest.TestCase):
    def test_hatirlatma_alani_anlatilir(self):
        import mcp_araclar
        self.assertIn("'hatirlatma' alanı varsa", mcp_araclar.TALIMAT)


if __name__ == "__main__":
    unittest.main()


class SekilNoEki(unittest.TestCase):
    """Onaylı cümledeki "Şekil N'si" sayının okunuşuna uyan ekle yazılır (Şekil 1'si değil Şekil 1'i)."""

    def test_ekler(self):
        import importlib.util
        yol = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tahta-mcp.py")
        spec = importlib.util.spec_from_file_location("tahta_mcp_ek", yol)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        beklenen = {1: "1'i", 2: "2'si", 3: "3'ü", 4: "4'ü", 5: "5'i", 6: "6'sı", 7: "7'si", 8: "8'i", 9: "9'u",
                    10: "10'u", 11: "11'i", 20: "20'si", 30: "30'u", 40: "40'ı", 50: "50'si", 60: "60'ı", 70: "70'i",
                    80: "80'i", 90: "90'ı", 100: "100'ü"}
        for n, b in beklenen.items():
            self.assertEqual(m._sekil_no_ekli(n), b)
            self.assertEqual(m._sekil_no_ekli(str(n)), b)

"""Anlatım günlüğü ve canlı anlatımın bölüme çevrilmesi (4.1.3, Aşama 5; tools/anlatim_kaydi.py).

Günlüğe yalnız tahtada BİTEN tahta çağrıları girer; günlük veri klasöründe kalır. Çeviri: anlat -> say,
komutlar -> board. Oynatıcının yapamadığı canlı özellikler "yalnız canlı" diye işaretlenir.
Öğrenci sürümünde bu dosya yoktur; testler atlanır.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import json
import tempfile
import threading
import time
import unittest
import urllib.request

from test_canli_akis import AkisTemeli  # noqa: E402

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))
try:
    import anlatim_kaydi as ak  # noqa: E402
except ImportError:  # öğrenci sürümü
    ak = None

CIZIM = {"type": "draw", "shapes": [{"kind": "rect", "x": 10, "y": 10, "w": 40, "h": 20}]}


@unittest.skipIf(ak is None, "öğrenci sürümü: anlatım kaydı yok")
class Gunluk(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.eski = os.environ.get("KLINIK_KOC_VERI")
        os.environ["KLINIK_KOC_VERI"] = self.tmp.name

    def tearDown(self):
        os.environ["KLINIK_KOC_VERI"] = self.eski
        self.tmp.cleanup()

    def test_yazar_okur_sira_verir(self):
        adimlar = [{"anlat": "Birinci cümle.", "komutlar": [CIZIM]}]
        self.assertEqual(ak.gunluge_yaz("ozel-akut", adimlar, ["H1"], bolum=2), 1)
        self.assertEqual(ak.gunluge_yaz("ozel-akut", [{"anlat": "Cevap."}], araya_girdi=True), 2)
        g = ak.gunluk("ozel-akut")
        self.assertEqual([(k["sira"], k.get("hedef"), k.get("bolum"), k.get("araya_girdi")) for k in g],
                         [(1, ["H1"], 2, None), (2, None, None, True)])
        adimlar[0]["anlat"] = "sonradan değişti"
        self.assertEqual(ak.gunluk("ozel-akut")[0]["adimlar"][0]["anlat"], "Birinci cümle.")
        self.assertEqual(ak.gunluk("baska-ders"), [])
        ozet = ak.gunluk_ozeti(g)
        self.assertEqual((ozet[0]["ilk_cumle"], ozet[0]["adim"], ozet[1]["araya_girdi"]), ("Birinci cümle.", 1, True))

    def test_veri_klasorunde_durur_derssiz_ve_tuhaf_ad(self):
        ak.gunluge_yaz(None, [{"anlat": "x"}])
        ak.gunluge_yaz("../../kacak", [{"anlat": "y"}])
        self.assertEqual(sorted(os.listdir(ak.gunluk_klasoru())), ["_derssiz.json"])
        self.assertTrue(ak.gunluk_klasoru().startswith(self.tmp.name))
        self.assertEqual(len(ak.gunluk(None)), 2)

    def test_eskiler_duser(self):
        ak.gunluge_yaz("d", [{"anlat": "eski"}])
        yol = ak.gunluk_yolu("d")
        with open(yol, encoding="utf-8") as f:
            g = json.load(f)
        g["kayitlar"][0]["t"] -= ak.OMUR_SN + 10
        with open(yol, "w", encoding="utf-8") as f:
            json.dump(g, f)
        ak.gunluge_yaz("d", [{"anlat": "yeni"}])
        self.assertEqual([(k["sira"], k["adimlar"][0]["anlat"]) for k in ak.gunluk("d")], [(2, "yeni")])
        eski = ak.EN_COK_KAYIT
        ak.EN_COK_KAYIT = 3
        try:
            for i in range(5):
                ak.gunluge_yaz("d", [{"anlat": str(i)}])
            self.assertEqual([k["sira"] for k in ak.gunluk("d")], [5, 6, 7])
        finally:
            ak.EN_COK_KAYIT = eski


@unittest.skipIf(ak is None, "öğrenci sürümü: anlatım kaydı yok")
class Ceviri(unittest.TestCase):
    def test_anlat_say_komutlar_board(self):
        kayitlar = [{"adimlar": [{"anlat": " Diş dört dokudan oluşur. ", "komutlar": [{"type": "title", "text": "Diş"}, CIZIM]},
                                 {"komutlar": [{"type": "plan", "bolumler": [{"baslik": "A"}]}]},
                                 {"bekle": 3},
                                 "bozuk"]},
                    {"adimlar": [{"anlat": "İkinci çağrı.", "komutlar": [{"type": "plan", "bolumler": []}, {"type": "clear"}]}]}]
        adimlar = ak.cevir(kayitlar)
        self.assertEqual(adimlar, [
            {"id": "a1", "say": "Diş dört dokudan oluşur.", "board": [{"type": "title", "text": "Diş"}, CIZIM]},
            {"id": "a2", "pauseAfter": 3},
            {"id": "a3", "say": "İkinci çağrı.", "board": [{"type": "clear"}]}])
        adimlar[0]["board"][1]["shapes"].append("x")
        self.assertEqual(len(CIZIM["shapes"]), 1, "çeviri günlükteki komutu değiştirmemeli")

    def test_yalniz_canli_ozellikler(self):
        ozellik = lambda board: ak.canli_ozellikleri({"id": "a", "board": board})  # noqa: E731
        self.assertEqual(ozellik([CIZIM, {"type": "title", "text": "x"}]), [])
        self.assertIn("gecis", ozellik([{"type": "draw", "template": "dis", "variant": "saglikli", "gecis": 3}])[0])
        self.assertIn("isaretle", ozellik([{"type": "draw", "template": "dis", "isaretle": {"soru": "?", "dogru": ["mine"]}}])[0])
        self.assertIn("etiket_surukle", ozellik([{"type": "draw", "template": "dis", "etiket_surukle": {"etiketler": ["mine"]}}])[0])
        self.assertIn("'?'", ozellik([{"type": "table", "headers": ["a", "b"], "rows": [["x", " ? "]]}])[0])
        self.assertEqual(ozellik([{"type": "table", "headers": ["a"], "rows": [["neden?"]]}]), [])
        self.assertIn("Video", ozellik([{"type": "video", "video": "v1"}])[0])
        self.assertEqual(ozellik([{"type": "video", "video": "v1", "bekle": False}]), [])
        self.assertEqual(ozellik([{"type": "video", "video": "v1", "oynat": False}]), [])

    def test_denetim(self):
        iyi = [{"id": "a1", "say": "Bakın.", "board": [{"type": "image", "asset": "sekil1"}, CIZIM]}]
        d = ak.bolum_denetle(iyi, gorseller={"sekil1"})
        self.assertEqual((d["hatalar"], d["uyarilar"], d["canli"]), ([], [], {}))
        self.assertTrue(any("sekil1" in h for h in ak.bolum_denetle(iyi, gorseller=set())["hatalar"]))
        self.assertEqual(ak.bolum_denetle(iyi)["hatalar"], [], "görsel listesi verilmezse görsel denetlenmez")
        kotu = [{"id": "a1", "board": [{"type": "compare", "columns": [{"asset": "yok1"}, {"text": "x"}]}]}]
        self.assertTrue(any("yok1" in h for h in ak.bolum_denetle(kotu, gorseller={"sekil1"})["hatalar"]))
        self.assertTrue(ak.bolum_denetle([])["hatalar"])
        self.assertTrue(ak.bolum_denetle([{"id": "a1", "say": "x"}, {"id": "a1", "say": "y"}])["hatalar"])
        # Gömülü görsel verisi ve bu bilgisayara özgü dosya yolu bölüme giremez.
        gomulu = [{"id": "a1", "board": [{"type": "text", "text": "data:image/png;base64,AAAA"}]}]
        self.assertTrue(any("gömülü" in h for h in ak.bolum_denetle(gomulu)["hatalar"]))
        uzun = [{"id": "a1", "say": "x" * (ak.EN_UZUN_YAZI + 1)}]
        self.assertTrue(ak.bolum_denetle(uzun)["hatalar"])
        yerel = [{"id": "a1", "board": [{"type": "video", "src": "lessons/ozel-akut/videolar/v.mp4"}]}]
        self.assertTrue(any("dosya yolu" in h for h in ak.bolum_denetle(yerel)["hatalar"]))
        self.assertEqual(ak.bolum_denetle([{"id": "a1", "board": [{"type": "video", "video": "v1", "bekle": False}]}])["hatalar"], [])
        # Komut sözlüğünün uyarıları (bilinmeyen şekil) ve yalnız canlı işaretleri.
        d = ak.bolum_denetle([{"id": "a1", "board": [{"type": "draw", "shapes": [{"kind": "ucgen"}], "gecis": 2}]}])
        self.assertTrue(any("ucgen" in u for u in d["uyarilar"]))
        self.assertEqual(list(d["canli"]), ["a1"])

    def test_bolum_metni_ve_kopya(self):
        adimlar = [{"id": "a1", "say": "Papil nekrozu ağrı ve kanama üçlüsü tanı koydurur diye bilinir ve unutulmaz.",
                    "board": [{"type": "bullets", "items": ["Madde bir", "Madde iki"]},
                              {"type": "draw", "shapes": [{"kind": "text", "x": 1, "y": 1, "text": "Şekil yazısı"}]},
                              {"type": "kaynak", "text": "Herrera 2018, doi 10.1111/jcpe.12941, Wiley"}]}]
        m = ak.bolum_metni(adimlar)
        for parca in ("Papil nekrozu", "Madde iki", "Şekil yazısı"):
            self.assertIn(parca, m)
        self.assertNotIn("10.1111", m, "kaynak komutunun künyesi kopya ve yayın izi denetimine girmez")
        self.assertIn("10.1111", ak.bolum_metni(adimlar, kaynaksiz=False))
        kaynak = ak.dizi_kumesi("Giriş. Papil nekrozu, ağrı ve kanama üçlüsü tanı koydurur diye bilinir ve unutulmaz; devamı var.")
        self.assertEqual(ak.ortak_parca(m, kaynak), "papil nekrozu ağrı ve kanama üçlüsü tanı koydurur diye bilinir")
        self.assertIsNone(ak.ortak_parca("Papil nekrozu ağrı ve kanama birlikte görülür.", kaynak))
        self.assertIsNone(ak.ortak_parca(m, set()))


@unittest.skipIf(ak is None, "öğrenci sürümü: anlatım kaydı yok")
class AracSurecindeGunluk(AkisTemeli):
    """Gerçek araç süreci: yalnız tahtada biten çağrı günlüğe girer."""

    def sayfa_baslat(self, sonuc):
        def sayfa():
            son = 0
            while True:
                try:
                    r = json.loads(urllib.request.urlopen(
                        "http://127.0.0.1:%d/api/canli/al?son=%d" % (self.port, son), timeout=30).read())
                except OSError:
                    return
                for k in r["komutlar"]:
                    son = max(son, k["no"])
                    if k["tur"] == "adimlar":
                        self.c.bitti(k["no"], sonuc(k), {})
        threading.Thread(target=sayfa, daemon=True).start()

    def gunluk(self, ders):
        yol = os.path.join(self.gecici.name, "anlatim-gunlugu", ders + ".json")
        if not os.path.exists(yol):
            return []
        with open(yol, encoding="utf-8") as f:
            return json.load(f)["kayitlar"]

    def test_biten_cagri_gunluge_girer_yarim_kalan_girmez(self):
        cl = self.sahte_claude()
        self.sayfa_baslat(lambda k: {"durum": "iptal"} if "iptal" in k["adimlar"][0].get("anlat", "") else {"durum": "bitti"})
        adimlar = [{"anlat": "Bitecek anlatım.", "komutlar": [CIZIM]}]
        y = cl.icerik(cl.yanit(cl.arac("tahta", {"adimlar": adimlar, "ders": "ozel-akut", "hedef": "H1", "bolum": 2}), 10))
        self.assertEqual(y["durum"], "bitti")
        y = cl.icerik(cl.yanit(cl.arac("tahta", {"adimlar": [{"anlat": "iptal olacak."}], "ders": "ozel-akut"}), 10))
        self.assertEqual(y["durum"], "iptal")
        g = self.gunluk("ozel-akut")
        self.assertEqual([(k["adimlar"], k["hedef"], k["bolum"]) for k in g], [(adimlar, ["H1"], 2)])
        self.assertEqual(self.gunluk("_derssiz"), [])

    def test_siraya_giren_cagri_bitince_girer(self):
        """bekle:false ile sıraya giren çağrının bitişi tek tek beklenmez; sonraki bekleme onu da günlüğe geçirir."""
        cl = self.sahte_claude()
        bekleyen = []
        self.sayfa_baslat(lambda k: bekleyen.append(k["no"]) or {"durum": "sürüyor"})
        y1 = cl.icerik(cl.yanit(cl.arac("tahta", {"adimlar": [{"anlat": "Bir."}], "bekle": False}), 10))
        y2 = cl.icerik(cl.yanit(cl.arac("tahta", {"adimlar": [{"anlat": "İki."}], "bekle": False}), 10))
        self.assertEqual(self.gunluk("_derssiz"), [], "bitmeden günlüğe girmez")
        self.assertTrue(self.bekle_ki(lambda: len(bekleyen) == 2))
        for no in bekleyen:
            self.c.bitti(no, {"durum": "bitti"}, {})
        self.assertEqual(cl.icerik(cl.yanit(cl.arac("bekle", {"no": y2["no"]}), 10))["durum"], "bitti")
        self.assertTrue(self.bekle_ki(lambda: len(self.gunluk("_derssiz")) == 2))
        self.assertEqual(sorted(k["adimlar"][0]["anlat"] for k in self.gunluk("_derssiz")), ["Bir.", "İki."])
        self.assertIsNotNone(y1.get("no"))

    def test_ogrenci_profilinde_gunluk_tutulmaz(self):
        os.environ["KLINIK_KOC_PROFIL"] = "ogrenci"
        try:
            cl = self.sahte_claude()
        finally:
            del os.environ["KLINIK_KOC_PROFIL"]
        self.sayfa_baslat(lambda k: {"durum": "bitti"})
        self.assertEqual(cl.icerik(cl.yanit(cl.arac("tahta", {"adimlar": [{"anlat": "Merhaba."}]}), 10))["durum"], "bitti")
        time.sleep(0.2)
        self.assertFalse(os.path.exists(os.path.join(self.gecici.name, "anlatim-gunlugu")))


class OgrenciSurumundeYok(unittest.TestCase):
    def test_ogretmen_dosyalari_listesinde(self):
        import surum
        self.assertIn("tools/anlatim_kaydi.py", surum.OGRETMEN_DOSYALARI)
        for a in surum.OGRETMEN_DOSYALARI:
            self.assertTrue(os.path.isfile(os.path.join(KOK, *a.split("/"))) or ak is None, a)


if __name__ == "__main__":
    unittest.main()

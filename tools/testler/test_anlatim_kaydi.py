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


@unittest.skipIf(ak is None, "öğrenci sürümü: anlatım kaydı yok")
class OkunanYazilar(unittest.TestCase):
    """İnceleme Ö1: kopya denetimi yalnız okunan yazıları, okuma sırasıyla toplar; yapı alanları araya girmez."""

    def test_cizimde_yalniz_okunan_yazilar_sirayla(self):
        adim = {"id": "a1", "say": "Anlatım.", "board": [
            {"type": "draw", "title": "Başlık", "viewBox": "0 0 100 60", "shapes": [
                {"id": "s1", "kind": "text", "x": 1, "y": 2, "text": "birinci parça", "anchor": "start", "color": "accent"},
                {"id": "s2", "kind": "kutu", "x": 1, "y": 9, "w": 30, "text": "ikinci parça", "align": "middle", "fill": "soft"},
                {"kind": "text", "x": 1, "y": 20, "text": 40}, {"kind": "path", "d": "M0 0 L5 5", "stroke": "ink"}]},
            {"type": "draw", "template": "orman-grafigi", "veri": {"olcu": "RR", "baslik": "Grafik", "sol_etiket": "Deney lehine",
                                                                 "calismalar": [{"ad": "Su 2010", "etki": 0.8, "alt": 0.5, "ust": 1.2}],
                                                                 "ozet": {"etki": 0.8, "alt": 0.6, "ust": 1.1, "etiket": "Toplam"}}},
            {"type": "highlight", "id": "h1", "region": [0, 0, 1, 1], "label": "etiket", "color": "red", "shape": "rect"},
            {"type": "kaynak", "makale": "K1", "sayfa": 3, "text": "Su 2010, s. 3"}]}
        ozet = ak._adim_ozeti(adim)
        self.assertEqual(ak.okunan_yazilar(ozet), ["Anlatım.", "Başlık", "birinci parça", "ikinci parça", "40", "Grafik",
                                                   "Deney lehine", "Su 2010", "Toplam", "etiket", "Su 2010, s. 3"])
        self.assertEqual(ak.okunan_yazilar(ozet, kaynaksiz=True)[-1], "etiket")
        yapi = ak.yapi_yazilari(ozet)
        for s in ("draw", "s1", "text", "start", "accent", "kutu", "M0 0 L5 5", "orman-grafigi", "RR", "K1", "0 0 100 60"):
            self.assertIn(s, yapi)
        self.assertEqual(ak.bolum_metni([adim]), "Anlatım. \nBaşlık \nbirinci parça \nikinci parça \n40 \nGrafik \nDeney lehine "
                                                 "\nSu 2010 \nToplam \netiket")
        m = ak.denetim_metinleri([adim], "Bölüm başlığı", None)
        self.assertEqual(m["adimlar"][0], "Bölüm başlığı")
        self.assertTrue(m["tam"].startswith("Bölüm başlığı \nAnlatım. \nBaşlık"))
        self.assertTrue(m["tam"].endswith("Su 2010, s. 3"))
        self.assertNotIn("Su 2010, s. 3", m["izsiz"])

    def test_sozlukteki_her_yazi_alani_siniflanmis(self):
        # Yeni bir komut alanı eklenince burada sınıflanmalı: okunan yazı mı, yapı alanı mı?
        with open(os.path.join(KOK, "schema", "tahta-komutlari.json"), encoding="utf-8") as f:
            sozluk = json.load(f)
        with open(os.path.join(KOK, "schema", "ders.schema.json"), encoding="utf-8") as f:
            sema = json.load(f)
        adlar = set()

        def alanlar(x):
            for k, v in (x or {}).items():
                if not isinstance(v, dict) or "tur" not in v:
                    continue
                tur = v["tur"] if isinstance(v["tur"], list) else [v["tur"]]
                if set(tur) & {"metin", "dizi", "nesne", "herhangi"}:
                    adlar.add(k)
                alanlar(v.get("oge"))
                alanlar(v.get("alanlar"))

        alanlar(sozluk.get("ortak_alanlar"))
        alanlar(sozluk.get("sekil_ortak"))
        for grup in ("komutlar", "sekiller"):
            for v in sozluk[grup].values():
                alanlar(v.get("alanlar"))
        for v in sozluk["kavram_sablonlari"].values():
            alanlar(v.get("veri"))
        for tanim in ("step", "question"):
            ozellikler = sema["$defs"][tanim]["properties"]
            adlar |= {k for k, v in ozellikler.items() if v.get("type") in ("string", "array", "object", None)}
            for v in ozellikler.values():
                adlar |= set(((v.get("items") or {}).get("properties") or {}))
        adlar -= {"pauseAfter", "answer", "probe", "passRatio", "points", "required", "correct"}  # sayı ve mantık alanları
        self.assertGreater(len(adlar), 40)
        self.assertEqual(sorted(adlar - ak.YAPI_ALANLARI - ak.OKUNAN_ALANLAR), [])
        self.assertEqual(sorted(ak.YAPI_ALANLARI & ak.OKUNAN_ALANLAR), [])

    def test_parcali_ortusme(self):
        kaynak = ak.dizi_kumesi("bir iki üç dört beş altı yedi sekiz dokuz on onbir oniki onüç ondört onbeş", ak.PARCA_SOZCUK)
        self.assertEqual(ak.parcali_ortusme("altı yedi sekiz dokuz on araya giren yazı bir iki üç dört beş", kaynak),
                         (8, "altı yedi sekiz dokuz on"))  # "on" ve "üç" iki harfli: toplamda sayılmaz
        self.assertEqual(ak.parcali_ortusme("bir iki üç dört", kaynak), (0, None))
        self.assertEqual(ak.parcali_ortusme("bir iki üç dört beş", set()), (0, None))
        kisaltmalar = ak.dizi_kumesi("IL-1β, IL-6, IL-12 and TNF-α at 3, 6 and 12 months", ak.PARCA_SOZCUK)
        self.assertEqual(ak.parcali_ortusme("IL-1β, IL-6, IL-12", kisaltmalar)[0], 0, "sayı ve kısaltma dizisi alıntı sayılmaz")
        haric = ak.dizi_kumesi("bir iki üç dört beş", ak.PARCA_SOZCUK)
        self.assertEqual(ak.parcali_ortusme("bir iki üç dört beş", kaynak, haric=haric), (0, None))


if __name__ == "__main__":
    unittest.main()

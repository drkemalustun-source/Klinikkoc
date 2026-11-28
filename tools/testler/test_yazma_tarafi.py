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


class ClaudeunEkledigiNot(Temel):
    """4h güvencesi: Claude'un aracıyla eklenen not, öğretmen onaylayıp kademesini seçene kadar hiçbir pakete girmez."""
    GIZLI = "Cep derinliği altı milimetreyi geçince cerrahi düşünülür."
    NOT2 = ("# Cerrahi karar\n\n" + GIZLI + " " + UZUN).encode("utf-8")

    def claude_notu(self, d, kademe="acik"):
        return sh.not_ekle(d, self.NOT2, "claude-notu.md", kademe, ekleyen="claude")

    def her_yerde_ara(self, metin, ders="akut"):
        """Metnin geçtiği yerler: iki paket ve bu bilgisayara kurulan ders."""
        bulunan = []
        for ad, dosyalar in self.paket_dosyalari(ders).items():
            bulunan += ["%s:%s" % (ad, n) for n, v in dosyalar.items() if metin.encode("utf-8") in v]
        kurulu = os.path.join(self.kok, "lessons", "ozel-" + ders)
        for kok, _, adlar in os.walk(kurulu):
            for a in adlar:
                with open(os.path.join(kok, a), "rb") as f:
                    if metin.encode("utf-8") in f.read():
                        bulunan.append("kurulu:" + a)
        return bulunan

    def test_isaretlenir_ve_paylasilmaz_baslar(self):
        d = self.taslak()
        n = self.claude_notu(d, "acik")
        self.assertEqual((n["kademe"], n["ekleyen"], n["onay_bekliyor"], n["onerilen_kademe"]),
                         ("paylasilmaz", "claude", True, "acik"))
        self.assertTrue(any("Claude ekledi" in u and "onayınızı bekliyor" in u for u in sh.denetle(d)["uyarilar"]))

    def test_onaya_kadar_hicbir_pakete_girmez(self):
        d = self.taslak()
        self.claude_notu(d, "acik")
        sh.paketle(d, cikis=self.cikis)
        self.assertEqual(self.her_yerde_ara(self.GIZLI), [], "onaysız not ne pakete ne kurulu derse girer")
        eg = json.loads(self.paket_dosyalari()["fakulte"]["ozel-akut/egitmen.json"])
        self.assertNotIn("claude-notu.md", eg["kaynak"]["baslik"])
        self.assertIn("3", eg["kaynak"]["okumaNotu"], "onaysız notun sayfası 'bu pakette yok' diye bildirilir")

    def test_kademe_secimi_onayin_yerine_gecmez(self):
        """Öğretmen kademe menüsünden 'açık' seçse bile (oge_kaydet) onay vermiş olmaz; not yine girmez."""
        d = self.taslak()
        n = self.claude_notu(d)
        t = sh.oge_kaydet(d, "notlar", {"id": n["id"], "kademe": "acik", "onay_bekliyor": False, "izinli": True})
        n2 = next(x for x in t["notlar"] if x["id"] == n["id"])
        self.assertEqual((n2["kademe"], n2["onay_bekliyor"]), ("paylasilmaz", True))
        self.assertNotIn("izinli", n2)
        sh.paketle(d, cikis=self.cikis)
        self.assertEqual(self.her_yerde_ara(self.GIZLI), [])

    def test_onaylaninca_secilen_kademeye_girer(self):
        d = self.taslak()
        n = self.claude_notu(d)
        with self.assertRaises(ValueError):
            sh.not_onayla(d, n["id"], "")  # kademe seçilmeden onaylanmaz
        n2 = sh.not_onayla(d, n["id"], "fakulte")
        self.assertEqual((n2["kademe"], n2.get("onay_bekliyor"), n2["ekleyen"]), ("fakulte", None, "claude"))
        self.assertIn("tarih", n2["onay"])
        with self.assertRaises(ValueError):
            sh.not_onayla(d, n["id"], "acik")  # ikinci kez onaylanmaz
        sh.paketle(d, cikis=self.cikis)
        yerler = self.her_yerde_ara(self.GIZLI)
        self.assertIn("fakulte:ozel-akut/kaynak/sayfa-03.txt", yerler)
        self.assertFalse([y for y in yerler if y.startswith("acik:")], "fakülte kademesindeki not açık pakete girmez")

    def test_hic_paylasilmaz_onayi(self):
        d = self.taslak()
        n = self.claude_notu(d)
        sh.not_onayla(d, n["id"], "paylasilmaz")
        sh.paketle(d, cikis=self.cikis)
        self.assertEqual(self.her_yerde_ara(self.GIZLI), ["kurulu:sayfa-03.txt"], "yalnız bu bilgisayardaki derste")

    def test_sayfa_numaralari_onayla_kaymaz(self):
        d = self.taslak()
        n = self.claude_notu(d)
        once = [(s, x["id"]) for s, x, _ in sh.tum_bolumler(sh.taslak_oku(d))]
        sh.not_onayla(d, n["id"], "fakulte")
        self.assertEqual([(s, x["id"]) for s, x, _ in sh.tum_bolumler(sh.taslak_oku(d))], once)

    def test_onaysiz_not_oneriye_kaynak_olmaz(self):
        d = self.taslak()
        self.claude_notu(d)
        m = sh.claude_icin_malzeme(d)
        self.assertNotIn(self.GIZLI, json.dumps(m, ensure_ascii=False))
        self.assertEqual(m["onay_bekleyen_notlar"], ["claude-notu.md"])
        o = sh.kural_onerileri(d)
        self.assertNotIn("Cerrahi karar", [h["baslik"] for h in o["hedefler"]])

    def test_tek_kaynak_onaysiz_notsa_paketlenmez(self):
        sh.yeni("bos", "Boş")
        sh.oge_kaydet("bos", "hedefler", {"baslik": "X eder", "bloom": "anla"})
        sh.not_ekle("bos", self.NOT2, "claude-notu.md", "fakulte", ekleyen="claude")
        self.assertTrue(any("kaynak yok" in h for h in sh.denetle("bos")["hatalar"]))

    def test_ogretmenin_kendi_notu_degismedi(self):
        d = self.taslak()
        n = sh.taslak_oku(d)["notlar"][0]
        self.assertEqual(sorted(n), ["ad", "basliklar", "bolum_sayisi", "id", "kademe", "sozcuk"])
        self.assertEqual(n["kademe"], "fakulte")


class SunucudaNotOnayi(Temel):
    """Sunucu ucu: araç sürecinden gelen not onay bekler; onay araç sürecinden verilemez."""

    def setUp(self):
        super().setUp()
        import http.server
        import threading
        import sunucu
        self.sunucu = sunucu
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), sunucu.Isleyici)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.adres = "http://127.0.0.1:%d/api/sihirbaz/" % self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def iste(self, yol, govde=None, arac=False, ham=False):
        import urllib.error
        import urllib.request
        veri = None if govde is None else (govde if ham else json.dumps(govde).encode("utf-8"))
        r = urllib.request.Request(self.adres + yol, data=veri, headers={"X-KlinikKoc-Arac": "1"} if arac else {})
        try:
            with urllib.request.urlopen(r, timeout=10) as y:
                return y.status, json.loads(y.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_aractan_gelen_not_onay_bekler_tarayicidan_gelen_beklemez(self):
        d = self.taslak()
        _, n = self.iste("not?ders=akut&ad=claude.md&kademe=acik", ClaudeunEkledigiNot.NOT2, arac=True, ham=True)
        self.assertEqual((n["kademe"], n["onay_bekliyor"], n["ekleyen"]), ("paylasilmaz", True, "claude"))
        _, n2 = self.iste("not?ders=akut&ad=benim.md&kademe=acik", ClaudeunEkledigiNot.NOT2, ham=True)
        self.assertEqual((n2["kademe"], n2.get("onay_bekliyor")), ("acik", None))
        kod, y = self.iste("not_onayla", {"ders": d, "id": n["id"], "kademe": "acik"}, arac=True)
        self.assertEqual(kod, 403, "araç süreci notu onaylayamaz")
        self.assertTrue(sh.taslak_oku(d)["notlar"][1]["onay_bekliyor"])
        kod, y = self.iste("not_onayla", {"ders": d, "id": n["id"], "kademe": "fakulte"})
        self.assertEqual((kod, y["kademe"], y.get("onay_bekliyor")), (200, "fakulte", None))


SERBEST = {"type": "draw", "title": "Cep oluşumu", "shapes": [
    {"kind": "rect", "x": 10, "y": 10, "w": 60, "h": 30, "id": "kemik"},
    {"kind": "text", "x": 14, "y": 28, "text": "Alveol kemiği"}]}


class SerbestCizim(Temel):
    """4d: çizim öğesinin türü (sablon | serbest | kavram). Serbest çizim öğretmen onayıyla pakete girer."""

    def egitmen_json(self, paket="fakulte", ders="akut"):
        ad = ("ozel-%s" % ders if paket == "fakulte" else ders) + "/egitmen.json"
        return json.loads(self.paket_dosyalari(ders)[paket][ad])

    def test_sablon_cizimi_eskisi_gibi(self):
        d = self.taslak()
        t = sh.oge_kaydet(d, "cizimler", {"sablon": "dis", "varyant": "saglikli", "baslik": "Diş"})
        self.assertNotIn("tur", t["cizimler"][0], "şablon çizimine yeni alan eklenmez")
        sh.oge_kaydet(d, "cizimler", {"baslik": "Şablonsuz"})
        self.assertTrue(any("şablon seçilmemiş" in h for h in sh.denetle(d)["hatalar"]))
        sh.oge_sil(d, "cizimler", "C2")
        sh.paketle(d, cikis=self.cikis)
        eg = self.egitmen_json()
        self.assertEqual(eg["cizimler"], [{"id": "C1", "baslik": "Diş", "sablon": "dis", "varyant": "saglikli"}])
        self.assertNotIn("gereken_surum", eg)

    def test_serbest_cizim_onaysiz_pakete_girmez(self):
        d = self.taslak()
        t = sh.oge_kaydet(d, "cizimler", {"tur": "serbest", "baslik": "Cep oluşumu", "komut": SERBEST})
        c = t["cizimler"][0]
        self.assertEqual((c["tur"], c["uyarilar"], c.get("onay")), ("serbest", [], None))
        den = sh.denetle(d)
        self.assertFalse(any("şablon seçilmemiş" in h for h in den["hatalar"]), "şablon hatası yalnız şablon türünde")
        self.assertTrue(any("C1" in u and "onayınızı bekliyor" in u for u in den["uyarilar"]))
        sh.paketle(d, cikis=self.cikis)
        for paket in ("acik", "fakulte"):
            self.assertNotIn("cizimler", self.egitmen_json(paket))
        ham = json.dumps(self.paket_dosyalari(), default=lambda b: b.decode("utf-8", "replace"), ensure_ascii=False)
        self.assertNotIn("Alveol kemiği", ham)

    def test_onaylaninca_komutuyla_girer(self):
        d = self.taslak()
        sh.oge_kaydet(d, "cizimler", {"tur": "serbest", "baslik": "Cep oluşumu", "komut": SERBEST, "tarif": "Kemik kaybı.",
                                      "hedef": "H1"})
        c = sh.cizim_onayla(d, "C1")
        self.assertIn("tarih", c["onay"])
        sh.paketle(d, cikis=self.cikis)
        for paket in ("acik", "fakulte"):
            self.assertEqual(self.egitmen_json(paket)["cizimler"], [
                {"id": "C1", "baslik": "Cep oluşumu", "tur": "serbest", "komut": SERBEST, "tarif": "Kemik kaybı.", "hedef": "H1"}])

    def test_onay_baska_yoldan_verilemez_ve_degisince_duser(self):
        d = self.taslak()
        t = sh.oge_kaydet(d, "cizimler", {"tur": "serbest", "komut": SERBEST, "onay": {"tarih": "x"}, "onayla": True})
        self.assertNotIn("onay", t["cizimler"][0], "oge_kaydet onay yazamaz")
        o = sh.oneri_yaz(d, {"cizimler": [{"baslik": "Öneri", "tur": "serbest", "komut": SERBEST, "onay": {"tarih": "x"}}]})
        t = sh.oneri_kabul(d, "cizimler", o["cizimler"][0]["oneri_id"], {"onay": {"tarih": "x"}})
        self.assertEqual([(c["id"], c.get("onay")) for c in t["cizimler"]], [("C1", None), ("C2", None)],
                         "öneriyi kabul etmek çizimi onaylamak değildir")
        sh.cizim_onayla(d, "C2")
        t = sh.oge_kaydet(d, "cizimler", {"id": "C2", "baslik": "Yeni ad"})
        self.assertIn("onay", t["cizimler"][1], "yalnız adı değişti: onay kalır")
        degisik = dict(SERBEST, shapes=SERBEST["shapes"] + [{"kind": "line", "x1": 0, "y1": 0, "x2": 5, "y2": 5}])
        t = sh.oge_kaydet(d, "cizimler", {"id": "C2", "komut": degisik})
        self.assertNotIn("onay", t["cizimler"][1], "çizim değişti: yeniden önizlenip onaylanır")

    def test_denetimden_gecmeyen_cizim(self):
        d = self.taslak()
        for kotu in ({"tur": "serbest"}, {"tur": "serbest", "komut": {"type": "title", "text": "x"}},
                     {"tur": "serbest", "komut": {"type": "draw", "shapes": []}},
                     {"tur": "serbest", "komut": {"type": "draw", "template": "dis"}},
                     {"tur": "kavram", "komut": SERBEST}, {"tur": "karalama", "komut": SERBEST},
                     {"tur": "serbest", "komut": {"type": "draw", "shapes": [{"kind": "text", "x": 1, "y": 1,
                                                                             "text": "data:image/png;base64,AAAA"}]}}):
            with self.assertRaises(ValueError, msg=kotu):
                sh.oge_kaydet(d, "cizimler", kotu)
        self.assertEqual(sh.taslak_oku(d)["cizimler"], [])
        # Komut sözlüğünün uyarısı olan çizim saklanır (öğretmen görür) ama onaylanamaz.
        t = sh.oge_kaydet(d, "cizimler", {"tur": "serbest", "komut": {"type": "draw", "shapes": [{"kind": "ucgen", "x": 1}]}})
        self.assertTrue(any("ucgen" in u for u in t["cizimler"][0]["uyarilar"]))
        with self.assertRaises(ValueError):
            sh.cizim_onayla(d, "C1")
        with self.assertRaises(ValueError):
            sh.cizim_onayla(d, "yok")

    def test_kavramsal_cizim_sablonu_gelene_kadar_onaylanamaz(self):
        """Kavramsal şablonlar (orman grafiği vb.) sonraki aşamanın işi: tür kabul edilir, bilinmeyen şablon onaylanmaz."""
        d = self.taslak()
        t = sh.oge_kaydet(d, "cizimler", {"tur": "kavram", "komut": {"type": "draw", "template": "orman-grafigi", "veri": {}}})
        self.assertTrue(t["cizimler"][0]["uyarilar"])
        with self.assertRaises(ValueError):
            sh.cizim_onayla(d, "C1")

    def test_yeni_sekil_kullanan_cizim_gereken_surumu_tasir(self):
        d = self.taslak()
        kutulu = {"type": "draw", "shapes": [{"kind": "kutu", "x": 10, "y": 10, "w": 60, "text": "Plak birikimi"}]}
        sh.oge_kaydet(d, "cizimler", {"tur": "serbest", "komut": kutulu})
        sh.cizim_onayla(d, "C1")
        sh.paketle(d, cikis=self.cikis)
        self.assertEqual(self.egitmen_json()["gereken_surum"], "4.1.3")

    def test_serbest_cizim_paylasilmayan_notun_metnini_tasiyamaz(self):
        d = self.taslak(notlu=False)
        gizli = "Cep derinliği altı milimetreyi geçince ve kanama sürüyorsa cerrahi tedavi düşünülür derim."
        sh.not_ekle(d, ("# Not\n\n" + gizli + " " + UZUN).encode("utf-8"), "gizli.md", "paylasilmaz")
        sh.oge_kaydet(d, "kaynaklar", {"id": "K1", "kisa": "Herrera 2018", "doi": "10.1111/jcpe.12941"})
        komut = {"type": "draw", "shapes": [{"kind": "text", "x": 1, "y": 1, "text": gizli}]}
        sh.oge_kaydet(d, "cizimler", {"tur": "serbest", "komut": komut})
        sh.cizim_onayla(d, "C1")
        h = sh.denetle(d)["hatalar"]
        self.assertTrue(any("Çizim C1" in x and "gizli.md" in x for x in h), h)
        with self.assertRaises(ValueError):
            sh.paketle(d, cikis=self.cikis)


class SunucudaCizimOnayi(SunucudaNotOnayi):
    def test_arac_sureci_cizimi_onaylayamaz(self):
        d = self.taslak()
        sh.oge_kaydet(d, "cizimler", {"tur": "serbest", "komut": SERBEST})
        kod, _ = self.iste("cizim_onayla", {"ders": d, "id": "C1"}, arac=True)
        self.assertEqual(kod, 403)
        self.assertNotIn("onay", sh.taslak_oku(d)["cizimler"][0])
        kod, t = self.iste("cizim_onayla", {"ders": d, "id": "C1"})
        self.assertEqual(kod, 200)
        self.assertIn("onay", t["cizimler"][0])


ADIMLAR = [{"id": "a1", "say": "Dişeti cebi, epitelin apikale göç etmesiyle derinleşir.",
            "board": [{"type": "title", "text": "Cep oluşumu"}, dict(SERBEST)]},
           {"id": "a2", "say": "Şimdi şekle bakalım.", "board": [{"type": "draw", "template": "dis", "variant": "saglikli", "gecis": 3}]}]


class BolumOnerisi(Temel):
    """4a.3: bölüm önerisi -> öğretmen onayı -> taslağın bolumler listesi."""

    def oner(self, d, **kw):
        return sh.bolum_onerisi_yaz(d, kw.pop("baslik", "Cep oluşumu"), kw.pop("adimlar", ADIMLAR), kw.pop("hedefler", ["H1"]), **kw)

    def test_oneri_bekler_onaysiz_bolumlere_girmez(self):
        d = self.taslak()
        x = self.oner(d, hedefler=["H1", "H9"], kaynak={"cagrilar": [1, 2]})
        self.assertEqual((x["oneri_id"], x["kim"], x["hedefler"]), ("claude-b-1", "claude", ["H1"]))
        self.assertEqual(list(x["canli"]), ["a2"], "gecis kullanan adım yalnız canlı diye işaretlenir")
        self.assertTrue(any("H9" in u for u in x["uyarilar"]))
        t = sh.taslak_oku(d)
        self.assertEqual(t.get("bolumler", []), [])
        self.assertEqual(len(t["oneriler"]["bolumler"]), 1)
        self.assertTrue(any("1 öneri onay bekliyor" in u for u in sh.denetle(d)["uyarilar"]))
        # Aynı bölüm ikinci kez önerilirse çoğalmaz; başka öneri türleri bölüm önerisini silmez.
        self.assertEqual(self.oner(d, hedefler=["H1", "H9"])["oneri_id"], "claude-b-1")
        sh.oneri_yaz(d, {"hedefler": [{"baslik": "Yeni hedef"}]})
        self.assertEqual(len(sh.taslak_oku(d)["oneriler"]["bolumler"]), 1)

    def test_gecersiz_bolum_yazilmaz(self):
        d = self.taslak()
        for kw in ({"baslik": " "}, {"adimlar": []}, {"adimlar": [{"id": "a1", "board": [{"type": "image", "asset": "yok"}]}]},
                   {"adimlar": [{"id": "a1", "say": "data:image/png;base64,AAAA"}]}):
            with self.assertRaises(ValueError, msg=kw):
                self.oner(d, **kw)
        self.assertNotIn("bolumler", sh.taslak_oku(d)["oneriler"])

    def test_sihirbaz_oner_bolum_yazamaz(self):
        """Bölüm yalnız canlı anlatımdan (anlatimi_kaydet) gelir: genel öneri yolu bölüm kabul etmez."""
        d = self.taslak()
        self.assertNotIn("bolumler", sh.ONERI_TURLERI)
        o = sh.oneri_yaz(d, {"bolumler": [{"baslik": "Sızan", "adimlar": ADIMLAR}]})
        self.assertNotIn("bolumler", o)
        self.oner(d)
        with self.assertRaises(ValueError):
            sh.oneri_kabul(d, "bolumler", "claude-b-1")  # genel kabul yolu bölümü onaylayamaz
        with self.assertRaises(ValueError):
            sh.oge_kaydet(d, "bolumler", {"baslik": "Elle", "adimlar": ADIMLAR, "onay": {"tarih": "x"}})
        self.assertEqual(sh.taslak_oku(d).get("bolumler", []), [])

    def test_onay_duzeltmeyle_ve_kalici_kimliklerle(self):
        d = self.taslak()
        self.oner(d)
        b = sh.bolum_kabul(d, "claude-b-1", {"baslik": "Cep nasıl oluşur", "adimlar": [{"id": "a1", "say": "Düzeltilmiş cümle."}]})
        self.assertEqual((b["id"], b["baslik"], b["kademe"], b["kaynak"]), ("B1", "Cep nasıl oluşur", "fakulte", "canli"))
        self.assertEqual([(a["id"], a.get("say")) for a in b["adimlar"]],
                         [("B1-a1", "Düzeltilmiş cümle."), ("B1-a2", "Şimdi şekle bakalım.")])
        self.assertEqual(list(b["canli"]), ["B1-a2"])
        self.assertIn("tarih", b["onay"])
        t = sh.taslak_oku(d)
        self.assertEqual((len(t["bolumler"]), t["oneriler"]["bolumler"]), (1, []))
        with self.assertRaises(ValueError):
            sh.bolum_kabul(d, "claude-b-1")
        # İkinci bölüm: kimlikler çakışmaz; silinen bölümün kimliği adım kimlikleriyle karışmaz.
        self.oner(d, baslik="İkinci")
        self.assertEqual(sh.bolum_kabul(d, "claude-b-2")["id"], "B2")
        self.assertTrue(any("yalnız canlı" in u for u in sh.denetle(d)["uyarilar"]))

    def test_ogretmen_duzeltir_adim_siler_reddeder(self):
        d = self.taslak()
        self.oner(d)
        sh.bolum_kabul(d, "claude-b-1")
        b = sh.bolum_guncelle(d, "B1", {"kademe": "acik", "hedefler": ["H1", "yok"],
                                        "adimlar": [{"id": "B1-a2", "sil": True}, {"id": "B1-a1", "say": "Yeni metin."}]})
        self.assertEqual((b["kademe"], b["hedefler"], [a["id"] for a in b["adimlar"]], b["adimlar"][0]["say"], b["canli"]),
                         ("acik", ["H1"], ["B1-a1"], "Yeni metin.", {}))
        self.assertIn("onay", b, "öğretmenin kendi düzeltmesi onayı düşürmez")
        with self.assertRaises(ValueError):
            sh.bolum_guncelle(d, "B1", {"adimlar": [{"id": "B1-a1", "sil": True}]})  # adımsız bölüm olmaz
        with self.assertRaises(ValueError):
            sh.bolum_guncelle(d, "B1", {"kademe": "herkes"})
        self.assertEqual(sh.taslak_oku(d)["bolumler"][0]["kademe"], "acik", "başarısız düzeltme bölümü bozmaz")
        self.oner(d, baslik="Reddedilecek")
        sh.oneri_reddet(d, "bolumler", "claude-b-2")
        self.assertEqual(sh.taslak_oku(d)["oneriler"]["bolumler"], [])
        self.assertEqual(sh.oge_sil(d, "bolumler", "B1")["bolumler"], [])


class SunucudaBolumOnayi(SunucudaNotOnayi):
    def test_arac_sureci_bolumu_onaylayamaz_duzeltemez(self):
        d = self.taslak()
        sh.bolum_onerisi_yaz(d, "Cep oluşumu", ADIMLAR, ["H1"])
        kod, _ = self.iste("bolum_kabul", {"ders": d, "oneri_id": "claude-b-1"}, arac=True)
        self.assertEqual(kod, 403)
        self.assertEqual(sh.taslak_oku(d).get("bolumler", []), [])
        kod, t = self.iste("bolum_kabul", {"ders": d, "oneri_id": "claude-b-1", "duzeltme": {"kademe": "acik"}})
        self.assertEqual((kod, t["bolumler"][0]["kademe"]), (200, "acik"))
        kod, _ = self.iste("bolum_guncelle", {"ders": d, "id": "B1", "alanlar": {"baslik": "Araçtan"}}, arac=True)
        self.assertEqual(kod, 403)
        kod, t = self.iste("bolum_guncelle", {"ders": d, "id": "B1", "alanlar": {"baslik": "Öğretmenden"}})
        self.assertEqual(t["bolumler"][0]["baslik"], "Öğretmenden")


@unittest.skipIf(sh is None, "öğrenci sürümü: ders hazırlama dosyaları yok")
class AnlatimiKaydetAraci(Temel):
    """4a.2: anlatimi_kaydet aracı günlükteki çağrıları bölüm önerisine çevirir."""

    def setUp(self):
        super().setUp()
        import importlib.util
        import anlatim_kaydi
        self.ak = anlatim_kaydi
        spec = importlib.util.spec_from_file_location("tahta_mcp_kayit", os.path.join(KOK, "tools", "tahta-mcp.py"))
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)

    def arac(self, **a):
        r = self.m.ISLEYICILER["anlatimi_kaydet"](a)
        return bool(r.get("isError")), json.loads(r["content"][0]["text"])

    def gunluk(self):
        self.ak.gunluge_yaz("ozel-akut", [{"anlat": "Dişeti cebi, epitelin apikale göç etmesiyle derinleşir.",
                                           "komutlar": [{"type": "plan", "bolumler": [{"baslik": "Cep"}]},
                                                        {"type": "title", "text": "Cep oluşumu"}]}], ["H1"], bolum=1)
        self.ak.gunluge_yaz("ozel-akut", [{"anlat": "Sorunuzun cevabı şu."}], araya_girdi=True)
        self.ak.gunluge_yaz("ozel-akut", [{"anlat": "Hangi parça mine?", "komutlar": [
            {"type": "draw", "template": "dis", "variant": "saglikli", "isaretle": {"soru": "Mine?", "dogru": ["mine"]}}]},
            {"komutlar": [{"type": "kaynak", "text": "Herrera 2018, s. 3"}], "anlat": "Kaynağımız bu."}], ["H1"])

    def test_listeler_cevirir_oneri_yazar(self):
        d = self.taslak()
        self.gunluk()
        hata, y = self.arac(ders="ozel-akut")
        self.assertFalse(hata)
        self.assertEqual([(c["sira"], c.get("araya_girdi")) for c in y["cagrilar"]], [(1, None), (2, True), (3, None)])
        self.assertEqual(y["cagrilar"][0]["ilk_cumle"], "Dişeti cebi, epitelin apikale göç etmesiyle derinleşir.")
        self.assertEqual(sh.taslak_oku(d)["oneriler"], {}, "listelemek taslağa bir şey yazmaz")
        hata, y = self.arac(ders="akut", baslik="Cep oluşumu", cagrilar=[1, 3])
        self.assertFalse(hata, y)
        self.assertEqual((y["durum"], y["adim"], y["hedefler"], list(y["yalniz_canli"])), ("öneri yazıldı", 3, ["H1"], ["a2"]))
        x = sh.taslak_oku(d)["oneriler"]["bolumler"][0]
        self.assertEqual(x["adimlar"][0], {"id": "a1", "say": "Dişeti cebi, epitelin apikale göç etmesiyle derinleşir.",
                                           "board": [{"type": "title", "text": "Cep oluşumu"}]})
        self.assertEqual(x["adimlar"][2]["board"], [{"type": "kaynak", "text": "Herrera 2018, s. 3"}])
        self.assertEqual(x["kaynak"]["cagrilar"], [1, 3])
        self.assertEqual(sh.taslak_oku(d).get("bolumler", []), [], "araç bölümü onaylayamaz; öneri öğretmeni bekler")

    def test_gecersiz_istekler(self):
        d = self.taslak()
        self.gunluk()
        for a in ({"ders": d, "cagrilar": [1]}, {"ders": d, "baslik": "X", "cagrilar": [9]},
                  {"ders": d, "baslik": "X", "cagrilar": "1,2"}, {"ders": ""}):
            with self.assertRaises(ValueError, msg=a):
                self.m.ISLEYICILER["anlatimi_kaydet"](a)

    def test_derste_olmayan_gorsel_kaydedilmez(self):
        d = self.taslak()
        self.ak.gunluge_yaz("ozel-akut", [{"anlat": "Şekle bakın.", "komutlar": [{"type": "image", "asset": "sekil9"}]}])
        hata, y = self.arac(ders=d, baslik="Şekil", cagrilar=[1])
        self.assertTrue(hata)
        self.assertIn("sekil9", y["neden"])
        sh.oge_kaydet(d, "gorseller", {"id": "sekil9", "baslik": "Şekil 9", "makaleden": {"kaynak": "K1", "sayfa": 2}})
        hata, y = self.arac(ders=d, baslik="Şekil", cagrilar=[1])
        self.assertFalse(hata, y)

    def test_taslagi_olmayan_derste_acikca_soyler(self):
        self.ak.gunluge_yaz("kendi-makalelerim", [{"anlat": "Bir şey."}])
        for ders in ("kendi-makalelerim", "betikle-uretilen-ders"):
            hata, y = self.arac(ders=ders, baslik="X", cagrilar=[1])
            self.assertTrue(hata)
            self.assertIn("sihirbaz taslağı yok", y["not"])

    def test_bos_gunluk(self):
        d = self.taslak()
        hata, y = self.arac(ders=d)
        self.assertEqual((hata, y["cagrilar"]), (False, []))
        self.assertIn("ozel-akut", y["not"])


if __name__ == "__main__":
    unittest.main()

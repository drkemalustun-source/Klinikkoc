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


if __name__ == "__main__":
    unittest.main()

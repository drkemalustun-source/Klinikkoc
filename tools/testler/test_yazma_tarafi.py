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


def yerel_uyarilari(d):
    """Alıntı taşıdığı için yalnız bu bilgisayarda kalan ögelerin bildirimleri (denetimde HATA değil, uyarıdır)."""
    r = sh.denetle(d)
    assert r["hatalar"] == [], r["hatalar"]
    return [u for u in r["uyarilar"] if "yalnız sizin bilgisayarınızda kullanılır, paketlere girmez" in u]


FAKULTE_NOTU = "Bu öge 'Yalnız fakülte' notunuzdan alıntı; herkese açık pakete girmez."
# Temel.taslak'ın "Yalnız fakülte" notundan (NOT_METNI) aynen alınmış cümle
FAKULTE_CUMLESI = "Mekanik temizlik ve ağız gargarası ilk basamaktır. " + " ".join(UZUN.split()[:12])


def fakulte_uyarilari(d):
    """Tek alıntısı "Yalnız fakülte" bir nottan olan, fakülte paketine girip açık pakete girmeyen ögelerin bildirimleri."""
    r = sh.denetle(d)
    assert r["hatalar"] == [], r["hatalar"]
    return [u for u in r["uyarilar"] if FAKULTE_NOTU in u]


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


class UzunIsKilidinDisinda(Temel):
    """İnceleme Ö3: büyük dosya yazma, not dönüştürme ve vaka zip'i açma taslağın kilidi dışında yapılır; o sırada
    başka bir yazar (ör. Claude'un önerisi) beklemeden yazar ve iki değişiklik de kalır."""

    def kilit_yolu(self, d):
        return sh.taslak_yolu(d) + sh.depo_json.KILIT_EKI

    def test_not_donusturulurken_taslak_kilitli_degildir(self):
        d = self.taslak(notlu=False)
        asil, gorulen = sh.notu_donustur, []

        def yavas(yol):
            gorulen.append(os.path.exists(self.kilit_yolu(d)))
            sh.kart_guncelle(d, {"baslik": "Dönüştürme sürerken değişen başlık"})  # öteki yazar: beklemeden yazar
            return asil(yol)
        sh.notu_donustur = yavas
        try:
            n = sh.not_ekle(d, NOT_METNI, "not.md", "fakulte")
        finally:
            sh.notu_donustur = asil
        self.assertEqual(gorulen, [False], "dönüştürme sırasında taslağın kilidi tutulmaz")
        t = sh.taslak_oku(d)
        self.assertEqual((t["baslik"], [x["id"] for x in t["notlar"]]), ("Dönüştürme sürerken değişen başlık", [n["id"]]))
        self.assertEqual(len(sh.not_bolumleri(d, n["id"])), n["bolum_sayisi"])
        notlar = os.path.join(sh.dosya_klasoru(d), "notlar")
        self.assertEqual(sorted(os.listdir(notlar)), [n["id"]], "geçici klasör kalmaz")
        self.assertEqual(sorted(os.listdir(os.path.join(notlar, n["id"]))), ["bolumler.json", "not.md"])
        # Dönüştürülemeyen not: taslak değişmez, geçici klasör kalmaz.
        with self.assertRaises(ValueError):
            sh.not_ekle(d, b"kisa", "bos.md", "fakulte")
        self.assertEqual(sorted(os.listdir(notlar)), [n["id"]])
        self.assertEqual(len(sh.taslak_oku(d)["notlar"]), 1)

    def test_video_ve_vaka_yerine_kilit_altinda_konur_hazirlik_disarida(self):
        d = self.taslak()
        asil_yer, asil_koy, olaylar = sh._hazirlik_yeri, sh.depo_json.yerine_koy, []

        def yer(klasor):
            olaylar.append(("hazirlik", os.path.exists(self.kilit_yolu(d))))
            return asil_yer(klasor)

        def koy(kaynak, hedef):
            if os.path.basename(kaynak).startswith(".ekleniyor-"):
                olaylar.append(("yerine", os.path.exists(self.kilit_yolu(d))))
            return asil_koy(kaynak, hedef)
        sh._hazirlik_yeri, sh.depo_json.yerine_koy = yer, koy
        try:
            v = sh.video_ekle(d, b"\x00\x00\x00\x18ftypmp42" + b"0" * 1000, "Ameliyat Kaydı.mp4")
            sh.video_ekle(d, b"\x00\x00\x00\x18ftypmp42" + b"1" * 2000, "Ameliyat Kaydı.mp4", "acik")  # aynı ad: yenilenir
            kart = {"id": "vaka-bir", "baslik": "Vaka", "kurgusal": True}
            sh.vaka_ekle(d, json.dumps(kart).encode("utf-8"), "vaka-bir.json")
            sh.vaka_ekle(d, json.dumps(dict(kart, baslik="Vaka 2")).encode("utf-8"), "vaka-bir.json")
        finally:
            sh._hazirlik_yeri, sh.depo_json.yerine_koy = asil_yer, asil_koy
        self.assertEqual(olaylar, [("hazirlik", False), ("yerine", True)] * 4)
        t = sh.taslak_oku(d)
        self.assertEqual([(x["dosya"], x["kademe"], x["boyut"]) for x in t["videolar"]], [(v["dosya"], "acik", 2012)])
        self.assertEqual(sorted(os.listdir(os.path.join(sh.dosya_klasoru(d), "videolar"))), [v["dosya"]])
        self.assertEqual(os.path.getsize(os.path.join(sh.dosya_klasoru(d), "videolar", v["dosya"])), 2012)
        self.assertEqual([(x["id"], x["baslik"]) for x in t["vakalar"]], [("vaka-bir", "Vaka 2")])
        self.assertEqual(sorted(os.listdir(os.path.join(sh.dosya_klasoru(d), "vakalar"))), ["vaka-bir"])
        self.assertFalse(os.path.exists(self.kilit_yolu(d)))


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


# Uydurma veri (örnek); hiçbir makaleden alınmadı.
ORMAN = {"type": "draw", "template": "orman-grafigi", "veri": {"olcu": "RR", "baslik": "Örnek veri (uydurma)", "calismalar": [
    {"ad": "Örnek A 2001", "etki": 0.72, "alt": 0.51, "ust": 1.02, "agirlik": 40},
    {"ad": "Örnek B 2004", "etki": 0.9, "alt": 0.7, "ust": 1.16, "agirlik": 60}],
    "ozet": {"etki": 0.83, "alt": 0.68, "ust": 1.01}}}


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

    def test_kavramsal_cizim_kavramsal_sablon_ister(self):
        """Kavramsal çizim (4.1.3, Aşama 7) bir kavramsal şablon taşır; anatomik şablon ya da bilinmeyen ad saklanmaz."""
        d = self.taslak()
        for kotu in ({"type": "draw", "template": "dis"}, {"type": "draw", "template": "kanit-piramidi", "veri": {}},
                     {"type": "draw", "shapes": [{"kind": "line", "x1": 0, "y1": 0, "x2": 1, "y2": 1}]}):
            with self.assertRaises(ValueError):
                sh.oge_kaydet(d, "cizimler", {"tur": "kavram", "komut": kotu})

    def test_verisi_eksik_kavramsal_cizim_onaylanamaz(self):
        d = self.taslak()
        t = sh.oge_kaydet(d, "cizimler", {"tur": "kavram", "komut": {"type": "draw", "template": "orman-grafigi", "veri": {}}})
        self.assertTrue(t["cizimler"][0]["uyarilar"])
        with self.assertRaises(ValueError):
            sh.cizim_onayla(d, "C1")

    def test_orman_grafigi_onayla_pakete_girer_gereken_surum_tasir(self):
        """Kavramsal çizim serbest çizimle aynı onay düzeninden geçer: onaysız hiçbir pakete girmez."""
        d = self.taslak()
        t = sh.oge_kaydet(d, "cizimler", {"tur": "kavram", "baslik": "Orman grafiği (örnek)", "komut": ORMAN, "hedef": "H1"})
        c = t["cizimler"][0]
        self.assertEqual((c["tur"], c["uyarilar"], c.get("onay")), ("kavram", [], None), "kaynaksız grafik uyarı değildir")
        self.assertTrue(any("C1" in u and "onayınızı bekliyor" in u for u in sh.denetle(d)["uyarilar"]))
        sh.paketle(d, cikis=self.cikis)
        for paket in ("acik", "fakulte"):
            self.assertNotIn("cizimler", self.egitmen_json(paket))
        ham = json.dumps(self.paket_dosyalari(), default=lambda b: b.decode("utf-8", "replace"), ensure_ascii=False)
        self.assertNotIn("Örnek A 2001", ham)
        sh.cizim_onayla(d, "C1")
        self.assertEqual(sh.denetle(d)["hatalar"], [])
        sh.paketle(d, cikis=self.cikis)
        for paket in ("acik", "fakulte"):
            eg = self.egitmen_json(paket)
            self.assertEqual(eg["cizimler"], [{"id": "C1", "baslik": "Orman grafiği (örnek)", "tur": "kavram", "komut": ORMAN, "hedef": "H1"}])
            self.assertEqual(eg["gereken_surum"], "4.1.3")

    def test_orman_grafigi_verisi_degisince_onay_duser(self):
        d = self.taslak()
        sh.oge_kaydet(d, "cizimler", {"tur": "kavram", "komut": ORMAN})
        sh.cizim_onayla(d, "C1")
        t = sh.oge_kaydet(d, "cizimler", {"id": "C1", "baslik": "Yalnız adı değişti", "komut": json.loads(json.dumps(ORMAN))})
        self.assertIn("onay", t["cizimler"][0], "aynı veri yeniden kaydedilirse onay kalır")
        yeni = json.loads(json.dumps(ORMAN))
        yeni["veri"]["calismalar"][0]["etki"] = 0.6
        t = sh.oge_kaydet(d, "cizimler", {"id": "C1", "komut": yeni})
        self.assertNotIn("onay", t["cizimler"][0])

    def test_orman_grafigi_uyarisi_varsa_onaylanamaz(self):
        d = self.taslak()
        cok = json.loads(json.dumps(ORMAN))
        cok["veri"]["calismalar"] = [{"ad": "Örnek %d" % i, "etki": 0.8, "alt": 0.6, "ust": 1.1} for i in range(16)]
        sira = json.loads(json.dumps(ORMAN))
        sira["veri"]["calismalar"][0].update(alt=2, ust=1)
        for i, (komut, parca) in enumerate(((cok, "16 çalışma var"), (sira, "alt ≤ etki ≤ ust")), 1):
            t = sh.oge_kaydet(d, "cizimler", {"tur": "kavram", "komut": komut})
            self.assertIn(parca, " ".join(t["cizimler"][-1]["uyarilar"]))
            with self.assertRaises(ValueError):
                sh.cizim_onayla(d, "C%d" % i)

    def test_orman_grafiginin_kaynagi_taslagin_makalesi_olmali(self):
        d = self.taslak()
        t = sh.taslak_oku(d)
        t["kaynaklar"] = [{"id": "ornek-2020", "kisa": "Örnek ve ark. 2020", "doi": "10.0000/ornek", "rol": "ana"}]
        sh.taslak_yaz(d, t)
        kaynakli = json.loads(json.dumps(ORMAN))
        kaynakli["veri"]["kaynak"] = {"makale": "ornek-2020", "sayfa": 7, "ad": "Elle yazılmış ad"}
        t = sh.oge_kaydet(d, "cizimler", {"tur": "kavram", "komut": kaynakli})
        c = t["cizimler"][0]
        self.assertEqual(c["uyarilar"], [])
        self.assertEqual(c["komut"]["veri"]["kaynak"], {"makale": "ornek-2020", "sayfa": 7, "ad": "Örnek ve ark. 2020"},
                         "makalenin kısa adını program yazar")
        self.assertEqual(kaynakli["veri"]["kaynak"]["ad"], "Elle yazılmış ad", "çağıranın nesnesi değişmez")
        sh.cizim_onayla(d, "C1")
        baska = json.loads(json.dumps(ORMAN))
        baska["veri"]["kaynak"] = {"makale": "yok-2021", "sayfa": 3, "ad": "Var olmayan makale"}
        t = sh.oge_kaydet(d, "cizimler", {"tur": "kavram", "komut": baska})
        self.assertIn("'yok-2021' bu dersin makaleleri arasında yok", t["cizimler"][1]["uyarilar"][0])
        self.assertNotIn("ad", t["cizimler"][1]["komut"]["veri"]["kaynak"])
        with self.assertRaises(ValueError):
            sh.cizim_onayla(d, "C2")
        sh.oge_sil(d, "cizimler", "C2")
        # Onaydan sonra makale taslaktan çıkarılırsa paketleme durur (grafik var olmayan bir kaynağı gösteremez).
        t = sh.taslak_oku(d)
        t["kaynaklar"] = []
        sh.taslak_yaz(d, t)
        self.assertTrue(any("Çizim C1" in h and "ornek-2020" in h for h in sh.denetle(d)["hatalar"]))

    def test_onayli_orman_grafiginin_kaynagi_kurulu_derste_canli_tahtada_da_gecerli(self):
        """Uçtan uca: sihirbazda onaylanan kaynaklı grafik paketlenir; eğitmen komutu kurulu derste tahtaya gönderince
        tahta aracı aynı makaleyi dersin kendi listesinde (kaynaklar/kaynaklar.json) bulur, kaynak satırı kalır."""
        import importlib.util
        import makale_bulucu
        d = self.taslak()
        t = sh.taslak_oku(d)
        t["kaynaklar"] = [{"id": "ornek-2020", "kisa": "Örnek ve ark. 2020", "doi": "10.0000/ornek", "rol": "ana"}]
        sh.taslak_yaz(d, t)
        kaynakli = json.loads(json.dumps(ORMAN))
        kaynakli["veri"]["kaynak"] = {"makale": "ornek-2020", "sayfa": 7}
        sh.oge_kaydet(d, "cizimler", {"tur": "kavram", "komut": kaynakli})
        sh.cizim_onayla(d, "C1")
        sh.paketle(d, cikis=self.cikis)
        spec = importlib.util.spec_from_file_location("tahta_mcp_orman", os.path.join(KOK, "tools", "tahta-mcp.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        eski = makale_bulucu.KOK
        makale_bulucu.KOK = self.kok  # kurulu dersler bu testte geçici klasörde
        try:
            self.assertTrue(os.path.isfile(makale_bulucu.kaynaklar_yolu("ozel-" + d)), "paket makale listesini derse kurar")
            for ders in ("ozel-" + d,):
                komut = json.loads(json.dumps(self.egitmen_json()["cizimler"][0]["komut"]))
                komut["veri"]["kaynak"]["ad"] = "Eğitmenin yazdığı başka ad"
                self.assertEqual(m.kavram_kaynaklarini_bagla([{"komutlar": [komut]}], ders), [])
                self.assertEqual(komut["veri"]["kaynak"], {"makale": "ornek-2020", "sayfa": 7, "ad": "Örnek ve ark. 2020"})
            baska = json.loads(json.dumps(kaynakli))
            baska["veri"]["kaynak"]["makale"] = "uydurma-2021"
            u = m.kavram_kaynaklarini_bagla([{"komutlar": [baska]}], "ozel-" + d)
            self.assertIn("dersin makaleleri: ornek-2020", u[0])
            self.assertNotIn("kaynak", baska["veri"])
        finally:
            makale_bulucu.KOK = eski

    def test_claude_un_onerdigi_orman_grafigi_onaysiz_gelir(self):
        d = self.taslak()
        o = sh.oneri_yaz(d, {"cizimler": [{"baslik": "Orman grafiği (örnek)", "tur": "kavram", "komut": ORMAN, "onay": {"tarih": "x"}}]})
        x = o["oneriler"]["cizimler"][0] if "oneriler" in o else sh.taslak_oku(d)["oneriler"]["cizimler"][0]
        self.assertEqual((x["uyarilar"], x.get("onay")), ([], None))

    def test_yeni_sekil_kullanan_cizim_gereken_surumu_tasir(self):
        d = self.taslak()
        kutulu = {"type": "draw", "shapes": [{"kind": "kutu", "x": 10, "y": 10, "w": 60, "text": "Plak birikimi"}]}
        sh.oge_kaydet(d, "cizimler", {"tur": "serbest", "komut": kutulu})
        sh.cizim_onayla(d, "C1")
        sh.paketle(d, cikis=self.cikis)
        self.assertEqual(self.egitmen_json()["gereken_surum"], "4.1.3")

    def test_serbest_cizim_paylasilmayan_notun_metniyle_yalniz_bu_bilgisayarda_kalir(self):
        d = self.taslak(notlu=False)
        gizli = "Cep derinliği altı milimetreyi geçince ve kanama sürüyorsa cerrahi tedavi düşünülür derim."
        sh.not_ekle(d, ("# Not\n\n" + gizli + " " + UZUN).encode("utf-8"), "gizli.md", "paylasilmaz")
        sh.oge_kaydet(d, "kaynaklar", {"id": "K1", "kisa": "Herrera 2018", "doi": "10.1111/jcpe.12941"})
        komut = {"type": "draw", "shapes": [{"kind": "text", "x": 1, "y": 1, "text": gizli}]}
        sh.oge_kaydet(d, "cizimler", {"tur": "serbest", "komut": komut})
        sh.cizim_onayla(d, "C1")
        # Alıntı taşıyan çizim onaylanır ve bu bilgisayardaki derse girer; hiçbir pakete girmez (Kemal, 29 Kasım).
        h = yerel_uyarilari(d)
        self.assertTrue(any("Çizim C1" in x and "gizli.md" in x and "Bu çizimde paylaşılmayan nottan alıntı var" in x for x in h), h)
        r = sh.paketle(d, cikis=self.cikis)
        self.assertEqual(len(r["yerel_kalanlar"]), 1)
        for paket, dosyalar in self.paket_dosyalari().items():
            self.assertFalse([n for n, v in dosyalar.items() if "altı milimetreyi".encode("utf-8") in v], paket)
        with open(os.path.join(self.kok, "lessons", "ozel-" + d, "egitmen.json"), encoding="utf-8") as f:
            self.assertIn("altı milimetreyi", f.read(), "öğretmenin kendi dersinde çizim durur")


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

    def test_alinti_tasiyan_anlatim_kaydedilir_ve_arac_bildirir(self):
        # Kemal, 29 Kasım: alıntı taşıyan anlatım da bölüm önerisi olur; araç "yalnız bu bilgisayarda" kalacağını söyler.
        d = self.taslak()  # notu 'fakulte' kademesinde; önerinin varsayılan kademesi de 'fakulte'
        gizli = "Cep derinliği altı milimetreyi geçince ve kanama sürüyorsa cerrahi tedavi düşünülür derim."
        sh.not_ekle(d, ("# Gizli\n\n" + gizli + " " + UZUN).encode("utf-8"), "gizli.md", "paylasilmaz")
        self.ak.gunluge_yaz("ozel-akut", [{"anlat": "Notumdaki cümle: " + gizli}], ["H1"])
        hata, y = self.arac(ders="akut", baslik="Cerrahi karar", cagrilar=[1])
        self.assertFalse(hata, y)
        self.assertEqual((y["durum"], y["yalniz_bu_bilgisayarda"]),
                         ("öneri yazıldı", "Bu bölümde paylaşılmayan nottan alıntı var; yalnız sizin bilgisayarınızda kullanılır, "
                                           "paketlere girmez."))
        self.ak.gunluge_yaz("ozel-akut", [{"anlat": "Kendi sözlerimle anlatıyorum."}], ["H1"])
        hata, y = self.arac(ders="akut", baslik="Temiz", cagrilar=[2])
        self.assertNotIn("yalniz_bu_bilgisayarda", y)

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


def sema_hatalari(deger, sema=None, yol="ders", kok=None):
    """schema/ders.schema.json denetimi: tools/paketle.mjs'deki 'check' işlevinin Python karşılığı (aynı alt küme)."""
    if kok is None:
        with open(os.path.join(KOK, "schema", "ders.schema.json"), encoding="utf-8") as f:
            kok = json.load(f)
        sema = kok
    if "$ref" in sema:
        sema = kok["$defs"][sema["$ref"].split("/")[-1]]
    out = []
    if "const" in sema and deger != sema["const"]:
        out.append("%s: %r olmalı" % (yol, sema["const"]))
    if "enum" in sema and deger not in sema["enum"]:
        out.append("%s: seçenek dışı %r" % (yol, deger))
    t = sema.get("type")
    tur_tamam = (not t or (t == "array" and isinstance(deger, list)) or (t == "object" and isinstance(deger, dict))
                 or (t == "string" and isinstance(deger, str)) or (t == "boolean" and isinstance(deger, bool))
                 or (t == "integer" and isinstance(deger, int) and not isinstance(deger, bool))
                 or (t == "number" and isinstance(deger, (int, float)) and not isinstance(deger, bool)))
    if not tur_tamam:
        return out + ["%s: %s olmalı" % (yol, t)]
    if isinstance(deger, list):
        if sema.get("minItems") and len(deger) < sema["minItems"]:
            out.append("%s: en az %d öğe" % (yol, sema["minItems"]))
        if "items" in sema:
            for i, v in enumerate(deger):
                out += sema_hatalari(v, sema["items"], "%s[%d]" % (yol, i), kok)
    elif isinstance(deger, dict):
        out += ["%s: '%s' eksik" % (yol, r) for r in sema.get("required", []) if r not in deger]
        for k, v in deger.items():
            if k in sema.get("properties", {}):
                out += sema_hatalari(v, sema["properties"][k], "%s.%s" % (yol, k), kok)
            elif sema.get("additionalProperties") is False:
                out.append("%s: tanımsız alan '%s'" % (yol, k))
            elif isinstance(sema.get("additionalProperties"), dict):
                out += sema_hatalari(v, sema["additionalProperties"], "%s.%s" % (yol, k), kok)
        for kosul in sema.get("allOf", []):
            if not sema_hatalari(deger, kosul["if"], yol, kok) and "then" in kosul:
                out += sema_hatalari(deger, kosul["then"], yol, kok)
    return out


GIZLI_CUMLE = "Cep derinliği altı milimetreyi geçince ve kanama sürüyorsa cerrahi tedavi düşünülür derim hep."
KUTULU = {"type": "draw", "shapes": [{"kind": "kutu", "x": 10, "y": 10, "w": 60, "text": "Plak birikimi"}]}


class PaketteBolumler(Temel):
    """4a.4 ve Ö1 yazma tarafı: Paketle onaylı bölümlerden ders.json üretir; onaysız ve kapalı içerik sızmaz."""

    def taslak(self, ders="akut", notlu=True):
        d = super().taslak(ders, notlu)
        sh.oge_kaydet(d, "kaynaklar", {"id": "K1", "kisa": "Su 2010", "doi": "10.1000/k1", "baslik": "Kontur", "rol": "ana"})
        sh.oge_kaydet(d, "gorseller", {"id": "sekil1", "baslik": "Şekil 1", "aciklama": "Kritik kontur",
                                       "makaleden": {"kaynak": "K1", "sayfa": 3, "bolge": [0.1, 0.1, 0.9, 0.5]}})
        return d

    def bolum(self, d, baslik="Cep oluşumu", adimlar=None, **duzeltme):
        x = sh.bolum_onerisi_yaz(d, baslik, adimlar or [
            {"id": "a1", "say": "Dişeti cebi derinleşir.", "board": [{"type": "title", "text": "Cep oluşumu"}, KUTULU]},
            {"id": "a2", "say": "Makalenin şekline bakalım.", "board": [{"type": "image", "asset": "sekil1"},
                                                                         {"type": "kaynak", "text": "Su 2010, s. 3"}]}], ["H1"])
        return sh.bolum_kabul(d, x["oneri_id"], duzeltme or None)

    def kurulu(self, ders="akut", *parca):
        return os.path.join(self.kok, "lessons", "ozel-" + ders, *parca)

    def oku(self, yol):
        with open(yol, encoding="utf-8") as f:
            return json.load(f)

    def test_bolumsuz_taslakta_ders_json_uretilmez(self):
        d = self.taslak()
        sh.bolum_onerisi_yaz(d, "Onaylanmamış", [{"id": "a1", "say": "Onaysız anlatım cümlesi."}], ["H1"])
        r = sh.paketle(d, cikis=self.cikis)
        self.assertNotIn("korunan", r)
        self.assertFalse(os.path.exists(self.kurulu(d, "ders.json")))
        for paket, dosyalar in self.paket_dosyalari().items():
            self.assertFalse([n for n in dosyalar if n.endswith(("ders.json", "ders.js"))], paket)
            self.assertFalse([n for n, v in dosyalar.items() if "Onaysız anlatım".encode("utf-8") in v], "onaysız öneri pakete girmez")

    def test_onayli_bolumden_ders_json_ve_gereken_surum(self):
        d = self.taslak()
        self.bolum(d)
        sh.paketle(d, cikis=self.cikis)
        p = self.paket_dosyalari()
        self.assertNotIn("akut/ders.json", p["acik"], "fakülte kademesindeki bölüm açık pakete girmez")
        dj = json.loads(p["fakulte"]["ozel-akut/ders.json"])
        self.assertEqual(sema_hatalari(dj), [])
        self.assertEqual((dj["id"], dj["title"], dj["distribution"], dj["gereken_surum"]),
                         ("ozel-akut", "Akut lezyonlar", "faculty", "4.1.3"))
        self.assertEqual(dj["goals"][0]["subgoals"], [{"id": "H1", "text": "NG'yi ayırt eder", "bloom": "cozumle"}])
        sec = dj["sections"][0]
        self.assertEqual((sec["id"], sec["title"], sec["goals"], [a["id"] for a in sec["steps"]]),
                         ("B1", "Cep oluşumu", ["H1"], ["B1-a1", "B1-a2"]))
        self.assertEqual(sec["steps"][0], {"id": "B1-a1", "say": "Dişeti cebi derinleşir.",
                                           "board": [{"type": "title", "text": "Cep oluşumu"}, KUTULU]})
        self.assertNotIn("audio", dj, "kaydedilen bölümün hazır sesi yoktur")
        # Görsel: yalnız yeri (makale, sayfa, bölge); canlı tahtanın egitmen.json'dan kurduğu tanımla aynı.
        self.assertEqual(dj["assets"], {"sekil1": {"src": "gorseller/sekil1.png", "caption": "Şekil 1. Kritik kontur",
                                                  "alt": "Kritik kontur",
                                                  "makaleden": {"kaynak": "K1", "sayfa": 3, "bolge": [0.1, 0.1, 0.9, 0.5]}}})
        self.assertIn(b"AT.registerLesson(", p["fakulte"]["ozel-akut/ders.js"])
        self.assertEqual(self.oku(self.kurulu(d, "ders.json")), dj)
        self.assertIn("ders.json", self.oku(self.kurulu(d, ".paketle-uretilen.json"))["dosyalar"])
        # Kutusuz bölümde damga yok; adım kimlikleri yeniden paketlemede aynı kalır.
        sh.bolum_guncelle(d, "B1", {"adimlar": [{"id": "B1-a1", "sil": True}]})
        sh.paketle(d, cikis=self.cikis)
        dj = self.oku(self.kurulu(d, "ders.json"))
        self.assertNotIn("gereken_surum", dj)
        self.assertEqual([a["id"] for a in dj["sections"][0]["steps"]], ["B1-a2"])

    def test_acik_bolum_acik_pakete_girer(self):
        d = self.taslak()
        self.bolum(d, kademe="acik")
        sh.paketle(d, cikis=self.cikis)
        p = self.paket_dosyalari()
        dj = json.loads(p["acik"]["akut/ders.json"])
        self.assertEqual((dj["id"], dj["distribution"], sema_hatalari(dj)), ("akut", "open", []))
        self.assertEqual(json.loads(p["fakulte"]["ozel-akut/ders.json"])["sections"], dj["sections"])

    def test_makaleden_gorselin_dosyasi_hicbir_pakete_girmez(self):
        d = self.taslak()
        self.bolum(d, kademe="acik")
        sh.paketle(d, cikis=self.cikis)
        # Öğretmenin bilgisayarında şekil PDF'ten çizilmiş olsun (kurulumdan sonra olan budur).
        os.makedirs(self.kurulu(d, "gorseller"), exist_ok=True)
        with open(self.kurulu(d, "gorseller", "sekil1.png"), "wb") as f:
            f.write(b"\x89PNG makaleden kesilen piksel")
        sh.paketle(d, cikis=self.cikis)
        for paket, dosyalar in self.paket_dosyalari().items():
            self.assertEqual([n for n in dosyalar if n.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".pdf"))], [], paket)
            self.assertFalse([n for n, v in dosyalar.items() if b"makaleden kesilen piksel" in v], paket)
            dj = json.loads(dosyalar[("akut" if paket == "acik" else "ozel-akut") + "/ders.json"])
            self.assertEqual(dj["assets"]["sekil1"]["makaleden"]["kaynak"], "K1")
        # ders_paketi'nin kendi paketleyicisi de (kurulu dersten paket) görsel dosyasını almaz.
        z = ders_paketi.paket_olustur(self.kurulu(d), os.path.join(self.tmp.name, "yeniden.zip"))
        with zipfile.ZipFile(z) as f:
            self.assertEqual([n for n in f.namelist() if n.endswith(".png")], [])

    def test_paylasilmayan_notun_metnini_tasiyan_bolum_yalniz_bu_bilgisayarda_kalir(self):
        d = self.taslak()
        sh.not_ekle(d, ("# Gizli\n\n" + GIZLI_CUMLE + " " + UZUN).encode("utf-8"), "gizli.md", "paylasilmaz")
        self.bolum(d, "Cerrahi karar", [{"id": "a1", "say": "Şunu söyleyeyim: " + GIZLI_CUMLE},
                                        {"id": "a2", "board": [{"type": "bullets", "items": ["Madde"]}]}])
        # Alıntı taşıyan bölüm onaylanır; paketleme DURMAZ. Bölüm yalnız bu bilgisayardaki derse girer (Kemal, 29 Kasım).
        h = yerel_uyarilari(d)
        self.assertTrue(any("Bölüm B1" in x and "gizli.md" in x and "Hiç paylaşılmaz" in x for x in h), h)
        self.assertEqual(sh.taslak_oku(d)["bolumler"][0]["yerel"]["not"],
                         "Bu bölümde paylaşılmayan nottan alıntı var; yalnız sizin bilgisayarınızda kullanılır, paketlere girmez.")
        r = sh.paketle(d, cikis=self.cikis)
        self.assertEqual(r["yerel_kalanlar"], ["Bölüm B1 (Cerrahi karar): Bu bölümde paylaşılmayan nottan alıntı var; yalnız sizin "
                                               "bilgisayarınızda kullanılır, paketlere girmez."])
        for paket, dosyalar in self.paket_dosyalari().items():
            self.assertFalse([n for n, v in dosyalar.items() if "altı milimetreyi".encode("utf-8") in v], paket)
            self.assertFalse([n for n in dosyalar if n.endswith(("ders.json", "ders.js"))], "tek bölüm yerelde kaldı: pakette oynatıcı dersi yok")
        self.assertIn("altı milimetreyi", json.dumps(self.oku(self.kurulu(d, "ders.json")), ensure_ascii=False))
        # Tahta yazısındaki kopya da yakalanır (yalnız okunan metin değil).
        sh.bolum_guncelle(d, "B1", {"adimlar": [{"id": "B1-a1", "say": "Kendi sözlerimle anlatıyorum."}]})
        self.assertEqual(yerel_uyarilari(d), [])
        self.assertNotIn("yerel", sh.taslak_oku(d)["bolumler"][0])
        x = sh.bolum_onerisi_yaz(d, "Tahtada", [{"id": "a1", "board": [{"type": "text", "text": GIZLI_CUMLE}]}])
        sh.bolum_kabul(d, x["oneri_id"], {"kademe": "acik"})
        self.assertTrue(any("Bölüm B2" in x for x in yerel_uyarilari(d)))
        r = sh.paketle(d, cikis=self.cikis)
        self.assertEqual(len(r["yerel_kalanlar"]), 1)
        self.assertEqual([x["id"] for x in json.loads(self.paket_dosyalari()["fakulte"]["ozel-akut/ders.json"])["sections"]], ["B1"])
        self.assertEqual([x["id"] for x in self.oku(self.kurulu(d, "ders.json"))["sections"]], ["B1", "B2"])
        # Bölüm "Hiç paylaşılmaz" yapılırsa bildirim de kalkar (zaten bu bilgisayardan çıkmaz).
        sh.bolum_guncelle(d, "B2", {"kademe": "paylasilmaz"})
        self.assertEqual(yerel_uyarilari(d), [])
        r = sh.paketle(d, cikis=self.cikis)
        self.assertNotIn("yerel_kalanlar", r)
        for paket, dosyalar in self.paket_dosyalari().items():
            self.assertFalse([n for n, v in dosyalar.items() if "altı milimetreyi".encode("utf-8") in v], paket)
        self.assertIn("altı milimetreyi", json.dumps(self.oku(self.kurulu(d, "ders.json")), ensure_ascii=False))

    def test_fakulte_notunun_metni_acik_bolume_giremez(self):
        d = self.taslak()  # taslağın notu 'fakulte' kademesinde
        cumle = "Papil nekrozu, ağrı ve kanama üçlüsü tanı koydurur. Plak birikimi ve konak yanıtı birlikte değerlendirilir"
        b = self.bolum(d, "Tanı", [{"id": "a1", "say": cumle + "."}], kademe="acik")
        # Kemal, 29 Kasım: not, seçilen kademeyi taşır. Açık bölüm notun kademesini alır: fakülte paketine girer, açık
        # pakete girmez; "yalnız bu bilgisayarda" değildir.
        self.assertEqual(yerel_uyarilari(d), [])
        u = fakulte_uyarilari(d)
        self.assertEqual(len(u), 1, u)
        self.assertTrue(u[0].startswith("Bölüm B1 (Tanı): " + FAKULTE_NOTU), u[0])
        self.assertIn("ya da paylaşım kademesini notunkiyle aynı yapın", u[0])  # bölümün kademe seçimi var
        b = next(x for x in sh.taslak_oku(d)["bolumler"] if x["id"] == "B1")
        self.assertEqual((b.get("yerel"), b["yalniz_fakulte"]["not"]), (None, FAKULTE_NOTU))
        self.assertEqual(sh.paket_kademesi(sh.taslak_oku(d), b), "fakulte")
        r = sh.paketle(d, cikis=self.cikis)
        self.assertNotIn("yerel_kalanlar", r)
        self.assertEqual(r["fakulte_kalanlar"], ["Bölüm B1 (Tanı): " + FAKULTE_NOTU])
        p = self.paket_dosyalari()
        self.assertIn("Papil nekrozu", p["fakulte"]["ozel-akut/ders.json"].decode("utf-8"))
        self.assertEqual([n for n, v in p["acik"].items() if "Papil nekrozu".encode("utf-8") in v], [])
        self.assertNotIn("akut/ders.json", p["acik"])
        sh.bolum_guncelle(d, "B1", {"kademe": "fakulte"})
        self.assertEqual(yerel_uyarilari(d) + fakulte_uyarilari(d), [], "aynı kademedeki nottan alıntı serbest")
        self.assertNotIn("yalniz_fakulte", next(x for x in sh.taslak_oku(d)["bolumler"] if x["id"] == "B1"))
        r = sh.paketle(d, cikis=self.cikis)
        self.assertNotIn("fakulte_kalanlar", r)
        self.assertIn("ozel-akut/ders.json", self.paket_dosyalari()["fakulte"])

    def test_onay_bekleyen_notun_metni_bolume_giremez(self):
        d = self.taslak()
        sh.not_ekle(d, ("# Gizli\n\n" + GIZLI_CUMLE + " " + UZUN).encode("utf-8"), "claude.md", "acik", ekleyen="claude")
        self.bolum(d, "Cerrahi", [{"id": "a1", "say": GIZLI_CUMLE}], kademe="paylasilmaz")
        self.assertEqual(yerel_uyarilari(d), [], "paylaşılmayan bölüm bu bilgisayardan çıkmaz")
        sh.bolum_guncelle(d, "B1", {"kademe": "fakulte"})
        self.assertTrue(any("onayınızı bekleyen" in x for x in yerel_uyarilari(d)))

    def test_makale_metni_ve_yayin_izi(self):
        d = self.taslak()
        makale = ("Peri-implant soft tissue contour was evaluated in forty patients over a period of twelve months "
                  "and the critical contour was modified accordingly.")
        self.bolum(d, "Kontur", [{"id": "a1", "say": "Makale şöyle diyor: " + makale}], kademe="paylasilmaz")
        sh.paketle(d, cikis=self.cikis)
        os.makedirs(self.kurulu(d, "makale-metin", "su-2010"))
        with open(self.kurulu(d, "makale-metin", "su-2010", "sayfa-3.txt"), "w", encoding="utf-8") as f:
            f.write("Results. " + makale + " Discussion follows.")
        self.assertEqual(yerel_uyarilari(d), [])
        sh.bolum_guncelle(d, "B1", {"kademe": "fakulte"})
        h = yerel_uyarilari(d)
        self.assertTrue(any("makalenin metninden" in x and "su-2010" in x and "Bu bölümde makaleden alıntı var; yalnız sizin "
                            "bilgisayarınızda kullanılır, paketlere girmez." in x for x in h), h)
        # Yayın izi: makale sayfasından kopyalanmış gibi duran metin (telif notu + yayınevi) de pakete girmez.
        sh.bolum_guncelle(d, "B1", {"adimlar": [{"id": "B1-a1", "say": "© 2018 Wiley. All rights reserved. Kısa bir cümle."}]})
        h = yerel_uyarilari(d)
        self.assertTrue(any("yayımlanmış bir makalenin metnine benziyor" in x for x in h), h)
        # Künye ve DOI'yi kaynak komutu taşır; o denetime girmez.
        sh.bolum_guncelle(d, "B1", {"adimlar": [{"id": "B1-a1", "say": "Kendi cümlem."}]})
        self.assertEqual(yerel_uyarilari(d), [])

    def test_eski_uretim_sonraki_pakete_sizmaz(self):
        """Bölüm önce fakülte paketine girdi; sonra 'Hiç paylaşılmaz' yapıldı, sonra silindi: eski ders.json ve
        ders.js ne pakette ne kurulu derste kalır."""
        d = self.taslak()
        self.bolum(d, "Sızmamalı", [{"id": "a1", "say": "Yalnız bana kalacak anlatım cümlesi."}])
        sh.paketle(d, cikis=self.cikis)
        iz = "Yalnız bana kalacak".encode("utf-8")
        self.assertTrue([n for n, v in self.paket_dosyalari()["fakulte"].items() if iz in v])
        sh.bolum_guncelle(d, "B1", {"kademe": "paylasilmaz"})
        sh.paketle(d, cikis=self.cikis)
        for paket, dosyalar in self.paket_dosyalari().items():
            self.assertFalse([n for n, v in dosyalar.items() if iz in v], "%s: eski üretim sızdı" % paket)
            self.assertFalse([n for n in dosyalar if n.endswith(("ders.json", "ders.js"))], paket)
        self.assertTrue(os.path.exists(self.kurulu(d, "ders.json")), "paylaşılmayan bölüm bu bilgisayardaki derste durur")
        sh.oge_sil(d, "bolumler", "B1")
        r = sh.paketle(d, cikis=self.cikis)
        self.assertNotIn("korunan", r)
        for ad in ("ders.json", "ders.js"):
            self.assertFalse(os.path.exists(self.kurulu(d, ad)), "silinen bölümün %s dosyası derste kalmamalı" % ad)
        for paket, dosyalar in self.paket_dosyalari().items():
            self.assertFalse([n for n, v in dosyalar.items() if iz in v], paket)

    def test_taslakta_tanimsiz_gorselli_bolum_paketlenmez(self):
        """Görsel yalnız kurulu derste tanımlıysa (taslakta yoksa) üretilen ders.json'da tanımsız kalırdı: paketleme durur."""
        d = self.taslak()
        self.bolum(d)
        sh.paketle(d, cikis=self.cikis)
        sh.oge_sil(d, "gorseller", "sekil1")  # kurulu derste hâlâ tanımlı, taslakta artık yok
        h = sh.denetle(d)["hatalar"]
        self.assertTrue(any("sekil1" in x and "taslakta tanımlı değil" in x for x in h), h)
        with self.assertRaises(ValueError):
            sh.paketle(d, cikis=self.cikis)

    def test_silinen_bolumun_kimligi_yeniden_kullanilmaz(self):
        d = self.taslak()
        self.bolum(d, "Bir")
        self.bolum(d, "İki")
        sh.oge_sil(d, "bolumler", "B2")
        self.assertEqual(self.bolum(d, "Üç")["id"], "B3")
        sh.oge_sil(d, "bolumler", "B1")
        sh.oge_sil(d, "bolumler", "B3")
        self.assertEqual(self.bolum(d, "Dört")["id"], "B4")

    def test_acik_bolum_elle_eklenen_gorseli_gosteremez(self):
        d, asil = self.elle_yazilmis_ders()
        sh.ders_json_ice_al(d)
        sh.gorsel_onayla(d, "elle")  # onaylı da olsa elle eklenen görsel yalnız fakülte paketine girer
        sh.bolum_guncelle(d, "giris", {"kademe": "acik"})
        self.assertTrue(any("elle" in x and "açık pakete girmiyor" in x for x in sh.denetle(d)["hatalar"]))

    # ---- elle yazılmış ders.json'ı bir kez taslağa alma ----
    def elle_yazilmis_ders(self):
        d = self.taslak()
        sh.paketle(d, cikis=self.cikis)
        os.makedirs(self.kurulu(d, "gorseller"), exist_ok=True)
        with open(self.kurulu(d, "gorseller", "elle.png"), "wb") as f:
            f.write(b"\x89PNG elle eklenen")
        asil = {"schemaVersion": 1, "id": "ozel-akut", "title": "Elle yazılmış başlık", "subtitle": "Alt başlık",
                "language": "tr-TR", "level": "Lisans 5", "estimatedMinutes": 25,
                "source": {"citation": "Ders notu", "label": "Ders notu"}, "audio": {"manifest": "audio/manifest.json"},
                "assets": {"elle": {"src": "gorseller/elle.png", "caption": "Elle", "credit": "Kendi çizimim"},
                           "sekil1": {"src": "gorseller/sekil1.png", "makaleden": {"kaynak": "K1", "sayfa": 3}}},
                "goals": [{"id": "H1", "title": "Tanı", "subgoals": [{"id": "H1.a", "text": "Ayırt eder", "bloom": "cozumle"}]}],
                "sections": [
                    {"id": "giris", "title": "Giriş", "goals": ["H1.a"], "steps": [
                        {"id": "g1", "say": "Merhaba {1}.", "board": [{"type": "image", "asset": "elle", "cue": 1}],
                         "sourceRef": "s. 2", "basis": "source"},
                        {"id": "g2", "say": "Soru.", "pauseAfter": 0, "board": [],
                         "question": {"goal": "H1.a", "type": "truefalse", "prompt": "Doğru mu?", "answer": True}}]},
                    {"id": "ozet", "title": "Özet", "steps": [{"id": "o1", "say": "Bitti."}]}],
                "sessions": [{"id": "d1", "title": "Tek dilim", "sections": ["giris", "ozet"]}],
                "misconceptions": [{"id": "Y1", "goal": "H1.a", "text": "Yanılgı"}]}
        with open(self.kurulu(d, "ders.json"), "w", encoding="utf-8") as f:
            json.dump(asil, f, ensure_ascii=False)
        return d, asil

    def test_taslaga_al_bir_kez_ve_aynen(self):
        d, asil = self.elle_yazilmis_ders()
        self.assertTrue(sh.denetle(d)["elle_ders_json"])
        # İçe almadan canlı bölüm onaylanamaz (yoksa Paketle elle yazılmış dersi yalnız yeni bölümle değiştirirdi).
        x = sh.bolum_onerisi_yaz(d, "Yeni", [{"id": "a1", "say": "Canlı anlatımdan."}])
        with self.assertRaises(ValueError) as e:
            sh.bolum_kabul(d, x["oneri_id"])
        self.assertIn("taslağa alın", str(e.exception))
        t = sh.ders_json_ice_al(d)
        self.assertEqual([(b["id"], b["kademe"], b["kaynak"], bool(b["onay"])) for b in t["bolumler"]],
                         [("giris", "fakulte", "ders.json", True), ("ozet", "fakulte", "ders.json", True)])
        self.assertNotIn("sections", t["ders_iskeleti"])
        self.assertEqual(self.oku(os.path.join(sh.dosya_klasoru(d), "ice-alinan-ders.json")), asil, "özgün dosyanın kopyası saklanır")
        self.assertNotIn("elle_ders_json", sh.denetle(d))
        with self.assertRaises(ValueError):
            sh.ders_json_ice_al(d)  # yalnız bir kez
        # Paketle: taslaktan üretilen ders.json özgünüyle aynı; fakülte paketine girer, açık pakete girmez. Taslağa
        # alınan görsel dosyası öğretmen onaylayınca yalnız fakülte paketine girer (son denetim K1).
        sh.gorsel_onayla(d, "elle")
        r = sh.paketle(d, cikis=self.cikis)
        self.assertEqual(self.oku(self.kurulu(d, "ders.json")), asil)
        self.assertEqual(sema_hatalari(asil), [])
        p = self.paket_dosyalari()
        self.assertEqual(json.loads(p["fakulte"]["ozel-akut/ders.json"]), asil)
        self.assertIn("ozel-akut/ders.js", p["fakulte"])
        self.assertEqual([n for n in p["fakulte"] if n.endswith(".png")], ["ozel-akut/gorseller/elle.png"])
        self.assertFalse([n for n in p["acik"] if "ders.js" in n or n.endswith(".png")])
        self.assertNotIn("elle_kalanlar", r)
        self.assertTrue(os.path.exists(self.kurulu(d, "gorseller", "elle.png")), "elle eklenen görsel derste kalır")
        # Artık tek kaynak taslak: canlı bölüm eklenir, öğretmenin düzeltmesi sonraki pakete girer.
        b = sh.bolum_kabul(d, x["oneri_id"])
        self.assertEqual(b["id"], "B3")
        sh.bolum_guncelle(d, "ozet", {"adimlar": [{"id": "o1", "say": "Düzeltilmiş özet."}]})
        sh.paketle(d, cikis=self.cikis)
        dj = self.oku(self.kurulu(d, "ders.json"))
        self.assertEqual([s_["id"] for s_ in dj["sections"]], ["giris", "ozet", "B3"])
        self.assertEqual(dj["sections"][1]["steps"][0]["say"], "Düzeltilmiş özet.")
        self.assertEqual(dj["sections"][0], asil["sections"][0], "dokunulmayan bölüm aynen kalır")
        self.assertEqual((dj["title"], dj["sessions"], sema_hatalari(dj)), ("Elle yazılmış başlık", asil["sessions"], []))

    def test_ice_alinan_dersin_ust_bilgisi_acik_pakete_girmez(self):
        # İnceleme Ö2 (iskelet.py): elle yazılmış ders.json taslağa alınır, yeni bir bölüm "Herkese açık" onaylanır.
        d = self.taslak()
        sh.paketle(d, cikis=self.cikis)
        os.makedirs(self.kurulu(d, "assets"), exist_ok=True)
        with open(self.kurulu(d, "assets", "hasta-foto.jpg"), "wb") as f:
            f.write(b"JPGHASTAPIKSEL")
        elle = {"schemaVersion": 1, "id": "ozel-akut", "title": "GIZLIBASLIK elle ders", "subtitle": "GIZLIALTBASLIK",
                "language": "tr-TR", "authors": ["GIZLIYAZAR"],
                "source": {"label": "GIZLIKAYNAK hocanın fakülte içi ders notu", "citation": "GIZLIKUNYE"},
                "goals": [{"id": "G", "title": "GIZLIHEDEF fakülte içi hedef", "subgoals": [{"id": "H1", "text": "GIZLIALTHEDEF"}]}],
                "sessions": [{"id": "S1", "title": "GIZLIDILIM", "sections": ["s1"]}],
                "audio": {"manifest": "GIZLISES/manifest.json"}, "knowledge": {"index": "GIZLIBILGI/index.json"},
                "misconceptions": [{"id": "Y1", "goal": "H1", "text": "GIZLIYANILGI"}],
                "assets": {"foto": {"src": "assets/hasta-foto.jpg", "alt": "GIZLIFOTO hasta fotoğrafı"}},
                "sections": [{"id": "s1", "title": "Bölüm", "steps": [{"id": "x1", "say": "Kendi sözlerimle anlatım."}]}]}
        with open(self.kurulu(d, "ders.json"), "w", encoding="utf-8") as f:
            json.dump(elle, f, ensure_ascii=False)
        sh.ders_json_ice_al(d)
        sh.gorsel_onayla(d, "foto")  # öğretmen görseli onayladı: fakülte paketine girer
        self.bolum(d, "Açık bölüm", [{"id": "a1", "say": "Herkese açık anlatım."}], kademe="acik")
        self.assertEqual(sh.denetle(d)["hatalar"], [])
        sh.paketle(d, cikis=self.cikis)
        p = self.paket_dosyalari()
        gizli = ("GIZLIBASLIK", "GIZLIALTBASLIK", "GIZLIYAZAR", "GIZLIKAYNAK", "GIZLIKUNYE", "GIZLIHEDEF", "GIZLIALTHEDEF",
                 "GIZLIDILIM", "GIZLISES", "GIZLIBILGI", "GIZLIYANILGI", "GIZLIFOTO", "JPGHASTAPIKSEL")
        for iz in gizli:
            self.assertEqual([n for n, v in p["acik"].items() if iz.encode() in v], [], iz + " açık pakete girdi")
            self.assertTrue([n for n, v in p["fakulte"].items() if iz.encode() in v], iz + " fakülte paketinde kalmalı")
        # Açık paketin ders.json'ı yalnız sihirbazın alanlarından ve açık bölümden kurulur.
        dj = json.loads(p["acik"]["akut/ders.json"])
        self.assertEqual(sema_hatalari(dj), [])
        self.assertEqual(dj, {"schemaVersion": 1, "id": "akut", "title": "Akut lezyonlar", "language": "tr-TR",
                              "source": {"label": "Makale"}, "level": "Lisans", "estimatedMinutes": 20, "distribution": "open",
                              "assets": {"sekil1": {"src": "gorseller/sekil1.png", "caption": "Şekil 1. Kritik kontur",
                                                    "alt": "Kritik kontur",
                                                    "makaleden": {"kaynak": "K1", "sayfa": 3, "bolge": [0.1, 0.1, 0.9, 0.5]}}},
                              "goals": [{"id": "G", "title": "Akut lezyonlar",
                                         "subgoals": [{"id": "H1", "text": "NG'yi ayırt eder", "bloom": "cozumle"}]}],
                              "sections": [{"id": "B2", "title": "Açık bölüm", "goals": ["H1"],
                                            "steps": [{"id": "B2-a1", "say": "Herkese açık anlatım."}]}]})
        self.assertEqual(json.loads(p["acik"]["akut/ders.js"].decode("utf-8").split("AT.registerLesson(", 1)[1].rsplit(");", 1)[0]), dj)
        # Fakülte paketi ve bu bilgisayardaki ders: iskelet aynen, iki bölümle.
        fj = json.loads(p["fakulte"]["ozel-akut/ders.json"])
        self.assertEqual({k: v for k, v in fj.items() if k not in ("sections", "assets")},
                         {k: v for k, v in elle.items() if k not in ("sections", "assets")})
        self.assertEqual(fj["assets"]["foto"], elle["assets"]["foto"])
        self.assertEqual([x["id"] for x in fj["sections"]], ["s1", "B2"])
        self.assertEqual(self.oku(self.kurulu(d, "ders.json")), fj)

    def test_ice_alinan_bolum_acik_yapilinca_kendi_kademesiyle_gider(self):
        d, asil = self.elle_yazilmis_ders()
        sh.ders_json_ice_al(d)
        # Hedefsiz ve elle görselsiz bölümü öğretmen sihirbazda tek tek "Herkese açık" yapabilir.
        sh.bolum_guncelle(d, "ozet", {"kademe": "acik"})
        self.assertEqual(sh.denetle(d)["hatalar"], [])
        sh.paketle(d, cikis=self.cikis)
        dj = json.loads(self.paket_dosyalari()["acik"]["akut/ders.json"])
        self.assertEqual(sema_hatalari(dj), [])
        self.assertEqual((dj["title"], dj["sections"]), ("Akut lezyonlar", [asil["sections"][1]]))
        for alan in ("subtitle", "audio", "sessions", "misconceptions"):
            self.assertNotIn(alan, dj)
        self.assertEqual(dj["assets"]["sekil1"]["caption"], "Şekil 1. Kritik kontur", "sihirbazdaki tanım; elle yazılmış tanım değil")
        self.assertNotIn("elle", dj["assets"])
        self.assertEqual(dj["goals"][0]["subgoals"], [{"id": "H1", "text": "NG'yi ayırt eder", "bloom": "cozumle"}])
        # İçe alınmış dersin hedefine bağlı bölüm açık yapılamaz: o hedef açık pakette yoktur.
        t = sh.taslak_oku(d)
        t["bolumler"][0]["kademe"] = "acik"
        t["bolumler"][0]["adimlar"][0].pop("board")  # elle görsel ayrı hatadır
        sh.taslak_yaz(d, t)
        hatalar = sh.denetle(d)["hatalar"]
        self.assertEqual(len(hatalar), 1, hatalar)
        self.assertIn("taslağa alınmış dersin şu hedeflerine bağlı: H1.a", hatalar[0])

    def test_dilimler_pakete_girmeyen_bolumu_gostermez(self):
        d, asil = self.elle_yazilmis_ders()
        sh.ders_json_ice_al(d)
        sh.gorsel_onayla(d, "elle")
        sh.bolum_guncelle(d, "ozet", {"kademe": "paylasilmaz"})
        sh.paketle(d, cikis=self.cikis)
        dj = json.loads(self.paket_dosyalari()["fakulte"]["ozel-akut/ders.json"])
        self.assertEqual(([s_["id"] for s_ in dj["sections"]], dj["sessions"][0]["sections"]), (["giris"], ["giris"]))
        self.assertEqual(self.oku(self.kurulu(d, "ders.json"))["sessions"], asil["sessions"])

    def test_taslaga_alinmayan_elle_ders_eskisi_gibi(self):
        d, asil = self.elle_yazilmis_ders()
        r = sh.paketle(d, cikis=self.cikis)
        self.assertEqual(r["elle_kalanlar"], {"not": sh.ELLE_NOTU, "dosyalar": ["ders.json", "gorseller/elle.png"]})
        self.assertEqual(self.oku(self.kurulu(d, "ders.json")), asil)
        for paket, dosyalar in self.paket_dosyalari().items():  # elle yazılmış ders yalnız bu bilgisayarda kalır
            self.assertFalse([n for n in dosyalar if n.endswith(("ders.json", "ders.js", ".png"))], paket)

    def test_denetimden_gecmeyen_ders_ice_alinmaz(self):
        d, asil = self.elle_yazilmis_ders()
        asil["sections"][0]["steps"][0]["board"] = [{"type": "image", "asset": "tanimsiz"}]
        with open(self.kurulu(d, "ders.json"), "w", encoding="utf-8") as f:
            json.dump(asil, f, ensure_ascii=False)
        with self.assertRaises(ValueError) as e:
            sh.ders_json_ice_al(d)
        self.assertIn("tanimsiz", str(e.exception))
        t = sh.taslak_oku(d)
        self.assertEqual((t.get("bolumler", []), t.get("ders_iskeleti")), ([], None))
        self.assertEqual(self.oku(self.kurulu(d, "ders.json")), asil, "dosyaya dokunulmadı")


class YayinDenetimiYeniVeri(unittest.TestCase):
    """yayin_denetimi yeni veriyi de kapsar: taslak, anlatım günlüğü, makaleden görsel, gömülü görsel verisi."""

    def test_hazirlik_verisi_depoya_giremez(self):
        import yayin_denetimi as yd
        for yol in ("veri/anlatim-gunlugu/ozel-akut.json", "anlatim-gunlugu/_derssiz.json", "veri/sihirbaz/akut/taslak.json",
                    "sihirbaz/akut/dosyalar/notlar/not-1/bolumler.json", "sihirbaz/akut/dosyalar/ice-alinan-ders.json",
                    "lessons/x/.paketle-uretilen.json", "yedek/ice-alinan-ders.json"):
            self.assertTrue(yd.hazirlik_verisi_mi(yol), yol)
        for yol in ("tools/sihirbaz.py", "belgeler/sihirbaz.md", "js/sihirbaz.js", "sihirbaz.html", "tools/anlatim_kaydi.py",
                    "sablonlar/ders-taslagi-bos.json", "ornek-dersler/peri/ders.json"):
            self.assertIsNone(yd.hazirlik_verisi_mi(yol), yol)

    def test_makaleden_gorsel_ve_gomulu_veri(self):
        import yayin_denetimi as yd
        d = {"assets": {"s1": {"src": "gorseller/s1.png", "makaleden": {"kaynak": "K1"}}, "acik": {"src": "gorseller/acik.png"}},
             "sections": [{"id": "b", "steps": [{"id": "a", "board": [{"type": "title", "text": "Temiz"}]}]}]}
        e = {"gorseller": {"s2": {"src": "gorseller/s2.png", "makaleden": {"kaynak": "K1"}}}, "cizimler": []}
        kume = {"lessons/x/gorseller/acik.png", "lessons/x/ders.json"}
        self.assertEqual(yd.ders_icerik_sorunlari(d, e, "lessons/x/", kume), [])
        h = yd.ders_icerik_sorunlari(d, e, "lessons/x/", kume | {"lessons/x/gorseller/s1.png", "lessons/x/gorseller/s2.png"})
        self.assertEqual(len(h), 2)
        self.assertTrue(all("Makaleden kesilen görsel" in x for x in h))
        d["sections"][0]["steps"][0]["board"].append({"type": "text", "text": " data:image/png;base64,AAAA"})
        self.assertTrue(any("gömülü" in x for x in yd.ders_icerik_sorunlari(d, {}, "lessons/x/", kume)))
        e["cizimler"] = [{"id": "C1", "tur": "serbest", "komut": {"type": "draw", "shapes": [{"kind": "text", "text": "data:x"}]}}]
        self.assertTrue(any("gömülü" in x for x in yd.ders_icerik_sorunlari({}, e, "lessons/x/", kume)))

    def test_depo_temiz_ve_ornek_ders_gecerli(self):
        import yayin_denetimi as yd
        H, _ = yd.denetle()
        self.assertEqual(H, [])


class SihirbazSayfasi(SunucudaNotOnayi):
    """Sihirbaz sayfası (gerçek sayfa, gerçek sunucu): onay bekleyen not, serbest çizim ve bölüm önerisi."""

    def test_sayfa_ogeleri(self):
        with open(os.path.join(KOK, "sihirbaz.html"), encoding="utf-8") as f:
            html = f.read()
        with open(os.path.join(KOK, "js", "sihirbaz.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn('id="bolumListe"', html)
        self.assertIn('src="js/board.js"', html, "önizleme canlı tahtanın kendi çizicisiyle yapılır")
        for parca in ("Claude ekledi, öğretmen onayı bekliyor", "not_onayla", "cizim_onayla", "bolum_kabul", "bolum_guncelle",
                      "taslaga_al", "Önizledim, onayla", "Yalnız canlı tahtada"):
            self.assertIn(parca, js)
        # Kavramsal çizim (Aşama 7): orman grafiği kartı; önizleme tahtanın kendi şablonuyla.
        self.assertIn('id="ormanEkle"', html)
        self.assertIn('src="js/kavram.js"', html)
        for parca in ("ormanKarti", "template: 'orman-grafigi'", "Kaydediliyor…", "TASLAK_YAZISI"):
            self.assertIn(parca, js)

    def test_tarayicida_alinti_tasiyan_onemli_nokta_bildirimi(self):
        """Kopya denetimi (k5): alıntı taşıyan önemli noktanın altında bölümlerdeki bildirimin aynısı görünür; metin
        kendi sözleriyle yazılınca kalkar. Alıntı taşımayan ögede bildirim yoktur."""
        import tarayici
        if not tarayici.var():
            self.skipTest("Playwright / Chromium yok")
        from playwright.sync_api import sync_playwright
        d = self.taslak()
        sh.not_ekle(d, ("# Gizli\n\n" + IN_GIZLI_CUMLE + ". " + "Ek açıklama cümlesi burada yer alır. " * 10).encode("utf-8"),
                    "gizli.md", "paylasilmaz")
        sh.oge_kaydet(d, "onemli", {"metin": "Nekroz, ağrı ve kanama birlikte görülür."})
        sh.oge_kaydet(d, "onemli", {"metin": IN_GIZLI_CUMLE})
        kok = self.adres.replace("/api/sihirbaz/", "/")
        with sync_playwright() as p:
            b = p.chromium.launch()
            try:
                s = b.new_page(viewport={"width": 1280, "height": 1000})
                s.goto(kok + "sihirbaz.html?ders=akut#a4")
                bildirim = s.locator("#onemliListe li[data-yerel='onemli:N2'] .sh-yerel-oge")
                bildirim.wait_for(state="visible")
                self.assertIn("Yalnız bu bilgisayarda: Bu önemli noktada paylaşılmayan nottan alıntı var; yalnız sizin "
                              "bilgisayarınızda kullanılır, paketlere girmez.", bildirim.inner_text())
                self.assertEqual(s.locator("#onemliListe li[data-yerel='onemli:N1'] .sh-yerel-oge").count(), 0)
                self.assertEqual(s.locator(".sh-yerel-oge").count(), 1)
                # "Yalnız fakülte" nottan alıntı: aynı görünüm, Kemal'in verdiği cümle; "Yalnız bu bilgisayarda" denmez.
                fakulte = s.locator("#onemliListe li[data-yerel='onemli:N1'] .sh-yerel-oge")
                kutu1 = s.locator("#onemliListe li[data-yerel='onemli:N1'] input")
                kutu1.fill(FAKULTE_CUMLESI)
                s.keyboard.press("Tab")
                fakulte.wait_for(state="visible")
                self.assertTrue(fakulte.inner_text().startswith(FAKULTE_NOTU), fakulte.inner_text())
                self.assertEqual(fakulte.get_attribute("data-paket"), "fakulte")
                self.assertEqual(bildirim.get_attribute("data-paket"), "yerel")
                self.assertEqual(fakulte.get_attribute("class"), bildirim.get_attribute("class"), "aynı uyarı görünümü")
                kutu1.fill("Nekroz, ağrı ve kanama birlikte görülür.")
                s.keyboard.press("Tab")
                s.wait_for_function("() => document.querySelectorAll('.sh-yerel-oge').length === 1")
                kutu = s.locator("#onemliListe li[data-yerel='onemli:N2'] input")
                kutu.fill("Kendi sözlerimle yazılmış kısa bir önemli nokta.")
                s.keyboard.press("Tab")
                s.wait_for_function("() => !document.querySelector('.sh-yerel-oge')")
            finally:
                b.close()

    def test_tarayicida_orman_karti_komutun_oteki_alanlarini_korur(self):
        """Kart yalnız veriyi yeniden kurar: komuttaki title gibi alanlar ve (veri değişmediyse) onay yerinde kalır."""
        import tarayici
        if not tarayici.var():
            self.skipTest("Playwright / Chromium yok")
        from playwright.sync_api import sync_playwright
        d = self.taslak()
        komut = dict(json.loads(json.dumps(ORMAN)), title="Örnek başlık (uydurma)")
        komut["veri"].update(log_olcek=True, etkisizlik=1, sol_etiket="Deney lehine")
        sh.oge_kaydet(d, "cizimler", {"tur": "kavram", "baslik": "Eski ad", "komut": komut})
        sh.cizim_onayla(d, "C1")
        kok = self.adres.replace("/api/sihirbaz/", "/")
        with sync_playwright() as p:
            b = p.chromium.launch()
            try:
                s = b.new_page(viewport={"width": 1280, "height": 1000})
                s.goto(kok + "sihirbaz.html?ders=akut#a5")
                kart = s.locator("#cizimListe .sh-kavram")
                kart.wait_for(state="visible")
                self.assertIn("Örnek başlık (uydurma)", kart.locator(".sh-tahta-kap").inner_text())
                kart.get_by_placeholder("Çizimin adı").fill("Yeni ad")
                s.keyboard.press("Tab")
                s.wait_for_function("() => !document.querySelector('#cizimListe .sh-kavram').innerText.includes('Kaydediliyor')")
                c = sh.taslak_oku(d)["cizimler"][0]
                self.assertEqual(c["baslik"], "Yeni ad")
                self.assertEqual(c["komut"], komut, "ad değişince komut aynen kalır (title, log_olcek, etkisizlik dahil)")
                self.assertIn("onay", c, "veri değişmedi: onay düşmez")
                self.assertIn("onaylı", kart.inner_text())
            finally:
                b.close()

    def test_tarayicida_orman_grafigi_karti(self):
        """Gerçek sayfa, gerçek sunucu: ekle → tabloyu doldur (canlı önizleme; alan değişince kaydedilir) → onayla."""
        import tarayici
        if not tarayici.var():
            self.skipTest("Playwright / Chromium yok")
        from playwright.sync_api import sync_playwright
        d = self.taslak()
        t = sh.taslak_oku(d)
        t["kaynaklar"] = [{"id": "ornek-2020", "kisa": "Örnek ve ark. 2020 (uydurma)", "doi": "10.0000/ornek", "rol": "ana"}]
        sh.taslak_yaz(d, t)
        kok = self.adres.replace("/api/sihirbaz/", "/")
        with sync_playwright() as p:
            b = p.chromium.launch()
            try:
                s = b.new_page(viewport={"width": 1280, "height": 1000})
                hatalar = []
                s.on("pageerror", lambda e: hatalar.append(str(e)))
                s.goto(kok + "sihirbaz.html?ders=akut#a5")
                s.wait_for_selector("#ormanEkle")
                s.click("#ormanEkle")
                kart = s.locator("#cizimListe .sh-kavram")
                kart.wait_for(state="visible")
                c = sh.taslak_oku(d)["cizimler"][0]
                self.assertEqual((c["tur"], c["komut"]["template"], c.get("onay")), ("kavram", "orman-grafigi", None))
                onay = kart.get_by_role("button", name="Önizledim, onayla")
                self.assertTrue(onay.is_disabled(), "boş grafik onaylanamaz")
                self.assertIn("Taslak: veriler kaynaktan doğrulanmadı", kart.inner_text())
                # Tabloyu doldur: Türkçe ondalık virgül de kabul edilir; önizleme yazdıkça çizilir.
                satirlar = kart.locator(".sh-veri-tablo tbody tr")
                self.assertEqual(satirlar.count(), 3)
                for i, deger in enumerate((("Örnek A 2001", "0,72", "0,51", "1,02", "40"), ("Örnek B 2004", "0.9", "0.7", "1.16", "60"))):
                    for j, yazi in enumerate(deger):
                        satirlar.nth(i).locator("input").nth(j).fill(yazi)
                kart.get_by_label("Özet etki").fill("0,83")
                kart.get_by_label("Özet alt sınır").fill("0,68")
                kart.get_by_label("Özet üst sınır").type("1,0")
                onizleme = kart.locator(".sh-tahta-kap")
                self.assertEqual(onizleme.locator(".kv-sablon rect").count(), 2, "yazarken önizlenir")
                self.assertIn("0,83 [0,68; 1,00]", onizleme.inner_text())
                self.assertIsNone(sh.taslak_oku(d)["cizimler"][0]["komut"]["veri"]["ozet"]["ust"], "yazılmakta olan alan henüz kaydedilmedi")
                self.assertTrue(onay.is_disabled(), "kaydedilmemiş grafik onaylanamaz")
                kart.get_by_label("Özet üst sınır").type("1")
                self.assertEqual(s.evaluate("() => document.activeElement.getAttribute('aria-label')"), "Özet üst sınır",
                                 "kayıt sırasında kart yeniden kurulmaz: imleç yazılan alanda kalır")
                yazi = onizleme.inner_text()
                for parca in ("Örnek A 2001", "0,72 [0,51; 1,02]", "0,90 [0,70; 1,16]", "Taslak: veriler kaynaktan doğrulanmadı"):
                    self.assertIn(parca, yazi)
                s.keyboard.press("Tab")  # alandan çıkınca kendiliğinden kaydedilir
                s.wait_for_function("() => { const b = [...document.querySelectorAll('#cizimListe .sh-kavram button')]"
                                    ".find((x) => x.textContent === 'Önizledim, onayla'); return b && !b.disabled; }")
                c = sh.taslak_oku(d)["cizimler"][0]
                self.assertEqual(c["komut"]["veri"]["calismalar"], [
                    {"ad": "Örnek A 2001", "etki": 0.72, "alt": 0.51, "ust": 1.02, "agirlik": 40},
                    {"ad": "Örnek B 2004", "etki": 0.9, "alt": 0.7, "ust": 1.16, "agirlik": 60}], "boş satır yazılmaz; virgüllü sayı sayıya çevrilir")
                self.assertEqual(c["komut"]["veri"]["ozet"], {"etki": 0.83, "alt": 0.68, "ust": 1.01})
                self.assertEqual((c["uyarilar"], c.get("onay")), ([], None))
                # Kaynak seçilince taslak notu yerine kaynak satırı; kısa adı program yazar.
                kart.get_by_label("Verinin kaynağı").select_option("ornek-2020")
                kart.get_by_label("Makalenin sayfası").fill("7")
                self.assertIn("Kaynak: Örnek ve ark. 2020 (uydurma), s. 7", kart.locator(".sh-tahta-kap").inner_text())
                self.assertNotIn("Taslak:", kart.locator(".sh-tahta-kap").inner_text())
                s.keyboard.press("Tab")
                s.wait_for_function("() => { const b = [...document.querySelectorAll('#cizimListe .sh-kavram button')]"
                                    ".find((x) => x.textContent === 'Önizledim, onayla'); return b && !b.disabled; }")
                self.assertEqual(sh.taslak_oku(d)["cizimler"][0]["komut"]["veri"]["kaynak"],
                                 {"makale": "ornek-2020", "sayfa": 7, "ad": "Örnek ve ark. 2020 (uydurma)"})
                s.locator("#cizimListe .sh-kavram").get_by_role("button", name="Önizledim, onayla").click()
                s.wait_for_selector("#cizimListe .sh-kavram .sh-onayli")
                self.assertIn("onay", sh.taslak_oku(d)["cizimler"][0])
                # Sorunlu veri: kaydedilir, uyarısı kartta görünür, onay düşer ve yeniden onaylanamaz.
                kart = s.locator("#cizimListe .sh-kavram")
                kart.locator(".sh-veri-tablo tbody tr").nth(0).locator("input").nth(2).fill("2")
                s.keyboard.press("Tab")
                s.wait_for_selector("#cizimListe .sh-kavram .sh-hata")
                c = sh.taslak_oku(d)["cizimler"][0]
                self.assertNotIn("onay", c)
                self.assertIn("alt ≤ etki ≤ ust", s.inner_text("#cizimListe .sh-kavram"))
                self.assertTrue(s.locator("#cizimListe .sh-kavram").get_by_role("button", name="Önizledim, onayla").is_disabled())
                self.assertEqual(hatalar, [])
            finally:
                b.close()

    def test_tarayicida_onay_akisi(self):
        import tarayici
        if not tarayici.var():
            self.skipTest("Playwright / Chromium yok")
        from playwright.sync_api import sync_playwright
        d = self.taslak()
        sh.not_ekle(d, ClaudeunEkledigiNot.NOT2, "claude.md", "acik", ekleyen="claude")
        sh.oge_kaydet(d, "cizimler", {"tur": "serbest", "baslik": "Akış", "komut": SERBEST})
        sh.bolum_onerisi_yaz(d, "Cep oluşumu", ADIMLAR, ["H1"])
        kok = self.adres.replace("/api/sihirbaz/", "/")
        with sync_playwright() as p:
            b = p.chromium.launch()
            try:
                s = b.new_page(viewport={"width": 1280, "height": 900})
                hatalar = []
                s.on("pageerror", lambda e: hatalar.append(str(e)))
                # 3. adım: not onay bekliyor; kademe seçilmeden Onayla kapalı.
                s.goto(kok + "sihirbaz.html?ders=akut#a3")
                s.wait_for_selector(".sh-bekleyen-not")
                self.assertIn("Claude ekledi, öğretmen onayı bekliyor", s.inner_text(".sh-bekleyen-not"))
                onay = s.locator(".sh-bekleyen-not button.primary")
                self.assertTrue(onay.is_disabled())
                s.select_option(".sh-bekleyen-not .sh-onay-kutu select", "fakulte")
                onay.click()
                s.wait_for_selector(".sh-bekleyen-not", state="detached")
                n = sh.taslak_oku(d)["notlar"][1]
                self.assertEqual((n["kademe"], n.get("onay_bekliyor")), ("fakulte", None))
                # 5. adım: serbest çizim küçük tahtada çizilir; onaylanır.
                s.goto(kok + "sihirbaz.html?ders=akut#a5")
                s.reload()
                s.wait_for_selector("#cizimListe .sh-tahta-kap svg")
                self.assertIn("Alveol kemiği", s.inner_text("#cizimListe .sh-tahta-kap"))
                s.click("#cizimListe button.primary")
                s.wait_for_selector("#cizimListe .sh-onayli")
                self.assertIn("onay", sh.taslak_oku(d)["cizimler"][0])
                # 8. adım: bölüm önerisi; bütün adımlar görülmeden onaylanamaz; yalnız canlı adım işaretli.
                s.goto(kok + "sihirbaz.html?ders=akut#a8")
                s.reload()
                kart = s.locator("#oneriListe .sh-bolum")
                kart.wait_for(state="visible")
                onay = kart.locator("button.primary")
                self.assertTrue(onay.is_disabled())
                self.assertIn("Cep oluşumu", kart.locator(".sh-tahta-kap").inner_text())
                kart.locator("textarea").fill("Öğretmenin düzelttiği cümle.")
                kart.get_by_label("Sonraki adım").click()
                self.assertIn("Yalnız canlı tahtada", kart.inner_text())
                self.assertFalse(onay.is_disabled())
                onay.click()
                s.wait_for_selector("#bolumListe .sh-bolum")
                t = sh.taslak_oku(d)
                self.assertEqual([(x["id"], x["adimlar"][0]["say"]) for x in t["bolumler"]], [("B1", "Öğretmenin düzelttiği cümle.")])
                self.assertEqual(t["oneriler"]["bolumler"], [])
                self.assertEqual(hatalar, [])
            finally:
                b.close()


if __name__ == "__main__":
    unittest.main()


IN_MAKALE_CUMLESI = ("Peri-implant soft tissue contour was evaluated in forty patients over a period of twelve months and the "
                  "critical contour showed a strong association with mucosal recession in the anterior maxilla region overall")
IN_GIZLI_CUMLE = ("Bu cümle yalnız hocanın kendi gizli notunda geçer ve hiçbir paylaşılan pakete kesinlikle girmemesi gereken "
               "çok özel bir klinik deneyim cümlesidir")
IN_MAKALE_BASLIGI = "The pink esthetic score and the critical contour of peri-implant soft tissue in the anterior maxilla"


class KopyaDenetimiTemeli(Temel):
    """Bağımsız incelemenin denemesi (gizlilik.py): açık notlu taslak, "Hiç paylaşılmaz" bir not, makalenin bu
    bilgisayardaki metni (kurulu dersin makale-metin klasörü)."""
    bolum, kurulu, oku = PaketteBolumler.bolum, PaketteBolumler.kurulu, PaketteBolumler.oku

    def taslak(self, ders="akut", notlu=True):
        d = Temel.taslak(self, ders, notlu)
        sh.oge_kaydet(d, "kaynaklar", {"id": "K1", "kisa": "Su 2010", "doi": "10.1000/k1", "baslik": "Kontur", "rol": "ana"})
        sh.oge_kaydet(d, "gorseller", {"id": "sekil1", "baslik": "Şekil 1", "aciklama": "Kritik kontur",
                                       "makaleden": {"kaynak": "K1", "sayfa": 3, "bolge": [0.1, 0.1, 0.9, 0.5]}})
        sh.not_ekle(d, ("# Gizli\n\n" + IN_GIZLI_CUMLE + ". " + "Ek açıklama cümlesi burada yer alır. " * 10).encode("utf-8"),
                    "gizli.md", "paylasilmaz")
        t = sh.taslak_oku(d)
        t["kaynaklar"][0].update(baslik=IN_MAKALE_BASLIGI, atif="Su H. " + IN_MAKALE_BASLIGI + ". Dergi 2010;30:335.")
        sh.taslak_yaz(d, t)
        sh.paketle(d, cikis=self.cikis)  # ders bu bilgisayara kurulur
        os.makedirs(self.kurulu(d, "makale-metin", "K1"))
        with open(self.kurulu(d, "makale-metin", "K1", "sayfa-01.txt"), "w", encoding="utf-8") as f:
            f.write(IN_MAKALE_BASLIGI + "\n\n" + IN_MAKALE_CUMLESI + ".")
        return d

    def taslaga_bolum_koy(self, d, board, kademe="acik", say="Makalenin bulgusuna bakalım."):
        """Onay kapısından geçmeden taslağa onaylı bölüm yazar (eski bir taslak ya da elle düzenlenmiş dosya gibi)."""
        t = sh.taslak_oku(d)
        t["bolumler"] = [{"id": "B1", "baslik": "Bulgu", "kademe": kademe, "hedefler": ["H1"], "kaynak": "canli",
                          "onay": {"tarih": "2026-11-29 10:00"},
                          "adimlar": [{"id": "B1-a1", "say": say, "board": board}]}]
        sh.taslak_yaz(d, t)

    def hicbir_yerde_yok_pakette(self, *metinler):
        for metin in metinler:
            for paket, dosyalar in self.paket_dosyalari().items():
                self.assertEqual([n for n, v in dosyalar.items() if metin.encode("utf-8") in v], [], paket)

    def yerelde_var(self, d, metin):
        """Öğretmenin bu bilgisayardaki dersinde (ders.json ya da egitmen.json) metin duruyor mu?"""
        for ad in ("ders.json", "egitmen.json"):
            if os.path.exists(self.kurulu(d, ad)):
                with open(self.kurulu(d, ad), encoding="utf-8") as f:
                    if metin in f.read():
                        return True
        return False


class KaynakEtiketi(KopyaDenetimiTemeli):
    """İnceleme K1: kaynak etiketinin (📄 düğmesi) yazısı kopya denetiminden muaf değildir ve kısa bir künyedir.
    Kemal, 29 Kasım: alıntı taşıyan bölüm engellenmez; öğretmenin bilgisayarında kalır, hiçbir pakete girmez."""

    def test_incelemenin_denemesi_etiketteki_alinti_hicbir_pakete_girmez(self):
        d = self.taslak()
        board = [{"type": "image", "asset": "sekil1"},
                 {"type": "kaynak", "makale": "K1", "sayfa": 1, "text": "Su 2010, s. 1: " + IN_MAKALE_CUMLESI},
                 {"type": "kaynak", "text": IN_GIZLI_CUMLE}]
        # Öneri yazılır ve öğretmen onaylar (kendi bilgisayarında kullanacak); önizlemede bildirim görünür.
        x = sh.bolum_onerisi_yaz(d, "Bulgu", [{"id": "a1", "say": "Makalenin bulgusuna bakalım.", "board": board}], ["H1"])
        self.assertEqual(x["yerel"]["not"], "Bu bölümde makaleden ve paylaşılmayan nottan alıntı var; yalnız sizin bilgisayarınızda "
                                            "kullanılır, paketlere girmez.")
        b = sh.bolum_kabul(d, x["oneri_id"], {"kademe": "acik"})
        self.assertEqual(len(b["yerel"]["nedenler"]), 3, b["yerel"])
        uyarilar = yerel_uyarilari(d)
        self.assertEqual(len(uyarilar), 1)
        for parca in ("Bölüm B1 (Bulgu): Bu bölümde makaleden ve paylaşılmayan nottan alıntı var", "\"gizli.md\" notundan",
                      "makalenin metninden (K1)", "kaynak etiketi 225 karakter (en çok 120)"):
            self.assertIn(parca, uyarilar[0])
        r = sh.paketle(d, cikis=self.cikis)
        self.assertEqual(r["yerel_kalanlar"], ["Bölüm B1 (Bulgu): Bu bölümde makaleden ve paylaşılmayan nottan alıntı var; yalnız "
                                               "sizin bilgisayarınızda kullanılır, paketlere girmez."])
        # Paketlerde (açık, fakülte) metin de bölüm de yok; öğretmenin kendi dersinde bölüm duruyor.
        for metin in ("critical contour showed a strong association", "hocanın kendi gizli notunda"):
            for paket, dosyalar in self.paket_dosyalari().items():
                self.assertEqual([n for n, v in dosyalar.items() if metin.encode("utf-8") in v], [], paket)
        for paket, dosyalar in self.paket_dosyalari().items():
            self.assertFalse([n for n in dosyalar if n.endswith(("ders.json", "ders.js"))], paket)
        kurulu = self.oku(self.kurulu(d, "ders.json"))
        self.assertEqual(kurulu["sections"][0]["steps"][0]["board"][1]["text"], "Su 2010, s. 1: " + IN_MAKALE_CUMLESI)
        # Öğrencinin bilgisayarı: fakülte paketi kurulur, arşive kaldırılır; arşivde de metin yok.
        import ders_sonu
        ogrenci = os.path.join(self.tmp.name, "ogrenci")
        os.makedirs(os.path.join(ogrenci, "lessons"))
        ders_paketi.KOK = ogrenci
        try:
            ders_paketi.yukle(os.path.join(self.cikis, "akut-fakulte.zip"), surum_denetimi=False)
            arsiv = ders_sonu.arsivle("ozel-akut", cikis=os.path.join(self.tmp.name, "arsiv"))
        finally:
            ders_paketi.KOK = self.kok
        with zipfile.ZipFile(arsiv["dosya"]) as z:
            icerik = b"".join(z.read(n) for n in z.namelist())
        self.assertNotIn(b"critical contour showed a strong association", icerik)
        self.assertNotIn("hocanın kendi gizli notunda".encode("utf-8"), icerik)

    def test_yalniz_uzun_etiket_de_bolumu_yerelde_birakir(self):
        d = self.taslak()
        x = sh.bolum_onerisi_yaz(d, "Bulgu", [{"id": "a1", "say": "Bakalım.", "board": [{"type": "kaynak", "text": "k" * 121}]}], ["H1"])
        b = sh.bolum_kabul(d, x["oneri_id"], {"kademe": "acik"})
        self.assertEqual(b["yerel"]["not"], "Bu bölümde kaynak etiketi çok uzun (121 karakter; en çok 120); yalnız sizin "
                         "bilgisayarınızda kullanılır, paketlere girmez. Etikete yalnız kısa künye yazılır (ör. 'Su ve ark. 2010, s. 8').")
        sh.paketle(d, cikis=self.cikis)
        self.assertNotIn("akut/ders.json", self.paket_dosyalari()["acik"])
        # Etiket kısaltılınca (sınırın içindeki künye) bölüm pakete girer.
        t = sh.taslak_oku(d)
        t["bolumler"][0]["adimlar"][0]["board"][0]["text"] = "k" * 120
        sh.taslak_yaz(d, t)
        self.assertEqual(yerel_uyarilari(d), [])
        r = sh.paketle(d, cikis=self.cikis)
        self.assertNotIn("yerel_kalanlar", r)
        self.assertIn("akut/ders.json", self.paket_dosyalari()["acik"])

    def test_kisa_etiketteki_alinti_da_yakalanir(self):
        # 120 karakterin altında kalan etiket de aynen alıntı taşıyabilir: not ve makale metniyle karşılaştırılır.
        d = self.taslak()
        makaleden = "Su 2010: " + " ".join(IN_MAKALE_CUMLESI.split()[14:27])
        nottan = " ".join(IN_GIZLI_CUMLE.split()[2:14])
        for etiket in (makaleden, nottan):
            self.assertLessEqual(len(etiket), 120)
        self.taslaga_bolum_koy(d, [{"type": "kaynak", "makale": "K1", "sayfa": 1, "text": makaleden}])
        uyarilar = yerel_uyarilari(d)
        self.assertEqual(len(uyarilar), 1, uyarilar)
        self.assertIn("makalenin metninden (K1) uzun bir parçayı aynen içeriyor", uyarilar[0])
        for kademe in ("acik", "fakulte"):
            self.taslaga_bolum_koy(d, [{"type": "kaynak", "text": nottan}], kademe)
            uyarilar = yerel_uyarilari(d)
            self.assertEqual(len(uyarilar), 1, uyarilar)
            self.assertIn("'Hiç paylaşılmaz' kademesindeki \"gizli.md\" notundan uzun bir parçayı aynen içeriyor", uyarilar[0])
            sh.paketle(d, cikis=self.cikis)
            self.hicbir_yerde_yok_pakette(nottan)
        self.taslaga_bolum_koy(d, [{"type": "kaynak", "text": nottan}], "paylasilmaz")
        self.assertEqual(yerel_uyarilari(d), [], "'Hiç paylaşılmaz' bölüm zaten bu bilgisayardan çıkmaz")

    def test_onay_bekleyen_claude_notundan_etiket(self):
        d = self.taslak()
        cumle = "Claude'un eklediği notta geçen ve öğretmenin henüz görüp onaylamadığı uzunca bir cümle burada durur"
        sh.not_ekle(d, ("# Claude\n\n" + cumle + ". " + "Dolgu cümlesi burada yer alır. " * 12).encode("utf-8"),
                    "claude.md", "acik", ekleyen="claude")
        self.taslaga_bolum_koy(d, [{"type": "kaynak", "text": cumle}])
        uyarilar = yerel_uyarilari(d)
        self.assertEqual(len(uyarilar), 1, uyarilar)
        self.assertIn("onayınızı bekleyen \"claude.md\" notundan", uyarilar[0])
        sh.paketle(d, cikis=self.cikis)
        self.hicbir_yerde_yok_pakette(cumle)

    def test_kunye_etiketi_yanlis_alarm_vermez(self):
        # Makalenin başlığı 1. sayfada da geçer; etikette künye, DOI ve yayınevi adı olağandır.
        d = self.taslak()
        self.bolum(d, kademe="acik", adimlar=[
            {"id": "a1", "say": "Bugünkü makalemiz: " + IN_MAKALE_BASLIGI + ".",
             "board": [{"type": "kaynak", "makale": "K1", "sayfa": 1, "text": "Su 2010. " + IN_MAKALE_BASLIGI},
                       {"type": "kaynak", "text": "Su 2010, doi 10.1000/k1, Quintessence, s. 3"}]}])
        self.assertEqual(yerel_uyarilari(d), [])
        r = sh.paketle(d, cikis=self.cikis)
        self.assertNotIn("yerel_kalanlar", r)
        self.assertIn(IN_MAKALE_BASLIGI.encode("utf-8"), self.paket_dosyalari()["acik"]["akut/ders.json"])


class ParcaliAlinti(KopyaDenetimiTemeli):
    """İnceleme Ö1: şekillere, maddelere bölünmüş alıntı kopya denetiminden kaçamaz; olağan anlatım yanlış alarm vermez."""

    def cizim(self, d, komut, baslik="Bulgu"):
        sh.oge_kaydet(d, "cizimler", {"tur": "serbest", "baslik": baslik, "komut": komut})
        cid = sh.taslak_oku(d)["cizimler"][-1]["id"]
        sh.cizim_onayla(d, cid)
        return cid

    def cizim_hatalari(self, d, komut):
        t = sh.taslak_oku(d)
        t["cizimler"] = []
        sh.taslak_yaz(d, t)
        self.cizim(d, komut)
        return yerel_uyarilari(d)

    @staticmethod
    def beserli(cumle):
        k = cumle.split()
        return [" ".join(k[i * 5:(i + 1) * 5]) for i in range(len(k) // 5)]

    def test_incelemenin_denemesi_beser_sozcuklu_sekillere_bolunmus_alinti(self):
        d = self.taslak()
        sekiller = [{"kind": "text", "x": 10, "y": 10 + 8 * i, "text": p} for i, p in enumerate(self.beserli(IN_MAKALE_CUMLESI))]
        hatalar = self.cizim_hatalari(d, {"type": "draw", "shapes": sekiller})
        self.assertEqual(len(hatalar), 1, hatalar)
        self.assertIn("makalenin metninden (K1) uzun bir parçayı aynen içeriyor", hatalar[0])
        self.assertIn("Çizim C1 (Bulgu): Bu çizimde makaleden alıntı var; yalnız sizin bilgisayarınızda kullanılır, paketlere girmez.",
                      hatalar[0])
        r = sh.paketle(d, cikis=self.cikis)
        self.assertEqual(len(r["yerel_kalanlar"]), 1)
        self.hicbir_yerde_yok_pakette("soft tissue contour was")
        self.assertTrue(self.yerelde_var(d, "soft tissue contour was"), "öğretmenin kendi dersinde çizim durur")

    def test_kimlikli_renkli_kutulara_bolunmus_alinti(self):
        # Araya giren yapı alanları (id, kind, renk, hizalama) parçaları birbirinden koparmaz.
        d = self.taslak()
        sekiller = [{"kind": "kutu", "id": "kutu-%d" % i, "x": 5, "y": 5 + 12 * i, "w": 120, "color": "accent", "align": "left",
                     "text": p} for i, p in enumerate(self.beserli(IN_MAKALE_CUMLESI))]
        hatalar = self.cizim_hatalari(d, {"type": "draw", "title": "Bulgu", "shapes": sekiller})
        self.assertTrue(any("aynen içeriyor" in x for x in hatalar), hatalar)

    def test_sirasi_karistirilmis_parcalar(self):
        # Parçalar ters sırayla yazılınca art arda on sözcük kalmaz; adımdaki parçaların toplamı sayılır.
        d = self.taslak()
        sekiller = [{"kind": "text", "x": 10, "y": 10 + 8 * i, "text": p}
                    for i, p in enumerate(reversed(self.beserli(IN_MAKALE_CUMLESI)))]
        hatalar = self.cizim_hatalari(d, {"type": "draw", "shapes": sekiller})
        self.assertEqual(len(hatalar), 1, hatalar)
        self.assertIn("makalenin metninden (K1) parçalara bölünmüş bir alıntı taşıyor (aynı adımda toplam", hatalar[0])

    def test_bolumde_maddelere_tabloya_ve_adimlara_bolunmus_alinti(self):
        d = self.taslak()
        p = self.beserli(IN_GIZLI_CUMLE)
        self.assertGreaterEqual(len(p), 4)
        for board in ([{"type": "bullets", "title": "Not", "items": p}],
                      [{"type": "table", "headers": ["A", "B"], "rows": [p[0:2], p[2:4]]}],
                      [{"type": "text", "text": p[0], "style": "key"}, {"type": "point", "text": p[1]},
                       {"type": "draw", "shapes": [{"kind": "text", "x": 1, "y": 1, "text": p[2], "anchor": "start"}]}]):
            self.taslaga_bolum_koy(d, board, "fakulte", say="")
            hatalar = yerel_uyarilari(d)
            self.assertEqual(len(hatalar), 1, (board, hatalar))
            self.assertIn("\"gizli.md\" notundan uzun bir parçayı aynen içeriyor", hatalar[0])
        # Ardışık adımlara bölünmüş alıntı da okuma sırasıyla birleşir.
        t = sh.taslak_oku(d)
        t["bolumler"][0]["adimlar"] = [{"id": "B1-a%d" % i, "board": [{"type": "text", "text": x}]} for i, x in enumerate(p, 1)]
        sh.taslak_yaz(d, t)
        self.assertTrue(any("aynen içeriyor" in x for x in yerel_uyarilari(d)))

    def test_yapi_alanina_yazilmis_alinti(self):
        # Kimlik gibi öğrenciye görünmeyen alan da dosyada durur: tek başına aranır.
        d = self.taslak()
        hatalar = self.cizim_hatalari(d, {"type": "draw", "shapes": [
            {"kind": "rect", "id": IN_MAKALE_CUMLESI, "x": 1, "y": 1, "w": 5, "h": 5}]})
        self.assertTrue(any("makalenin metninden" in x for x in hatalar), hatalar)

    def test_ingilizce_makaleyi_anlatan_turkce_bolum_yanlis_alarm_vermez(self):
        d = self.taslak()
        with open(self.kurulu(d, "makale-metin", "K1", "sayfa-02.txt"), "w", encoding="utf-8") as f:
            f.write("Bleeding on probing was recorded at six sites per implant. Probing depth of 5 mm or more with bleeding "
                    "on probing was defined as disease. IL-1β, IL-6, IL-12 and TNF-α levels were measured at baseline, "
                    "3, 6 and 12 months. The pink esthetic score (PES) ranged from 0 to 14.")
        self.bolum(d, "Yumuşak doku konturu", kademe="acik", adimlar=[
            {"id": "a1", "say": "Su ve arkadaşları kırk hastada peri-implant yumuşak doku konturunu on iki ay izledi. Yazarların "
                                "deyişiyle kritik kontur 'showed a strong association with mucosal recession', yani dişeti "
                                "çekilmesiyle güçlü biçimde ilişkiliydi.",
             "board": [{"type": "title", "text": "Kritik kontur", "subtitle": IN_MAKALE_BASLIGI},
                       {"type": "bullets", "title": "Yöntem", "items": ["40 hasta, 12 ay", "Bleeding on probing (BOP): implant başına altı bölge",
                                                                       "Hastalık: PD ≥ 5 mm ve BOP"]},
                       {"type": "kaynak", "makale": "K1", "sayfa": 1, "text": "Su 2010, s. 1"}]},
            {"id": "a2", "say": "Ölçülen sitokinler şunlardı: IL-1β, IL-6, IL-12 ve TNF-α; ölçümler başlangıçta, 3, 6 ve 12. ayda "
                                "yapıldı. Pembe estetik skor sıfır ile on dört arasında değişir.",
             "board": [{"type": "table", "headers": ["Sitokin", "Zaman"], "rows": [["IL-1β, IL-6, IL-12, TNF-α", "0, 3, 6, 12 ay"]]},
                       {"type": "draw", "shapes": [{"kind": "kutu", "x": 5, "y": 5, "w": 80, "text": "Pink esthetic score (PES): 0–14"},
                                                   {"kind": "text", "x": 5, "y": 40, "text": "anterior maxilla"}]}]}])
        self.assertEqual(sh.denetle(d)["hatalar"], [])
        self.assertEqual(yerel_uyarilari(d), [])

    def test_kendi_kapali_notundan_turetilmis_anlatim_yanlis_alarm_vermez(self):
        # Öğretmen "Hiç paylaşılmaz" notundaki konuyu kendi sözleriyle anlatır: terimler ve kısa bir tanım ortak olabilir.
        d = self.taslak()
        sh.not_ekle(d, ("# Periodontal cep\n\nPeriodontal cep, dişeti oluğunun patolojik olarak derinleşmesidir. Cep derinliği "
                        "periodontal sond ile altı bölgeden ölçülür ve sondlamada kanama ayrıca kaydedilir. Dört milimetre ve "
                        "üzerindeki cepler sondlamada kanama ile birlikte ise aktif hastalık lehine yorumlanır. Klinik ataşman "
                        "kaybı mine sement sınırından cep tabanına kadar ölçülür. " + "Ek açıklama burada yer alır. " * 8
                        ).encode("utf-8"), "cep.md", "paylasilmaz")
        self.bolum(d, "Periodontal cep", kademe="acik", adimlar=[
            {"id": "a1", "say": "Periodontal cep, dişeti oluğunun patolojik olarak derinleşmesidir. Bunu nasıl ölçeriz? Periodontal "
                                "sondu dişin çevresinde altı bölgede gezdiririz; her bölgede hem derinliği hem de sondlamada "
                                "kanama olup olmadığını not ederiz.",
             "board": [{"type": "term", "term": "Periodontal cep", "definition": "Dişeti oluğunun patolojik derinleşmesi"},
                       {"type": "bullets", "items": ["Altı bölgeden ölçüm", "Sondlamada kanama", "Klinik ataşman kaybı"]}]},
            {"id": "a2", "say": "Dört milimetre ve üzerindeki cepte kanama da varsa hastalığın aktif olduğunu düşünürüz. Ataşman "
                                "kaybını ise mine sement sınırından cebin tabanına kadar ölçeriz."}])
        self.assertEqual(sh.denetle(d)["hatalar"], [])
        self.assertEqual(yerel_uyarilari(d), [])
        self.assertNotIn("yerel", sh.taslak_oku(d)["bolumler"][0])


class ListeOgelerindeKopyaDenetimi(KopyaDenetimiTemeli):
    """İnceleme k5 (Kemal, 29 Kasım: "Aynı kural uygulansın"): önemli noktalar, dikkat edilecekler, yanılgılar, sorular
    (metin, seçenekler, örnek cevap, rubrik, gerekçe) ve şablon çiziminin başlığı ile tarifi de kopya denetiminden geçer.
    Alıntı taşıyan öge öğretmenin bilgisayarındaki derste kalır, hiçbir pakete (açık, fakülte) girmez; ötekiler eskisi
    gibi paketlenir."""
    TEMIZ = "Kendi sözlerimle yazdığım kısa ve temiz bir madde"
    GIZLI, MAKALE = "hocanın kendi gizli notunda", "critical contour showed a strong association"

    def egitmen(self, paket, d="akut"):
        ad = ("%s/egitmen.json" % d) if paket == "acik" else ("ozel-%s/egitmen.json" % d)
        return json.loads(self.paket_dosyalari(d)[paket][ad].decode("utf-8"))

    def dene(self, liste, alintili, temiz, alan, ad, yer, kaynak="paylaşılmayan nottan", iz=GIZLI):
        """alintili öge yalnız kurulu derste; temiz öge her yerde. Döner: (taslak adı, Paketle sonucu)."""
        d = self.taslak()
        sh.oge_kaydet(d, liste, temiz)
        sh.oge_kaydet(d, liste, alintili)
        kimlik = sh.taslak_oku(d)[liste][-1]["id"]
        uyarilar = yerel_uyarilari(d)
        self.assertEqual(len(uyarilar), 1, uyarilar)
        bildirim = "Bu %s %s alıntı var; yalnız sizin bilgisayarınızda kullanılır, paketlere girmez." % (yer, kaynak)
        self.assertTrue(uyarilar[0].startswith("%s %s (" % (ad, kimlik)), uyarilar[0])
        self.assertIn(bildirim, uyarilar[0])
        y = sh.denetle(d)["yerel_kalanlar"]
        self.assertEqual([(x["tur"], x["id"], x["not"]) for x in y], [(liste, kimlik, bildirim)])
        r = sh.paketle(d, cikis=self.cikis)
        self.assertEqual(len(r["yerel_kalanlar"]), 1)
        self.assertTrue(r["yerel_kalanlar"][0].startswith("%s %s (" % (ad, kimlik)) and r["yerel_kalanlar"][0].endswith(bildirim),
                        r["yerel_kalanlar"])
        self.hicbir_yerde_yok_pakette(iz)
        self.assertTrue(self.yerelde_var(d, iz), "alıntı taşıyan öge öğretmenin kendi dersinde durur")
        for paket in ("acik", "fakulte"):
            kimlikler = [x.get("id") for x in self.egitmen(paket).get(alan) or []]
            self.assertNotIn(kimlik, kimlikler, paket)
        kurulu = [x.get("id") for x in self.oku(self.kurulu(d, "egitmen.json"))[alan]]
        self.assertIn(kimlik, kurulu)
        return d, r

    def test_onemli_nokta(self):
        self.dene("onemli", {"metin": IN_GIZLI_CUMLE}, {"metin": self.TEMIZ}, "onemliNoktalar", "Önemli nokta", "önemli noktada")
        for paket in ("acik", "fakulte"):
            self.assertEqual(self.egitmen(paket)["onemliNoktalar"], [{"id": "N1", "metin": self.TEMIZ}])

    def test_onemli_noktada_makale_metni(self):
        self.dene("onemli", {"metin": IN_MAKALE_CUMLESI}, {"metin": self.TEMIZ}, "onemliNoktalar", "Önemli nokta",
                  "önemli noktada", kaynak="makaleden", iz=self.MAKALE)

    def test_dikkat_edilecek(self):
        self.dene("dikkat", {"metin": IN_GIZLI_CUMLE}, {"metin": self.TEMIZ}, "ogretmenNotlari", "Dikkat edilecek",
                  "dikkat edilecek notta")
        for paket in ("acik", "fakulte"):
            self.assertEqual(self.egitmen(paket)["ogretmenNotlari"], [{"id": "D1", "kural": self.TEMIZ}])

    def test_yanilgi(self):
        self.dene("yanilgilar", {"metin": IN_MAKALE_CUMLESI, "hedef": "H1"}, {"metin": self.TEMIZ}, "yanilgilar", "Yanılgı",
                  "yanılgıda", kaynak="makaleden", iz=self.MAKALE)
        for paket in ("acik", "fakulte"):
            self.assertEqual(self.egitmen(paket)["yanilgilar"], [{"id": "Y1", "hedef": None, "metin": self.TEMIZ}])

    def test_sorunun_metni(self):
        temiz = {"metin": "NG'nin üç bulgusu nedir?", "tur": "acik", "kademe": "acik", "ornek_cevap": "Nekroz, ağrı, kanama."}
        self.dene("sorular", {"metin": IN_GIZLI_CUMLE + " Neden?", "tur": "acik", "kademe": "acik"}, temiz, "soruBankasi",
                  "Soru", "soruda")
        for paket in ("acik", "fakulte"):
            self.assertEqual(self.egitmen(paket)["soruBankasi"], [dict({k: v for k, v in temiz.items() if k != "kademe"}, id="S1")])

    def test_acik_uclu_sorunun_ornek_cevabi(self):
        self.dene("sorular", {"metin": "Makalenin ana bulgusu nedir?", "tur": "acik", "kademe": "fakulte",
                              "ornek_cevap": IN_MAKALE_CUMLESI},
                  {"metin": "NG'nin üç bulgusu nedir?", "tur": "acik", "kademe": "fakulte"}, "soruBankasi", "Soru", "soruda",
                  kaynak="makaleden", iz=self.MAKALE)

    def test_sorunun_rubrigi_secenekleri_ve_gerekcesi(self):
        # Soru bankasına sorunun bütün alanları gider: hangisinde alıntı olursa olsun soru yerelde kalır.
        k = IN_GIZLI_CUMLE.split()
        for i, ek in enumerate(({"rubrik": [{"olcut": IN_GIZLI_CUMLE, "zorunlu": True}]},
                                {"tur": "secmeli", "secenekler": [IN_GIZLI_CUMLE, "Kısa seçenek"], "dogru": 1},
                                {"gerekce": IN_GIZLI_CUMLE},
                                # alanlara bölünmüş alıntı: metin + örnek cevap birlikte okunur
                                {"metin": " ".join(k[:9]), "ornek_cevap": " ".join(k[9:])},
                                {"ipucu_yeni_alan": IN_GIZLI_CUMLE})):
            with self.subTest(ek=list(ek)):
                d = "soru%d" % i
                self.taslak(d)
                sh.oge_kaydet(d, "sorular", dict({"metin": "Soru metni?", "tur": "acik", "kademe": "acik"}, **ek))
                self.assertEqual(len(yerel_uyarilari(d)), 1)
                r = sh.paketle(d, cikis=self.cikis)
                self.assertEqual(len(r["yerel_kalanlar"]), 1)
                for paket in ("acik", "fakulte"):
                    self.assertEqual(self.egitmen(paket, d)["soruBankasi"], [])
                    for ad, v in self.paket_dosyalari(d)[paket].items():
                        self.assertNotIn("gizli notunda".encode("utf-8"), v, ad)
                self.assertEqual(len(self.oku(self.kurulu(d, "egitmen.json"))["soruBankasi"]), 1)

    def test_sablon_ciziminin_tarifi(self):
        self.dene("cizimler", {"sablon": "dis", "varyant": "saglikli", "baslik": "Kontur", "tarif": IN_MAKALE_CUMLESI},
                  {"sablon": "dis", "varyant": "saglikli", "baslik": "Sağlıklı diş", "tarif": "Dişetini göster."}, "cizimler",
                  "Çizim", "çizimde", kaynak="makaleden", iz=self.MAKALE)

    def test_sorunun_kademesi_notunkiyle_ayniysa_pakete_girer(self):
        # "Yalnız fakülte" nottan alınan soru: "Yalnız fakülte" ise fakülte paketine girer (not da orada); "Herkese açık"
        # ise yerelde kalır. Kademesiz ögeler (önemli nokta...) her pakete girdiği için "Herkese açık" gibi denetlenir.
        d = self.taslak()
        cumle = "Mekanik temizlik ve ağız gargarası ilk basamaktır. " + " ".join(UZUN.split()[:12])
        sh.oge_kaydet(d, "sorular", {"metin": cumle, "tur": "acik", "kademe": "fakulte"})
        self.assertEqual(yerel_uyarilari(d), [])
        r = sh.paketle(d, cikis=self.cikis)
        self.assertNotIn("yerel_kalanlar", r)
        self.assertEqual(len(self.egitmen("fakulte")["soruBankasi"]), 1)
        self.assertEqual(self.egitmen("acik")["soruBankasi"], [])
        # "Herkese açık" soru notun kademesini alır: fakülte paketine girer, açık pakete girmez (yerelde kalmaz).
        sh.oge_kaydet(d, "sorular", {"id": "S1", "kademe": "acik"})
        self.assertEqual(yerel_uyarilari(d), [])
        u = fakulte_uyarilari(d)
        self.assertEqual(len(u), 1)
        self.assertIn("ya da paylaşım kademesini notunkiyle aynı yapın", u[0])  # sorunun kademe seçimi var
        r = sh.paketle(d, cikis=self.cikis)
        self.assertNotIn("yerel_kalanlar", r)
        self.assertEqual(len(r["fakulte_kalanlar"]), 1)
        self.assertEqual(len(self.egitmen("fakulte")["soruBankasi"]), 1)
        self.assertEqual(self.egitmen("acik")["soruBankasi"], [])
        sh.oge_kaydet(d, "sorular", {"id": "S1", "kademe": "paylasilmaz"})  # zaten hiçbir pakete girmez: bildirim yok
        self.assertEqual(yerel_uyarilari(d) + fakulte_uyarilari(d), [])

    def test_fakulte_notundan_alinti_fakulte_paketine_girer_acik_pakete_girmez(self):
        """Kemal, 29 Kasım: öğretmenin kendi notu, seçtiği kademeyi taşır. Tek alıntısı "Yalnız fakülte" bir nottan
        olan öge fakülte paketine ve bu bilgisayardaki derse girer; açık pakete girmez."""
        d = self.taslak()
        sh.oge_kaydet(d, "onemli", {"metin": self.TEMIZ})
        sh.oge_kaydet(d, "onemli", {"metin": FAKULTE_CUMLESI})
        sh.oge_kaydet(d, "dikkat", {"metin": FAKULTE_CUMLESI})
        sh.oge_kaydet(d, "yanilgilar", {"metin": FAKULTE_CUMLESI, "hedef": "H1"})
        sh.oge_kaydet(d, "sorular", {"metin": "Tedavinin ilk basamağı nedir?", "tur": "acik", "kademe": "acik",
                                     "ornek_cevap": FAKULTE_CUMLESI})
        sh.oge_kaydet(d, "cizimler", {"sablon": "dis", "varyant": "saglikli", "baslik": "Temizlik", "tarif": FAKULTE_CUMLESI})
        self.assertEqual(yerel_uyarilari(d), [])
        r = sh.denetle(d)
        self.assertNotIn("yerel_kalanlar", r)
        self.assertEqual([(x["tur"], x["id"], x["paket"], x["not"]) for x in r["fakulte_kalanlar"]],
                         [(liste, kimlik, "fakulte", FAKULTE_NOTU) for liste, kimlik in
                          (("onemli", "N2"), ("dikkat", "D1"), ("yanilgilar", "Y1"), ("sorular", "S1"), ("cizimler", "C1"))])
        self.assertEqual(len(fakulte_uyarilari(d)), 5)
        for x in r["fakulte_kalanlar"]:
            neden = " ".join(x["nedenler"])
            self.assertIn("'Yalnız fakülte' kademesindeki \"not.md\" notundan", neden)
            if x["tur"] == "sorular":  # kademe seçimi olan tek öge
                self.assertIn("paylaşım kademesini notunkiyle aynı yapın", neden)
            else:  # kademe seçimi yok: olmayan bir seçim önerilmez
                self.assertNotIn("kademesini", neden.split("notundan", 1)[1])
                self.assertTrue(neden.endswith("O not herkese açık pakete girmediği için metni de girmez; herkese açık pakete "
                                               "girmesini isterseniz metni kendi cümlelerinizle yazın."), neden)
        p = sh.paketle(d, cikis=self.cikis)
        self.assertNotIn("yerel_kalanlar", p)
        self.assertEqual(len(p["fakulte_kalanlar"]), 5)
        self.assertTrue(p["fakulte_kalanlar"][0].startswith("Önemli nokta N2 (") and p["fakulte_kalanlar"][0].endswith(FAKULTE_NOTU))
        acik, fakulte, kurulu = self.egitmen("acik"), self.egitmen("fakulte"), self.oku(self.kurulu(d, "egitmen.json"))
        for eg in (fakulte, kurulu):
            self.assertEqual([x["id"] for x in eg["onemliNoktalar"]], ["N1", "N2"])
            self.assertEqual([len(eg[a]) for a in ("ogretmenNotlari", "yanilgilar", "soruBankasi", "cizimler")], [1, 1, 1, 1])
        self.assertEqual(acik["onemliNoktalar"], [{"id": "N1", "metin": self.TEMIZ}])
        self.assertEqual([acik.get(a) for a in ("ogretmenNotlari", "yanilgilar", "soruBankasi", "cizimler")], [[], [], [], None])
        dosyalar = self.paket_dosyalari()
        self.assertEqual([n for n, v in dosyalar["acik"].items() if "ağız gargarası".encode("utf-8") in v], [])
        self.assertIn("ağız gargarası".encode("utf-8"), dosyalar["fakulte"]["ozel-akut/egitmen.json"])

    def test_en_kapali_kaynagin_kademesi_gecer(self):
        """Aynı cümle hem "Yalnız fakülte" notta hem makalenin metninde (ya da "Hiç paylaşılmaz" notta) geçiyorsa öge
        yalnız bu bilgisayarda kalır: makale metni öğrenciye hiçbir paketle gitmez."""
        d = self.taslak()
        sh.not_ekle(d, ("# Alıntılar\n\n" + IN_MAKALE_CUMLESI + ". " + IN_GIZLI_CUMLE + ". " + UZUN).encode("utf-8"),
                    "alinti.md", "fakulte")
        t = sh.taslak_oku(d)  # notun kendisinde yayın izi denetimi bu testin konusu değil
        self.assertEqual([n.get("yayin_izi") for n in t["notlar"] if n["ad"] == "alinti.md"], [None])
        sh.oge_kaydet(d, "onemli", {"metin": IN_MAKALE_CUMLESI})   # fakülte notu + makale metni
        sh.oge_kaydet(d, "dikkat", {"metin": IN_GIZLI_CUMLE})      # fakülte notu + "Hiç paylaşılmaz" not
        r = sh.denetle(d)
        self.assertNotIn("fakulte_kalanlar", r)
        self.assertEqual([(x["tur"], x["paket"], len(x["nedenler"])) for x in r["yerel_kalanlar"]],
                         [("onemli", "yerel", 2), ("dikkat", "yerel", 2)])
        self.assertEqual(r["yerel_kalanlar"][0]["not"], "Bu önemli noktada makaleden alıntı var; yalnız sizin bilgisayarınızda "
                                                        "kullanılır, paketlere girmez.")
        gizli = next(c for c in r["yerel_kalanlar"][1]["nedenler"] if "gizli.md" in c)
        self.assertTrue(gizli.endswith("O not hiçbir pakete girmediği için metni de girmez; pakete girmesini isterseniz metni "
                                       "kendi cümlelerinizle yazın."), gizli)
        sh.paketle(d, cikis=self.cikis)
        for paket in ("acik", "fakulte"):
            eg = self.egitmen(paket)
            self.assertEqual((eg.get("onemliNoktalar"), eg["ogretmenNotlari"]), (None, []), paket)
        kurulu = self.oku(self.kurulu(d, "egitmen.json"))
        self.assertEqual((len(kurulu["onemliNoktalar"]), len(kurulu["ogretmenNotlari"])), (1, 1))

    def test_fakulte_notundan_alinti_tasiyan_serbest_cizim(self):
        d = self.taslak()
        k = FAKULTE_CUMLESI.split()
        sh.oge_kaydet(d, "cizimler", {"tur": "serbest", "baslik": "Tedavi", "komut": {"type": "draw", "shapes": [
            {"kind": "text", "x": 10, "y": 10, "text": " ".join(k[:10])}, {"kind": "text", "x": 10, "y": 20, "text": " ".join(k[10:])}]}})
        sh.cizim_onayla(d, "C1")
        r = sh.denetle(d)
        self.assertEqual(r["hatalar"], [])
        self.assertNotIn("yerel_kalanlar", r)
        self.assertEqual([(x["tur"], x["id"], x["not"]) for x in r["fakulte_kalanlar"]], [("cizim", "C1", FAKULTE_NOTU)])
        self.assertNotIn("kademesini", r["fakulte_kalanlar"][0]["nedenler"][0].split("notundan", 1)[1])
        sh.paketle(d, cikis=self.cikis)
        self.assertEqual([c["id"] for c in self.egitmen("fakulte")["cizimler"]], ["C1"])
        self.assertNotIn("cizimler", self.egitmen("acik"))
        self.assertEqual([c["id"] for c in self.oku(self.kurulu(d, "egitmen.json"))["cizimler"]], ["C1"])

    def test_alinti_tasimayan_ogeler_eskisi_gibi_paketlenir(self):
        # Kısa künye, 10 sözcükten kısa ortak parça ve olağan cümleler: bildirim yok; egitmen.json alan alan eskisiyle aynı.
        d = self.taslak()
        sh.oge_kaydet(d, "onemli", {"metin": "Su 2010: " + " ".join(IN_MAKALE_CUMLESI.split()[:8]), "hedef": "H1"})
        sh.oge_kaydet(d, "onemli", {"metin": ""})
        sh.oge_kaydet(d, "dikkat", {"metin": "Kritik konturu " + " ".join(IN_GIZLI_CUMLE.split()[:7]) + " diye anlatma."})
        sh.oge_kaydet(d, "dikkat", {"metin": ""})
        sh.oge_kaydet(d, "yanilgilar", {"metin": "Kanama her zaman periodontitis demektir.", "hedef": "H1"})
        sh.oge_kaydet(d, "yanilgilar", {"metin": ""})
        sh.oge_kaydet(d, "sorular", {"metin": "Kritik kontur neyi etkiler?", "tur": "acik", "kademe": "acik", "hedef": "H1",
                                     "bloom": "anla", "ornek_cevap": "Mukoza çekilmesini.", "kim": "claude",
                                     "rubrik": [{"olcut": "Çekilmeyi söyler", "zorunlu": True}]})
        sh.oge_kaydet(d, "sorular", {"metin": "Hangisi doğru?", "tur": "secmeli", "kademe": "fakulte",
                                     "secenekler": ["Birinci", "İkinci"], "dogru": 0})
        sh.oge_kaydet(d, "cizimler", {"sablon": "dis", "varyant": "saglikli", "baslik": "Sağlıklı", "tarif": "Dişetini göster."})
        self.assertEqual(yerel_uyarilari(d), [])
        r = sh.paketle(d, cikis=self.cikis)
        self.assertNotIn("yerel_kalanlar", r)
        s1 = {"metin": "Kritik kontur neyi etkiler?", "tur": "acik", "hedef": "H1", "bloom": "anla",
              "ornek_cevap": "Mukoza çekilmesini.", "rubrik": [{"olcut": "Çekilmeyi söyler", "zorunlu": True}], "id": "S1"}
        s2 = {"metin": "Hangisi doğru?", "tur": "secmeli", "secenekler": ["Birinci", "İkinci"], "dogru": 0, "id": "S2"}
        for paket, sorular in (("acik", [s1]), ("fakulte", [s1, s2])):
            eg = self.egitmen(paket)
            self.assertEqual(eg["onemliNoktalar"], [{"id": "N1", "metin": "Su 2010: " + " ".join(IN_MAKALE_CUMLESI.split()[:8]),
                                                     "hedef": "H1"}])
            self.assertEqual(eg["ogretmenNotlari"], [{"id": "D1", "kural": "Kritik konturu " + " ".join(IN_GIZLI_CUMLE.split()[:7])
                                                      + " diye anlatma."}])
            self.assertEqual(eg["yanilgilar"], [{"id": "Y1", "hedef": "H1", "metin": "Kanama her zaman periodontitis demektir."},
                                                {"id": "Y2", "hedef": None, "metin": ""}])
            self.assertEqual(eg["soruBankasi"], sorular)
            self.assertEqual(eg["cizimler"], [{"id": "C1", "baslik": "Sağlıklı", "sablon": "dis", "varyant": "saglikli",
                                               "tarif": "Dişetini göster."}])
            self.assertEqual(list(eg)[:12], ["surum", "baslik", "duzey", "dagitim", "egitmen", "izinliEgitmenler", "sure_dk",
                                             "kaynak", "hedefler", "ogretmenNotlari", "yanilgilar", "soruBankasi"])

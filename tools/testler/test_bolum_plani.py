"""Bölüm planı ve tahtadaki bölüm sayacı ("2 / 6 · başlık"): 4.1.3, Aşama 4.

  - Sayaç mantığı (js/bolum-plani.js) Node ile: sayaç yazısı, sıradaki bölüm, etkin bölümü seçme, sıra/id kuralı.
  - plan komutu sözlükte; denetleyici bölümleri ve aktif alanını denetler (yalnız uyarır).
  - tahta aracı bolum alanını tahtaya iletir; egitmen_hazirla bölümü olan derste planı döndürür.
  - Plan yokken hiçbir şey değişmez: tahta komutunda bolum alanı olmaz, sayfada sayaç gizlidir.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))

import komut_denetle as kd  # noqa: E402
import mcp_araclar  # noqa: E402

ALTI = [{"id": "kanit", "baslik": "Kanıt nedir"}, {"id": "pico", "baslik": "PICO"},
        {"id": "duzey", "baslik": "Kanıt düzeyleri"}, {"id": "elestirel", "baslik": "Eleştirel değerlendirme"},
        {"id": "meta", "baslik": "Meta-analiz ve orman grafiği"}, {"id": "karar", "baslik": "Klinik karar"}]

BETIK = r"""
const P = require(process.argv[1]);
const girdi = JSON.parse(process.argv[2]);
const out = {};
const p = P.kur({ bolumler: girdi.alti });
out.yeni = { aktif: p.aktif, sayac: P.sayac(p), siradaki: P.siradaki(p), liste: P.liste(p).map((x) => x.durum) };
out.sec2 = P.sec(p, 2);
out.iki = { aktif: p.aktif, sayac: P.sayac(p), siradaki: P.siradaki(p), liste: P.liste(p) };
out.secId = P.sec(p, 'meta');
out.bes = { sayac: P.sayac(p), siradaki: P.siradaki(p) };
out.secYok = P.sec(p, 'olmayan');
out.yokSonrasi = P.sayac(p);
P.sec(p, 6);
out.son = { sayac: P.sayac(p), siradaki: P.siradaki(p), liste: P.liste(p).map((x) => x.durum) };
// aynı plan yeniden gelirse etkin bölüm korunur; yeni planda sıfırlanır; aktif verilirse o geçerlidir
P.sec(p, 3);
out.ayniPlan = P.kur({ bolumler: girdi.alti }, p).aktif;
out.yeniPlan = P.kur({ bolumler: girdi.alti.slice(0, 3) }, p).aktif;
out.aktifli = P.sayac(P.kur({ bolumler: girdi.alti, aktif: 'pico' }, p));
out.aktifSayi = P.sayac(P.kur({ bolumler: girdi.alti, aktif: 4 }));
out.aktifYok = P.kur({ bolumler: girdi.alti, aktif: 'yok' }).aktif;
// bozuk girdiler
out.bos = [P.kur({ bolumler: [] }), P.kur({}), P.kur(null), P.kur({ bolumler: 'x' }), P.kur({ bolumler: [{ id: 'a' }, null, 7, '  '] })];
out.karisik = P.kur({ bolumler: ['Giriş', { baslik: ' Yöntem ' }, { id: 3, baslik: 'Sonuç' }, { id: 'x' }, null] }).bolumler;
out.planYok = [P.sayac(null), P.siradaki(null), P.liste(null), P.sec(null, 1), P.bul(null, 1)];
out.bul = girdi.bul.map((b) => P.bul({ bolumler: P.bolumler(girdi.bulPlan) }, b));
console.log(JSON.stringify(out));
"""

# (bölüm gösterimi, beklenen 0'dan başlayan sıra): tam sayı = 1'den başlayan sıra; yazı = id, yoksa rakamsa sıra
BUL_PLAN = [{"id": "giris", "baslik": "Giriş"}, {"id": "PICO", "baslik": "PICO"}, {"baslik": "Kimliksiz"},
            {"id": "2", "baslik": "Kimliği 2 olan"}, {"id": 7, "baslik": "Kimliği sayı olan"}]
BUL = [(1, 0), (2, 1), (5, 4), (0, -1), (6, -1), (-1, -1), (1.5, -1), ("giris", 0), ("pico", 1), ("PICO", 1), (" giris ", 0),
       ("2", 3), ("3", 2), ("7", 4), ("9", -1), ("yok", -1), ("", -1), (None, -1), (True, -1)]


@unittest.skipUnless(shutil.which("node"), "Node yok")
class SayacMantigi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        girdi = {"alti": ALTI, "bulPlan": BUL_PLAN, "bul": [b for b, _ in BUL]}
        cikti = subprocess.run(["node", "-e", BETIK, os.path.join(KOK, "js", "bolum-plani.js"), json.dumps(girdi)],
                               capture_output=True, text=True, check=True).stdout
        cls.d = json.loads(cikti)

    def test_yeni_planda_bolum_secilmemistir(self):
        y = self.d["yeni"]
        self.assertEqual((y["aktif"], y["sayac"], y["siradaki"]), (-1, "6 bölüm", "1 / 6 · Kanıt nedir"))
        self.assertEqual(y["liste"], ["sirada"] * 6)

    def test_ikinci_bolum(self):
        self.assertTrue(self.d["sec2"])
        i = self.d["iki"]
        self.assertEqual((i["aktif"], i["sayac"], i["siradaki"]), (1, "2 / 6 · PICO", "3 / 6 · Kanıt düzeyleri"))
        self.assertEqual([x["durum"] for x in i["liste"]], ["gecti", "simdi", "sirada", "sirada", "sirada", "sirada"])
        self.assertEqual(i["liste"][1], {"no": 2, "baslik": "PICO", "durum": "simdi"})

    def test_id_ile_secme_ve_olmayan_bolum(self):
        self.assertTrue(self.d["secId"])
        self.assertEqual(self.d["bes"], {"sayac": "5 / 6 · Meta-analiz ve orman grafiği", "siradaki": "6 / 6 · Klinik karar"})
        self.assertFalse(self.d["secYok"])
        self.assertEqual(self.d["yokSonrasi"], "5 / 6 · Meta-analiz ve orman grafiği", "olmayan bölüm sayacı değiştirmemeli")

    def test_son_bolumde_siradaki_yoktur(self):
        s = self.d["son"]
        self.assertEqual((s["sayac"], s["siradaki"]), ("6 / 6 · Klinik karar", ""))
        self.assertEqual(s["liste"], ["gecti"] * 5 + ["simdi"])

    def test_plan_yeniden_gelince(self):
        self.assertEqual(self.d["ayniPlan"], 2, "aynı plan yeniden gönderilince etkin bölüm korunmalı")
        self.assertEqual(self.d["yeniPlan"], -1, "yeni planda etkin bölüm sıfırlanmalı")
        self.assertEqual(self.d["aktifli"], "2 / 6 · PICO")
        self.assertEqual(self.d["aktifSayi"], "4 / 6 · Eleştirel değerlendirme")
        self.assertEqual(self.d["aktifYok"], -1)

    def test_bozuk_plan_ve_plan_yok(self):
        self.assertEqual(self.d["bos"][:4], [None] * 4)
        self.assertEqual(self.d["bos"][4], {"bolumler": [{"baslik": "7"}], "aktif": -1})
        self.assertEqual(self.d["karisik"], [{"baslik": "Giriş"}, {"baslik": "Yöntem"}, {"id": "3", "baslik": "Sonuç"}])
        self.assertEqual(self.d["planYok"], ["", "", [], False, -1])

    def test_sira_ve_id_kurali_js_ve_python_ayni(self):
        """Tam sayı 1'den başlayan sıra, yazı id: js/bolum-plani.js (tahta) ve komut_denetle (uyarı) aynı sonucu verir."""
        for (bolum, beklenen), js in zip(BUL, self.d["bul"]):
            self.assertEqual(js, beklenen, "js: %r" % (bolum,))
            if not isinstance(bolum, float):
                self.assertEqual(kd.plan_bolumu_bul(BUL_PLAN, bolum), beklenen, "python: %r" % (bolum,))


def _adimlar(*komutlar):
    return [{"komutlar": list(komutlar)}]


class PlanKomutu(unittest.TestCase):
    def test_sozlukte_ve_surumu_var(self):
        t = kd.sozluk()["komutlar"]["plan"]
        self.assertEqual(t["surum"], "4.1.3")
        self.assertEqual(set(t["alanlar"]), {"bolumler", "aktif"})
        self.assertTrue(t["alanlar"]["bolumler"]["zorunlu"])
        self.assertEqual(kd.gereken_surum([{"type": "plan", "bolumler": ALTI}]), "4.1.3")
        self.assertIn("plan", mcp_araclar.KOMUT_SEMASI["properties"]["type"]["enum"])

    def test_gecerli_plan_uyari_almaz(self):
        for c in ({"type": "plan", "bolumler": ALTI}, {"type": "plan", "bolumler": ALTI, "aktif": 2},
                  {"type": "plan", "bolumler": ALTI, "aktif": "pico"}, {"type": "plan", "bolumler": []},
                  {"type": "plan", "bolumler": ["Giriş", {"baslik": "Yöntem"}], "aktif": "2"}):
            self.assertEqual(kd.komut_uyarilari(_adimlar(c)), [], c)
            self.assertEqual(kd.cizim_uyarilari(_adimlar(c)), [], c)

    def test_bozuk_plan_uyarilir(self):
        u = kd.komut_uyarilari(_adimlar({"type": "plan"}))
        self.assertEqual(len(u), 1)
        self.assertIn("eksik alan bolumler", u[0])
        u = kd.komut_uyarilari(_adimlar({"type": "plan", "bolumler": "Giriş"}))
        self.assertTrue(u and "liste" in u[0])
        u = kd.komut_uyarilari(_adimlar({"type": "plan", "bolumler": [{"id": "a"}, {"id": "b", "baslik": "B"}, None,
                                                                         {"id": "b", "baslik": "B2"}], "aktif": 7}))
        self.assertEqual(len(u), 4, u)
        self.assertIn("1. bölümde baslik yok", u[0])
        self.assertIn("3. bölümde baslik yok", u[1])
        self.assertIn("iki bölümde", u[2])
        self.assertIn("aktif 7 planda yok", u[3])
        self.assertIn("aktif 'yok' planda yok", kd.komut_uyarilari(_adimlar({"type": "plan", "bolumler": ALTI, "aktif": "yok"}))[0])
        self.assertTrue(kd.komut_uyarilari(_adimlar({"type": "plan", "bolumler": ALTI, "aktif": True})))

    def test_arac_aciklamasi_plani_ve_bolumu_anlatir(self):
        aciklama = mcp_araclar.KOMUT_SEMASI["description"]
        self.assertIn("plan{bolumler:[{id?,baslik}],aktif?}", aciklama)
        tahta = next(a for a in mcp_araclar.ARACLAR if a["name"] == "tahta")
        self.assertIn("bolum", tahta["inputSchema"]["properties"])
        self.assertNotIn("bolum", tahta["inputSchema"]["required"])
        self.assertIn("1'den başlayan", tahta["inputSchema"]["properties"]["bolum"]["description"])


def _mcp(ad="tahta_mcp_plan"):
    spec = importlib.util.spec_from_file_location(ad, os.path.join(KOK, "tools", "tahta-mcp.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class TahtaAraci(unittest.TestCase):
    def setUp(self):
        self.m = _mcp()
        self.giden = []
        self.m.gonder = lambda komut, bekle=True: (self.giden.append(json.loads(json.dumps(komut))) or {"durum": "bitti", "no": 1})

    def tahta(self, **a):
        return json.loads(self.m.ar_tahta(dict({"adimlar": [{"komutlar": [{"type": "title", "text": "a"}]}]}, **a))["content"][0]["text"])

    def test_plan_yokken_komut_bugunku_gibi(self):
        r = self.tahta()
        self.assertEqual(self.giden, [{"tur": "adimlar", "adimlar": [{"komutlar": [{"type": "title", "text": "a"}]}]}])
        self.assertEqual(r, {"durum": "bitti", "no": 1})

    def test_bolum_tahtaya_iletilir(self):
        for verilen, giden in ((2, 2), ("pico", "pico"), (" pico ", "pico"), ("3", "3")):
            self.giden.clear()
            r = self.tahta(bolum=verilen)
            self.assertEqual(self.giden[0].get("bolum"), giden)
            self.assertNotIn("komut_uyarilari", r)

    def test_anlasilmayan_bolum_iletilmez_ve_uyarilir(self):
        for kotu in (0, -1, True, "", "  ", 1.5, ["pico"], {"id": "pico"}):
            self.giden.clear()
            r = self.tahta(bolum=kotu)
            self.assertNotIn("bolum", self.giden[0], kotu)
            self.assertIn("anlaşılmadı", r["komut_uyarilari"][0], kotu)

    def test_plan_komutu_oldugu_gibi_gider(self):
        plan = {"type": "plan", "bolumler": ALTI, "aktif": 1}
        r = json.loads(self.m.ar_tahta({"adimlar": [{"komutlar": [plan, {"type": "title", "text": "Kanıt nedir"}]}], "bolum": 1})["content"][0]["text"])
        self.assertEqual(self.giden[0]["adimlar"][0]["komutlar"][0], plan)
        self.assertNotIn("komut_uyarilari", r)
        self.assertNotIn("cizim_uyarilari", r)


class EgitmenHazirla(unittest.TestCase):
    """Bölümü olan derste egitmen_hazirla planı döndürür (tahtaya kendiliğinden göndermez); bölümsüz derste alan yoktur."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.kok = os.path.join(cls.tmp.name, "program")
        shutil.copytree(os.path.join(KOK, "egitmenler"), os.path.join(cls.kok, "egitmenler"))
        ornek = os.path.join(KOK, "ornek-dersler", "peri-implantitis-cerrahi")
        shutil.copytree(ornek, os.path.join(cls.kok, "lessons", "ikisi"))
        with open(os.path.join(ornek, "egitmen.json"), encoding="utf-8") as f:
            eg = json.load(f)
        for ad, veri in (("oturumlu", eg), ("bolumsuz", {k: v for k, v in eg.items() if k != "oturumlar"}),
                         ("bolumlu", dict(eg, bolumler=ALTI))):
            os.makedirs(os.path.join(cls.kok, "lessons", ad))
            with open(os.path.join(cls.kok, "lessons", ad, "egitmen.json"), "w", encoding="utf-8") as f:
                json.dump(veri, f, ensure_ascii=False)
        cls.m = _mcp("tahta_mcp_plan_hazirla")
        cls.m.KOK = cls.kok
        cls.giden = []
        cls.m.gonder = lambda komut, bekle=True: (cls.giden.append(komut) or {"durum": "bitti"})

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def hazirla(self, ders):
        return json.loads(self.m.ar_egitmen_hazirla({"ders": ders})["content"][0]["text"])["ders"]

    def test_hazir_bolumlu_ders(self):
        p = self.hazirla("ikisi")["bolum_plani"]
        self.assertEqual(len(p["bolumler"]), 23)
        self.assertEqual(p["bolumler"][0], {"id": "giris", "baslik": "Bu makale nasıl bir çalışma?"})
        self.assertEqual(p["not"], self.m.BOLUM_PLANI_NOTU)
        # dönen liste plan komutu olarak uyarısız gönderilebilir
        self.assertEqual(kd.komut_uyarilari(_adimlar({"type": "plan", "bolumler": p["bolumler"], "aktif": "giris"})), [])

    def test_egitmen_jsondaki_bolumler_ve_oturumlar(self):
        self.assertEqual(self.hazirla("bolumlu")["bolum_plani"]["bolumler"], ALTI)
        self.assertEqual([b["id"] for b in self.hazirla("oturumlu")["bolum_plani"]["bolumler"]], ["G1", "G2", "G3"])

    def test_bolumsuz_derste_alan_yok(self):
        self.assertNotIn("bolum_plani", self.hazirla("bolumsuz"))

    def test_plan_tahtaya_kendiliginden_gonderilmez(self):
        self.giden.clear()
        self.hazirla("ikisi")
        self.assertEqual(self.giden, [])


class Sayfa(unittest.TestCase):
    """Tahta sayfası: sayaç mantığı board.js'e bağlı değildir; canli.html onu canli.js'ten önce yükler."""

    def test_board_js_plani_yalniz_dinleyene_iletir(self):
        with open(os.path.join(KOK, "js", "board.js"), encoding="utf-8") as f:
            js = f.read()
        govde = js[js.index("cmd_plan(c) {"):]
        govde = govde[:govde.index("\n    }") + 6]
        self.assertIn("this.onPlan", govde)
        self.assertIn("return null", govde)
        self.assertNotIn("bolumPlani", js, "board.js sayaç modülüne bağlı olmamalı (oynatıcı onu yüklemez)")


if __name__ == "__main__":
    unittest.main()

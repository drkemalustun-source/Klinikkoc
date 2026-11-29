"""Yeni şekil "kutu" (4.1.3, Aşama 3): yazıyı verilen genişliğe satır satır sığdırır, yüksekliği kendisi hesaplar.

  - Node testleri: satıra bölme ve kutu ölçüleri (js/board.js: Board.satirlaraBol, Board.kutuOlculeri). Node yoksa atlanır.
  - Tarayıcı testi (isteğe bağlı): gerçek ölçümle hiçbir satır kutunun iç genişliğini aşmaz; ders oynatıcısının
    sayfası (index.html) da aynı board.js'i yüklediği için kutu orada da çizilir. Playwright/Chromium yoksa atlanır.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import json
import shutil
import subprocess
import unittest

import tarayici  # noqa: E402

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

METINLER = [
    "Soru sor (PICO)", "Hastanın değerleri ve klinik deneyimle birleştir", "Kanıtı eleştirel olarak değerlendir",
    "Çürük, ığdır, şöför, öğüt, İSTANBUL, ağız içi görüntüleme", "Periimplantitisinantimikrobiyaltedavisindekiyaklaşımlar",
    "kısa birçokuzunbirsözcükburadaduruyorvebölünmeli son", "a", "", "iki\nsatır ve biraz daha uzun bir ikinci paragraf",
]

BETIK = r"""
global.window = {};
require(process.argv[1]);
const B = window.AT.Board;
const metinler = JSON.parse(process.argv[2]);
// Sahte ölçüm: her harf 0,5 × punto; geniş harfler (m, w, büyük harf) biraz daha geniş.
const olc = (m, size) => Array.from(m).reduce((t, h) => t + (/[mwMWĞŞÇÖÜİ]/.test(h) ? 0.8 : 0.5), 0) * size;
const out = { bol: [], kutu: {} };
for (const m of metinler) for (const en of [6, 12, 21.96, 40]) {
  const satirlar = B.satirlaraBol(m, en, (x) => olc(x, 3.6));
  out.bol.push({ m, en, satirlar, genislik: satirlar.map((x) => olc(x, 3.6)) });
}
out.kutu.vars = B.kutuOlculeri({ x: 4, y: 26, w: 27, text: 'Soru sor (PICO)' }, olc);
out.kutu.h = B.kutuOlculeri({ x: 4, y: 26, w: 27, h: 28, text: 'Soru sor (PICO)', size: 3.6 }, olc);
out.kutu.uzun = B.kutuOlculeri({ x: 0, y: 0, w: 20, h: 5, text: 'Hastanın değerleri ve klinik deneyimle birleştir', size: 3.6 }, olc);
out.kutu.sol = B.kutuOlculeri({ x: 20, y: 60, w: 120, align: 'left', size: 3.4, pad: 2, r: 0, text: 'not' }, olc);
out.kutu.bozuk = B.kutuOlculeri({ x: 'a', w: -5, size: 0, pad: -1, text: null }, olc);
out.kutu.dar = B.kutuOlculeri({ x: 0, y: 0, w: 2, text: 'abc' }, olc);
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "Node yok")
class SatiraBolme(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cikti = subprocess.run(["node", "-e", BETIK, os.path.join(KOK, "js", "board.js"), json.dumps(METINLER)],
                               capture_output=True, text=True, check=True).stdout
        cls.d = json.loads(cikti)

    def test_hicbir_satir_genisligi_asmaz(self):
        for b in self.d["bol"]:
            for satir, g in zip(b["satirlar"], b["genislik"]):
                if len(satir) > 1:  # tek harf de sığmıyorsa bölünecek yer yoktur
                    self.assertLessEqual(g, b["en"] + 1e-9, "%r, en %s: %r taştı" % (b["m"], b["en"], satir))

    def test_hicbir_harf_kaybolmaz_sira_bozulmaz(self):
        for b in self.d["bol"]:
            self.assertEqual("".join(b["satirlar"]).replace(" ", ""), b["m"].replace(" ", "").replace("\n", ""), b)

    def test_sozcukler_sigdikca_bolunmez(self):
        b = next(x for x in self.d["bol"] if x["m"].startswith("Hastanın") and x["en"] == 21.96)
        self.assertEqual(b["satirlar"], ["Hastanın", "değerleri ve", "klinik", "deneyimle", "birleştir"])

    def test_uzun_sozcuk_harf_harf_bolunur(self):
        b = next(x for x in self.d["bol"] if x["m"].startswith("Periimplantitisin") and x["en"] == 21.96)
        self.assertGreater(len(b["satirlar"]), 2)
        self.assertTrue(all(b["satirlar"]))

    def test_satir_sonu_korunur_bos_metin_tek_satir(self):
        b = next(x for x in self.d["bol"] if x["m"].startswith("iki\n") and x["en"] == 40)
        self.assertEqual(b["satirlar"][0], "iki")
        self.assertEqual(next(x for x in self.d["bol"] if x["m"] == "")["satirlar"], [""])

    def test_varsayilanlar(self):
        k = self.d["kutu"]["vars"]
        self.assertEqual(k["size"], 4)
        self.assertAlmostEqual(k["pad"], 2.8)            # punto × 0,7
        self.assertAlmostEqual(k["aralik"], 5.0)         # punto × 1,25
        self.assertEqual(k["r"], 1.5)
        self.assertFalse(k["sol"])
        self.assertAlmostEqual(k["yaziX"], 4 + 27 / 2)   # ortalı
        self.assertAlmostEqual(k["h"], len(k["satirlar"]) * 5.0 + 2 * 2.8)   # h verilmezse yazıya göre

    def test_yukseklik_en_az_h_yazi_dikeyde_ortali(self):
        k = self.d["kutu"]["h"]
        self.assertEqual(k["h"], 28)
        self.assertEqual(k["satirlar"], ["Soru sor", "(PICO)"])
        self.assertAlmostEqual(k["ilkY"], 26 + (28 - 2 * 4.5) / 2 + 3.6 * 0.88)

    def test_yazi_sigmazsa_kutu_buyur(self):
        k = self.d["kutu"]["uzun"]
        self.assertGreater(k["h"], 5)
        self.assertAlmostEqual(k["h"], len(k["satirlar"]) * k["aralik"] + 2 * k["pad"])

    def test_sola_yasli(self):
        k = self.d["kutu"]["sol"]
        self.assertTrue(k["sol"])
        self.assertAlmostEqual(k["yaziX"], 22)
        self.assertEqual(k["r"], 0)

    def test_bozuk_girdi_cokertmez(self):
        k = self.d["kutu"]["bozuk"]
        self.assertEqual((k["x"], k["w"], k["pad"]), (0, 0, 0))
        self.assertGreater(k["size"], 0)
        self.assertEqual(self.d["kutu"]["dar"]["satirlar"], ["a", "b", "c"])   # iç genişlik yok: satır başına bir harf


SEKILLER = [
    {"id": "k%d" % i, "kind": "kutu", "x": 4 + i * 31.2, "y": 26, "w": 27, "h": 28, "size": 3.6, "text": m}
    for i, m in enumerate(METINLER[:5])
] + [
    {"id": "sol", "kind": "kutu", "x": 20, "y": 60, "w": 120, "align": "left", "size": 3.4, "color": "info", "fill": True,
     "text": "Yazı verilen genişliğe kendiliğinden sığar; yükseklik yazıya göre büyür. Sola yaslı, renkli ve dolgulu da olabilir."},
    {"id": "dar", "kind": "kutu", "x": 150, "y": 2, "w": 9, "size": 3, "color": "#f2a7a7", "dashed": True, "text": "İğneardı dikiş"},
]

OLC_JS = """(sekiller) => {
  const b = window.__tahta();
  b.run({ type: 'draw', shapes: sekiller }, true);
  const svg = document.querySelector('.board-draw svg');
  return [...svg.querySelectorAll('g.kutu')].map((g, i) => {
    const r = g.querySelector('rect'), t = g.querySelector('text');
    const kutu = r.getBBox(), yazi = t.getBBox();
    return { satirlar: [...t.querySelectorAll('tspan')].map((s) => ({ metin: s.textContent, en: s.getComputedTextLength() })),
      kutu: { x: kutu.x, y: kutu.y, w: kutu.width, h: kutu.height }, yazi: { x: yazi.x, y: yazi.y, w: yazi.width, h: yazi.height },
      sinif: r.getAttribute('class'), yaziDolgu: getComputedStyle(t).fill, cizgi: getComputedStyle(r).stroke,
      olcerKaldi: document.querySelectorAll('#board > svg').length };
  });
}"""


@unittest.skipUnless(tarayici.var(), "Playwright/Chromium yok")
class TarayicidaKutu(unittest.TestCase):
    def _olc(self, sayfa_adi):
        with tarayici.tahta_sayfasi(sayfa_adi) as sayfa:
            return sayfa.evaluate(OLC_JS, SEKILLER)

    def _denetle(self, kutular):
        self.assertEqual(len(kutular), len(SEKILLER))
        for sh, k in zip(SEKILLER, kutular):
            size = sh.get("size", 4)
            ic = sh["w"] - 2 * size * 0.7
            for s in k["satirlar"]:
                if len(s["metin"]) > 1:
                    self.assertLessEqual(s["en"], ic + 0.05, "%s: %r iç genişliği (%.2f) aştı" % (sh["id"], s["metin"], ic))
            # yazının çizilen kutusu çerçevenin içinde kalır
            self.assertGreaterEqual(k["yazi"]["x"], k["kutu"]["x"] - 0.05, sh["id"])
            self.assertLessEqual(k["yazi"]["x"] + k["yazi"]["w"], k["kutu"]["x"] + k["kutu"]["w"] + 0.05, sh["id"])
            self.assertGreaterEqual(k["yazi"]["y"], k["kutu"]["y"] - 0.05, sh["id"])
            self.assertLessEqual(k["yazi"]["y"] + k["yazi"]["h"], k["kutu"]["y"] + k["kutu"]["h"] + 0.05, sh["id"])
            self.assertGreaterEqual(k["kutu"]["h"], sh.get("h", 0))
            self.assertEqual(k["olcerKaldi"], 0, "ölçüm svg'si tahtada kaldı")
            self.assertEqual("".join(s["metin"] for s in k["satirlar"]).replace(" ", ""), sh["text"].replace(" ", ""))
        self.assertEqual([s["metin"] for s in kutular[1]["satirlar"]], ["Hastanın", "değerleri ve", "klinik", "deneyimle", "birleştir"])
        self.assertIn("info", kutular[5]["sinif"])
        self.assertIn("filled", kutular[5]["sinif"])
        self.assertEqual(kutular[5]["yaziDolgu"], kutular[5]["cizgi"])       # yazı ve çerçeve aynı tahta renginde
        self.assertEqual(kutular[6]["yaziDolgu"], "rgb(242, 167, 167)")      # hex renk yazıya da uygulanır
        self.assertEqual(kutular[6]["cizgi"], "rgb(242, 167, 167)")
        self.assertIn("dashed", kutular[6]["sinif"])

    def test_canli_tahtada_tasma_yok(self):
        self._denetle(self._olc("canli"))

    def test_ders_oynaticisinda_da_cizilir(self):
        self._denetle(self._olc("oynatici"))

    def test_ayni_kimlikli_kutular_arasinda_gecis_bozulmaz(self):
        """ekle'siz draw + gecis: değişen kutu eskisinden yenisine geçer (eski solar, yeni belirir), gönderilmeyen solar."""
        a = {"id": "a", "kind": "kutu", "x": 10, "y": 20, "w": 30, "text": "Soru sor"}
        b = {"id": "b", "kind": "kutu", "x": 60, "y": 20, "w": 30, "text": "Kanıtı ara"}
        a2 = dict(a, x=20, w=50, text="Soru sor (PICO): hasta, girişim, karşılaştırma, sonuç", color="accent")
        with tarayici.tahta_sayfasi("canli") as sayfa:
            hatalar = []
            sayfa.on("pageerror", lambda e: hatalar.append(str(e)))
            sayfa.evaluate("(s) => window.__tahta().run({ type: 'draw', shapes: s }, true)", [a, b])
            sayfa.evaluate("(s) => window.__tahta().run({ type: 'draw', gecis: 0.3, shapes: s }, false)", [a2])
            sayfa.wait_for_timeout(900)
            d = sayfa.evaluate("() => [...document.querySelectorAll('.board-draw svg > *')].filter((n) => n.tagName !== 'defs')"
                               ".map((n) => ({ sinif: n.getAttribute('class'), yazi: n.textContent, x: n.querySelector('rect').getAttribute('x'),"
                               " saydam: n.style.opacity }))")
        self.assertEqual(hatalar, [])
        self.assertEqual(len(d), 1)                               # eski a ve b kalktı, yalnız yeni a var
        self.assertEqual(d[0]["sinif"], "kutu")
        self.assertEqual(d[0]["yazi"].replace(" ", ""), a2["text"].replace(" ", ""))
        self.assertEqual(d[0]["x"], "20")
        self.assertEqual(d[0]["saydam"], "")


if __name__ == "__main__":
    unittest.main()

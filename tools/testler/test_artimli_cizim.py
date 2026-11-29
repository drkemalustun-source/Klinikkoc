"""Artımlı çizim (4.1.3, Aşama 3): draw{ekle:true, shapes, sil:[id]}.

Kural: ekle verilirse tahtadaki çizim yerinde kalır; gönderilen şekiller eklenir, aynı id'li şekil yerinde güncellenir
(birebir aynıysa dokunulmaz), sil'deki id'ler kalkar. ekle verilmezse çizim bugünkü gibi baştan kurulur.
ekle yalnız serbest şekillere uygulanır: tahtadaki şablon olduğu gibi kalır; template'li komutta ekle yok sayılır.
  - Node testleri: birleştirme kuralı (js/board.js: Board.sekilBirlestir). Node yoksa atlanır.
  - Tarayıcı testleri (isteğe bağlı): gerçek tahtada düğümler yerinde kalıyor mu. Playwright/Chromium yoksa atlanır.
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
sys.path.insert(0, os.path.join(KOK, "tools"))
import komut_denetle as kd  # noqa: E402

BETIK = r"""
global.window = {};
require(process.argv[1]);
const B = window.AT.Board.sekilBirlestir;
const a = { id: 'a', kind: 'rect', x: 1, y: 1, w: 5, h: 5 }, b = { id: 'b', kind: 'rect', x: 9, y: 1, w: 5, h: 5 };
const ok = { kind: 'arrow', x1: 6, y1: 3, x2: 9, y2: 3 };
const liste = [a, ok, b];
const ozet = (r) => ({ shapes: r.shapes.map((s) => s.id || s.kind), degisen: r.degisen.map((d) => [d.sh.id || d.sh.kind, d.eski ? 'guncel' : 'yeni']),
  silinen: r.silinen.map((s) => s.id) });
console.log(JSON.stringify({
  ekle: ozet(B(liste, { shapes: [{ id: 'c', kind: 'rect', x: 17, y: 1, w: 5, h: 5 }, { kind: 'arrow', x1: 14, y1: 3, x2: 17, y2: 3 }] })),
  ayni: ozet(B(liste, { shapes: [{ id: 'a', kind: 'rect', x: 1, y: 1, w: 5, h: 5 }] })),
  guncelle: ozet(B(liste, { shapes: [{ id: 'a', kind: 'rect', x: 1, y: 1, w: 5, h: 5, color: 'accent' }] })),
  sil: ozet(B(liste, { sil: ['a', 'yok'] })),
  silTek: ozet(B(liste, { sil: 'b' })),
  silEkle: ozet(B(liste, { sil: ['a'], shapes: [{ id: 'a', kind: 'ellipse', cx: 1, cy: 1, rx: 2 }] })),
  sayiKimlik: ozet(B([{ id: 1, kind: 'path', d: 'M0,0' }], { sil: [1] })),
  bos: ozet(B(undefined, { shapes: [a, null, 3] })),
  dokunulmadi: liste.length === 3 && liste[0] === a
}));
"""


@unittest.skipUnless(shutil.which("node"), "Node yok")
class Birlestirme(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cikti = subprocess.run(["node", "-e", BETIK, os.path.join(KOK, "js", "board.js")],
                               capture_output=True, text=True, check=True).stdout
        cls.d = json.loads(cikti)

    def test_yeni_sekiller_sona_eklenir_eskiler_kalir(self):
        self.assertEqual(self.d["ekle"]["shapes"], ["a", "arrow", "b", "c", "arrow"])
        self.assertEqual(self.d["ekle"]["degisen"], [["c", "yeni"], ["arrow", "yeni"]])   # kimliksiz şekil her zaman yenidir
        self.assertEqual(self.d["ekle"]["silinen"], [])

    def test_birebir_ayni_sekil_yeniden_canlanmaz(self):
        self.assertEqual(self.d["ayni"]["degisen"], [])
        self.assertEqual(self.d["ayni"]["shapes"], ["a", "arrow", "b"])

    def test_ayni_kimlik_yerinde_guncellenir(self):
        self.assertEqual(self.d["guncelle"]["shapes"], ["a", "arrow", "b"])        # sıra (üst üste binme) değişmez
        self.assertEqual(self.d["guncelle"]["degisen"], [["a", "guncel"]])

    def test_sil(self):
        self.assertEqual(self.d["sil"]["shapes"], ["arrow", "b"])
        self.assertEqual(self.d["sil"]["silinen"], ["a"])                          # olmayan kimlik sessizce geçilir
        self.assertEqual(self.d["silTek"]["silinen"], ["b"])                       # liste yerine tek kimlik
        self.assertEqual(self.d["sayiKimlik"]["shapes"], [])                       # 1 ile "1" aynı kimlik

    def test_silinip_ayni_kimlikle_eklenen_yeni_sayilir(self):
        self.assertEqual(self.d["silEkle"]["silinen"], ["a"])
        self.assertEqual(self.d["silEkle"]["degisen"], [["a", "yeni"]])
        self.assertEqual(self.d["silEkle"]["shapes"], ["arrow", "b", "a"])

    def test_bozuk_girdi(self):
        self.assertEqual(self.d["bos"]["shapes"], ["a"])
        self.assertTrue(self.d["dokunulmadi"])                                     # eski liste yerinde değiştirilmez


class Denetleyici(unittest.TestCase):
    def _u(self, **c):
        return kd.cizim_uyarilari([{"komutlar": [dict(type="draw", **c)]}])

    def test_ekle_ve_sil_gecerli(self):
        self.assertEqual(self._u(ekle=True, shapes=[{"kind": "kutu", "x": 1, "y": 2, "w": 30, "text": "a", "id": "k"}]), [])
        self.assertEqual(self._u(ekle=True, sil=["k"]), [])                        # yalnız silmek için shapes gerekmez

    def test_ekle_siz_sil_uyarilir(self):
        self.assertIn("sil yalnız ekle:true ile çalışır", self._u(shapes=[], sil=["k"])[0])

    def test_sablonlu_komutta_ekle_uyarilir(self):
        self.assertIn("template'li draw'da çalışmaz", self._u(ekle=True, template="dis")[0])

    def test_gereken_surum(self):
        g = kd.gereken_surum
        self.assertIsNone(g([{"type": "draw", "shapes": [{"kind": "rect", "x": 1, "y": 1, "w": 2, "h": 2}]}, {"type": "title", "text": "a"}]))
        self.assertIsNone(g([{"type": "draw", "ekle": False, "shapes": []}]))
        self.assertEqual(g([{"type": "draw", "shapes": [{"kind": "kutu", "x": 1, "y": 1, "w": 20, "text": "a"}]}]), "4.1.3")
        self.assertEqual(g([{"type": "draw", "ekle": True, "shapes": []}]), "4.1.3")
        self.assertEqual(g([{"type": "draw", "ekle": True, "sil": ["a"]}]), "4.1.3")

    def test_ders_dosyasi_damgalanir(self):
        """Yeni şekil kullanan ders gereken_surum taşır; kullanmayan taşımaz (alan ders şemasında tanımlıdır)."""
        import io
        import re
        import tempfile
        from contextlib import redirect_stdout
        with open(os.path.join(KOK, "schema", "ders.schema.json"), encoding="utf-8") as f:
            alan = json.load(f)["properties"]["gereken_surum"]
        self.assertTrue(re.match(alan["pattern"], "4.1.3"))
        ders = {"sections": [{"steps": [{"board": [{"type": "draw", "shapes": [{"kind": "kutu", "x": 1, "y": 1, "w": 20, "text": "a"}]}]}]}]}
        self.assertEqual(kd.surum_damgala(dict(ders))["gereken_surum"], "4.1.3")
        eski = {"gereken_surum": "4.1.3", "sections": [{"steps": [{"board": [{"type": "title", "text": "a"}]}]}]}
        self.assertNotIn("gereken_surum", kd.surum_damgala(eski))
        with tempfile.TemporaryDirectory() as t:
            yol = os.path.join(t, "ders.json")
            with open(yol, "w", encoding="utf-8") as f:
                json.dump(ders, f)
            with redirect_stdout(io.StringIO()) as cikti:
                kd.main(["komut_denetle.py", yol])
                self.assertIn("--damgala", cikti.getvalue())
                kd.main(["komut_denetle.py", "--damgala", yol])
            with open(yol, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["gereken_surum"], "4.1.3")


DURUM = """() => {
  const w = document.querySelector('.board-draw');
  if (!w) return { cizimSayisi: 0 };
  const s = w.querySelector('svg.draw-svg');
  return { cizimSayisi: document.querySelectorAll('.board-draw').length,
    kimlikler: [...s.querySelectorAll('[data-sid]')].map((n) => n.getAttribute('data-sid')),
    dugumSayisi: [...s.children].filter((n) => n.tagName !== 'defs').length,
    canlanan: [...s.querySelectorAll('.stroke-in, .fade-in')].map((n) => (n.closest('[data-sid]') || n).getAttribute('data-sid') || n.tagName),
    giris: w.classList.contains('enter'), baslik: (w.querySelector('h3') || {}).textContent || null,
    viewBox: s.getAttribute('viewBox'), sablon: w.dataset.sablon || null, parcalar: s.querySelectorAll('[data-part]').length,
    liste: w._liste.map((x) => x.id || x.kind) };
}"""
A = {"id": "a", "kind": "kutu", "x": 10, "y": 30, "w": 30, "text": "Soru sor"}
B_ = {"id": "b", "kind": "kutu", "x": 60, "y": 30, "w": 30, "text": "Kanıtı ara"}
C = {"id": "c", "kind": "kutu", "x": 110, "y": 30, "w": 30, "text": "Değerlendir"}
OK = {"kind": "arrow", "x1": 91, "y1": 36, "x2": 109, "y2": 36}


@unittest.skipUnless(tarayici.var(), "Playwright/Chromium yok")
class TarayicidaArtimliCizim(unittest.TestCase):
    def _calis(self, komutlar, sayfa_adi="canli", bekle=0):
        """komutlar: [(komut, instant)] sırayla çalışır; her komuttan sonraki durum döner."""
        with tarayici.tahta_sayfasi(sayfa_adi) as sayfa:
            out = []
            for c, instant in komutlar:
                sayfa.evaluate("([c, i]) => { window.__ilk = window.__ilk || null; window.__tahta().run(c, i); "
                               "const n = document.querySelector('[data-sid=\"a\"]'); if (!window.__ilk) window.__ilk = n; }", [c, instant])
                if bekle:
                    sayfa.wait_for_timeout(bekle)
                d = sayfa.evaluate(DURUM)
                d["aAyniDugum"] = sayfa.evaluate("() => window.__ilk === document.querySelector('[data-sid=\"a\"]')")
                out.append(d)
            return out

    def test_ekle_cizimi_yerinde_birakir_yalniz_yeniyi_canlandirir(self):
        d = self._calis([({"type": "draw", "title": "Adımlar", "shapes": [A, B_]}, True),
                         ({"type": "draw", "ekle": True, "shapes": [C, OK]}, False)])
        self.assertEqual(d[1]["cizimSayisi"], 1)
        self.assertEqual(d[1]["kimlikler"], ["a", "b", "c"])
        self.assertEqual(d[1]["dugumSayisi"], 4)                  # a, b, c ve ok
        self.assertTrue(d[1]["aAyniDugum"])                       # eski şekil yeniden kurulmadı
        self.assertEqual(d[1]["baslik"], "Adımlar")               # başlık verilmedi: eskisi kalır
        self.assertEqual(d[1]["liste"], ["a", "b", "c", "arrow"])
        self.assertFalse(d[1]["giris"])                           # çizimin tamamı yeniden "giriş" yapmaz
        self.assertEqual(sorted(set(d[1]["canlanan"])), ["c", "line"])   # yalnız yeni kutu ve yeni ok canlanır

    def test_ekle_siz_draw_bugunku_gibi_bastan_kurar(self):
        d = self._calis([({"type": "draw", "shapes": [A, B_]}, True), ({"type": "draw", "shapes": [C]}, True)])
        self.assertEqual(d[1]["kimlikler"], ["c"])
        self.assertFalse(d[1]["aAyniDugum"])

    def test_ayni_kimlik_guncellenir_sil_kaldirir(self):
        a2 = dict(A, text="Soru sor (PICO)", color="accent")
        d = self._calis([({"type": "draw", "shapes": [A, B_, C]}, True),
                         ({"type": "draw", "ekle": True, "shapes": [a2], "sil": ["b"], "title": "Yeni başlık", "viewBox": "0 0 10 10"}, True)])
        self.assertEqual(d[1]["kimlikler"], ["a", "c"])           # a yerinde (başta) kaldı, b kalktı
        self.assertEqual(d[1]["baslik"], "Yeni başlık")
        self.assertEqual(d[1]["viewBox"], "0 0 160 90")           # tahtadaki çizimin viewBox'ı korunur

    def test_sil_solarak_kaldirir_gecis_kutuyu_bozmaz(self):
        a2 = dict(A, x=20, text="Soru sor (PICO): hasta, girişim, karşılaştırma, sonuç")
        d = self._calis([({"type": "draw", "shapes": [A, B_, C]}, True),
                         ({"type": "draw", "ekle": True, "gecis": 0.3, "shapes": [a2], "sil": ["c"]}, False)], bekle=900)
        self.assertEqual(d[1]["kimlikler"], ["a", "b"])
        self.assertEqual(d[1]["dugumSayisi"], 2)

    def test_bos_tahtada_ya_da_baska_gorselden_sonra_ekle_duz_cizimdir(self):
        d = self._calis([({"type": "draw", "ekle": True, "shapes": [A]}, True),
                         ({"type": "table", "headers": ["x"], "rows": [["1"]]}, True),
                         ({"type": "draw", "ekle": True, "shapes": [B_]}, True)])
        self.assertEqual(d[0]["kimlikler"], ["a"])
        self.assertEqual(d[2]["kimlikler"], ["b"])

    def test_sablon_tahtadayken_ekle_sablonu_birakir(self):
        d = self._calis([({"type": "draw", "template": "dis", "variant": "saglikli", "labels": ["mine"]}, True),
                         ({"type": "draw", "ekle": True, "shapes": [dict(A, id="not")]}, True),
                         ({"type": "draw", "ekle": True, "template": "dis", "variant": "gingivitis"}, True)], sayfa_adi="canli")
        self.assertEqual(d[0]["sablon"], "dis")
        self.assertGreater(d[0]["parcalar"], 5)
        self.assertEqual(d[1]["sablon"], "dis")                   # şablon yerinde
        self.assertEqual(d[1]["parcalar"], d[0]["parcalar"])
        self.assertEqual(d[1]["kimlikler"], ["not"])
        self.assertEqual(d[2]["kimlikler"], [])                   # template'li komutta ekle yok sayılır: baştan kurulur

    def test_oynatici_geri_sarinca_ayni_sonuca_varir(self):
        """Ders oynatıcısı adımları animasyonsuz (instant) yeniden kurar; ekle'li adımlar sırayla aynı çizimi verir."""
        adimlar = [({"type": "draw", "shapes": [A, B_]}, True), ({"type": "draw", "ekle": True, "shapes": [C, OK]}, True),
                   ({"type": "draw", "ekle": True, "sil": ["a"]}, True)]
        canli = self._calis([(c, False) for c, _ in adimlar], bekle=700)
        tekrar = self._calis(adimlar, sayfa_adi="oynatici")
        self.assertEqual(tekrar[2]["kimlikler"], ["b", "c"])
        self.assertEqual(canli[2]["kimlikler"], tekrar[2]["kimlikler"])
        self.assertEqual(canli[2]["liste"], tekrar[2]["liste"])


if __name__ == "__main__":
    unittest.main()

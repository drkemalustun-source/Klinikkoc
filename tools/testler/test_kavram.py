"""Kavramsal şablonlar (4.1.3, Aşama 7): veriyle beslenen çizimler; ilk şablon orman grafiği.

  - Sözlük ve denetleyici: verinin şeması schema/tahta-komutlari.json → kavram_sablonlari; tools/komut_denetle.py
    aynı şemayla denetler. Şablonu kullanan ders gereken_surum 4.1.3 taşır.
  - Kaynak kuralı: veri.kaynak dersin makale listesine bağlanır (kavram_kaynagini_bagla).
  - Araç: sablon_bilgisi alanları söyler; tahta aracı kaynağı dersin makale listesine bağlar.
  - Node testleri: yerleşim hesabı (js/kavram.js saf işlevdir, sayfa gerekmez). Node yoksa atlanır.
  - Tarayıcı testleri (isteğe bağlı): gerçek tahtada çizim, canlandırma, ekle. Playwright/Chromium yoksa atlanır.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import copy
import importlib.util
import json
import re
import shutil
import subprocess
import unittest

import tarayici  # noqa: E402

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))
import komut_denetle as kd  # noqa: E402

# Bütün veriler uydurmadır (örnek); hiçbir makaleden alınmadı.
ORNEK = {"olcu": "RR", "baslik": "Örnek veri (uydurma)", "calismalar": [
    {"ad": "Örnek A 2001", "etki": 0.72, "alt": 0.51, "ust": 1.02, "agirlik": 14},
    {"ad": "Örnek B 2004", "etki": 0.90, "alt": 0.70, "ust": 1.16, "agirlik": 24},
    {"ad": "Örnek C 2009", "etki": 0.55, "alt": 0.30, "ust": 1.01, "agirlik": 6},
    {"ad": "Örnek D 2012", "etki": 1.10, "alt": 0.80, "ust": 1.51, "agirlik": 17},
    {"ad": "Örnek E 2016", "etki": 0.80, "alt": 0.66, "ust": 0.97, "agirlik": 31},
    {"ad": "Örnek F 2020", "etki": 0.64, "alt": 0.12, "ust": 3.40, "agirlik": 8}],
    "ozet": {"etki": 0.82, "alt": 0.72, "ust": 0.94, "etiket": "Özet (örnek)"},
    "sol_etiket": "Deney lehine", "sag_etiket": "Kontrol lehine"}
FARK = {"olcu": "MD", "calismalar": [
    {"ad": "Örnek G", "etki": -0.40, "alt": -0.85, "ust": 0.05}, {"ad": "Örnek H", "etki": -0.65, "alt": -1.00, "ust": -0.30},
    {"ad": "Örnek I", "etki": 0.10, "alt": -0.45, "ust": 0.65}], "ozet": {"etki": -0.38, "alt": -0.62, "ust": -0.14}}


def ciz(veri, **ek):
    return dict({"type": "draw", "template": "orman-grafigi", "veri": veri}, **ek)


def uyarilar(komut):
    return kd.cizim_uyarilari([{"komutlar": [komut]}])


def degis(**alanlar):
    v = copy.deepcopy(ORNEK)
    for k, deger in alanlar.items():
        if deger is None:
            v.pop(k, None)
        else:
            v[k] = deger
    return v


# Bozuk veri örnekleri: (ad, veri, beklenen kodlar). Aynı liste js/kavram.js'e de verilir (Node testi): iki
# denetleyici aynı kodları üretmelidir ('alan' ve 'tur' kodları yalnız Python'dadır; burada kullanılmaz).
BOZUKLAR = [
    ("veri yok", None, ["veri-yok"]),
    ("ölçü tanınmıyor", degis(olcu="XX"), ["olcu"]),
    ("çalışma listesi değil", degis(calismalar="yok", ozet=None), ["calisma-yok"]),
    ("çalışma yok", degis(calismalar=[], ozet=None), ["calisma-yok"]),
    ("virgüllü sayı", degis(calismalar=[{"ad": "Örnek", "etki": "0,7", "alt": 0.5, "ust": 1.1}], ozet=None), ["sayi", "calisma-yok"]),
    ("sıra bozuk", degis(calismalar=ORNEK["calismalar"][:2] + [{"ad": "Örnek", "etki": 2, "alt": 3, "ust": 1}]), ["sira"]),
    ("log ölçekte sıfır", degis(calismalar=ORNEK["calismalar"][:2] + [{"ad": "Örnek", "etki": 0.5, "alt": 0, "ust": 1}]), ["log"]),
    ("ad yok", degis(calismalar=[{"etki": 0.7, "alt": 0.5, "ust": 1.1}], ozet=None), ["ad"]),
    ("ağırlık bazılarında yok", degis(calismalar=[dict(c, agirlik=None if i else 5) for i, c in enumerate(ORNEK["calismalar"])]), ["agirlik-eksik"]),
    ("ağırlık negatif", degis(calismalar=[dict(ORNEK["calismalar"][0], agirlik=-1)], ozet=None), ["agirlik"]),
    ("özet nesne değil", degis(ozet=[1, 2, 3]), ["ozet"]),
    ("özet sıra bozuk", degis(ozet={"etki": 2, "alt": 3, "ust": 1}), ["sira"]),
    ("etkisizlik sayı değil", degis(etkisizlik="bir"), ["etkisizlik"]),
    ("log ölçekte etkisizlik 0", degis(etkisizlik=0), ["etkisizlik"]),
    ("kaynakta sayfa yok", degis(kaynak={"makale": "ornek"}), ["kaynak"]),
    ("kaynakta makale yok", degis(kaynak={"sayfa": 3}), ["kaynak"]),
    ("kaynak sayfası kesirli", degis(kaynak={"makale": "ornek", "sayfa": 2.5}), ["kaynak"]),
    ("16 çalışma", degis(calismalar=[{"ad": "Örnek %d" % i, "etki": 0.8, "alt": 0.6, "ust": 1.1} for i in range(16)]), ["cok-calisma"]),
]
SAGLAMLAR = [
    ("oran ölçüsü", ORNEK), ("fark ölçüsü", FARK), ("kaynaklı", degis(kaynak={"makale": "ornek-2020", "sayfa": 7})),
    ("özetsiz ve ağırlıksız", {"olcu": "OR", "calismalar": [{"ad": "Örnek", "etki": 1.4, "alt": 0.9, "ust": 2.2}]}),
    ("sayı metin olarak", {"olcu": "HR", "calismalar": [{"ad": "Örnek", "etki": "0.7", "alt": "0.5", "ust": "1.1"}]}),
    ("küçük harfli ölçü, doğrusal eksende oran", {"olcu": "rr", "log_olcek": False, "calismalar": [{"ad": "Örnek", "etki": 0.7, "alt": 0, "ust": 1.4}]}),
    ("15 çalışma", degis(calismalar=[{"ad": "Örnek %d" % i, "etki": 0.8, "alt": 0.6, "ust": 1.1} for i in range(15)])),
]


class Sozluk(unittest.TestCase):
    def test_orman_grafigi_sozlukte_tanimli(self):
        t = kd.kavram_sablonu("orman-grafigi")
        self.assertEqual((t["ad"], t["surum"], t["en_cok_calisma"]), ("Orman grafiği", "4.1.3", 15))
        self.assertEqual(list(t["veri"]), ["olcu", "log_olcek", "calismalar", "ozet", "etkisizlik", "sol_etiket", "sag_etiket",
                                           "baslik", "kaynak"])
        self.assertEqual(t["veri"]["olcu"]["secenekler"], t["oran_olculeri"] + t["fark_olculeri"])
        self.assertEqual(list(t["veri"]["calismalar"]["oge"]), ["ad", "etki", "alt", "ust", "agirlik"])
        self.assertEqual(kd.sozluk()["komutlar"]["draw"]["alanlar"]["veri"]["surum"], "4.1.3")

    def test_kavramsal_sablon_anatomik_sablon_dokumunde_degil(self):
        """Kavramsal şablon tools/sablonlar.json'a girmez (o dosya anatomik şablonların dökümüdür; sablon_dokum üretir)."""
        with open(os.path.join(KOK, "tools", "sablonlar.json"), encoding="utf-8") as f:
            anatomik = json.load(f)
        self.assertFalse(set(kd.kavram_sablonlari()) & set(anatomik))
        self.assertIsNone(kd.kavram_sablonu("dis"))
        self.assertIsNone(kd.kavram_sablonu(None))
        self.assertIsNone(kd.kavram_sablonu(["orman-grafigi"]))


class Denetleyici(unittest.TestCase):
    def test_saglam_veri_uyari_almaz(self):
        for ad, veri in SAGLAMLAR:
            self.assertEqual(uyarilar(ciz(veri)), [], ad)

    def test_kaynaksiz_grafik_uyari_degildir(self):
        """Kaynağı olmayan grafik çizilir (altında taslak notuyla); uyarı sayılmaz, sihirbazda onaylanabilir."""
        self.assertNotIn("kaynak", ORNEK)
        self.assertEqual(kd.orman_grafigi_kodlari(ORNEK), [])

    def test_bozuk_veri_kodlari(self):
        for ad, veri, kodlar in BOZUKLAR:
            self.assertEqual([k for k, _ in kd.orman_grafigi_kodlari(veri)], kodlar, ad)
            u = uyarilar(ciz(veri))
            self.assertEqual(len(u), len(kodlar), ad)
            self.assertTrue(all(x.startswith("adım 1: orman-grafigi: ") for x in u), u)

    def test_taninmayan_alan_ve_yanlis_tur(self):
        v = degis(renk="mavi", baslik={"a": 1})
        v["calismalar"][0]["n"] = 120
        v["ozet"]["i2"] = 40
        kodlar = [k for k, _ in kd.orman_grafigi_kodlari(v)]
        self.assertEqual(sorted(kodlar), ["alan", "alan", "alan", "tur"])
        iletiler = " ".join(m for _, m in kd.orman_grafigi_kodlari(v))
        for parca in ("renk", "baslik alanı yazı olmalı", "1. çalışma", "n", "i2"):
            self.assertIn(parca, iletiler)

    def test_anatomik_sablon_alanlari_ve_veri_karismaz(self):
        u = uyarilar(ciz(ORNEK, variant="saglikli", labels="hepsi", isaretle={"soru": "?"}))
        self.assertEqual(len(u), 1)
        self.assertIn("variant, labels, isaretle", u[0])
        u = uyarilar({"type": "draw", "shapes": [{"kind": "line", "x1": 0, "y1": 0, "x2": 1, "y2": 1}], "veri": ORNEK})
        self.assertEqual(len(u), 1)
        self.assertIn("veri yalnız kavramsal şablonda", u[0])

    def test_kavramsal_ad_anatomik_sablon_denetimine_gitmez(self):
        cagrilar = []
        kd.cizim_uyarilari([{"komutlar": [ciz(ORNEK), {"type": "draw", "template": "dis"}]}],
                           lambda c, yer: cagrilar.append(c.get("template")) or [])
        self.assertEqual(cagrilar, ["dis"])

    def test_ekle_sablonla_calismaz_kurali_surer(self):
        u = uyarilar(ciz(ORNEK, ekle=True))
        self.assertEqual(len(u), 1)
        self.assertIn("ekle, template'li draw'da çalışmaz", u[0])

    def test_denetleyici_komutu_degistirmez(self):
        k = ciz(degis(calismalar="yok"))
        once = json.dumps(k, sort_keys=True)
        uyarilar(k)
        self.assertEqual(json.dumps(k, sort_keys=True), once)


class GerekenSurum(unittest.TestCase):
    def test_sablonu_kullanan_komut_413_ister(self):
        self.assertEqual(kd.gereken_surum([ciz(ORNEK)]), "4.1.3")
        self.assertEqual(kd.gereken_surum([{"type": "draw", "template": "orman-grafigi"}]), "4.1.3", "verisi eksik olsa da")
        self.assertIsNone(kd.gereken_surum([{"type": "draw", "template": "dis", "variant": "saglikli"}]))

    def test_surum_damgala(self):
        ders = {"sections": [{"steps": [{"board": [{"type": "title", "text": "Örnek"}, ciz(ORNEK)]}]}]}
        self.assertEqual(kd.surum_damgala(ders)["gereken_surum"], "4.1.3")
        ders["sections"][0]["steps"][0]["board"].pop()
        self.assertNotIn("gereken_surum", kd.surum_damgala(ders))


class KaynakKurali(unittest.TestCase):
    MAKALELER = {"ornek-2020": "Örnek ve ark. 2020", "m2": None}

    def test_dersin_makalesi_kisa_adiyla_baglanir(self):
        k = ciz(degis(kaynak={"makale": "ornek-2020", "sayfa": 7, "ad": "Uydurma bir dergi"}))
        self.assertEqual(kd.kavram_kaynagini_bagla(k, self.MAKALELER), [])
        self.assertEqual(k["veri"]["kaynak"], {"makale": "ornek-2020", "sayfa": 7, "ad": "Örnek ve ark. 2020"},
                         "elle yazılan ad geçersizdir; dersin listesindeki kısa ad yazılır")
        k = ciz(degis(kaynak={"makale": "m2", "sayfa": 1}))
        kd.kavram_kaynagini_bagla(k, self.MAKALELER)
        self.assertEqual(k["veri"]["kaynak"]["ad"], "m2", "kısa adı olmayan makale kimliğiyle yazılır")

    def test_derste_olmayan_makale_kaynak_sayilmaz(self):
        k = ciz(degis(kaynak={"makale": "baska", "sayfa": 3, "ad": "Var olmayan makale"}))
        u = kd.kavram_kaynagini_bagla(k, self.MAKALELER)
        self.assertEqual(len(u), 1)
        self.assertIn("'baska' bu dersin makaleleri arasında yok", u[0])
        self.assertIn("taslak notuyla çizildi", u[0])
        self.assertNotIn("kaynak", k["veri"], "kaynak komuttan çıkar: tahta taslak notunu yazar")
        k = ciz(degis(kaynak={"makale": "x", "sayfa": 3}))
        self.assertIn("derste tanımlı makale yok", kd.kavram_kaynagini_bagla(k, {})[0])
        self.assertNotIn("kaynak", k["veri"])

    def test_sihirbaz_yolu_kaynagi_silmez_yalniz_uyarir(self):
        k = ciz(degis(kaynak={"makale": "baska", "sayfa": 3, "ad": "Elle yazılan"}))
        u = kd.kavram_kaynagini_bagla(k, self.MAKALELER, sil=False)
        self.assertEqual(len(u), 1)
        self.assertEqual(k["veri"]["kaynak"], {"makale": "baska", "sayfa": 3}, "öğretmenin yazdığı durur, elle ad düşer")

    def test_ilgisiz_komuta_dokunmaz(self):
        for k in ({"type": "draw", "template": "dis", "veri": {"kaynak": {"makale": "x", "sayfa": 1}}}, ciz(ORNEK), ciz(None),
                  {"type": "kaynak", "makale": "x", "sayfa": 1}, ciz(degis(kaynak={"sayfa": 2})), None):
            once = json.dumps(k, sort_keys=True)
            self.assertEqual(kd.kavram_kaynagini_bagla(k, self.MAKALELER), [])
            self.assertEqual(json.dumps(k, sort_keys=True), once)


# ---------- Araç tarafı (tools/tahta-mcp.py) ----------
def _mcp():
    spec = importlib.util.spec_from_file_location("tahta_mcp_kavram", os.path.join(KOK, "tools", "tahta-mcp.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class SablonBilgisi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = _mcp()

    def sor(self, **a):
        return json.loads(self.m.ar_sablon_bilgisi(a)["content"][0]["text"])

    def test_liste_kavramsal_sablonlari_ayri_gosterir(self):
        o = self.sor()
        self.assertEqual(o["kavramsal_sablonlar"], {"orman-grafigi": {"ad": "Orman grafiği"}})
        self.assertNotIn("orman-grafigi", o["sablonlar"], "anatomik şablon listesi değişmedi")
        self.assertIn("dis", o["sablonlar"])
        self.assertIn("veri", o["kavramsal_notu"])

    def test_orman_grafigi_alanlarini_sozlukten_soyler(self):
        o = self.sor(template="orman-grafigi")
        t = kd.kavram_sablonu("orman-grafigi")
        self.assertEqual((o["template"], o["ad"]), ("orman-grafigi", "Orman grafiği"))
        self.assertEqual(list(o["veri"]), list(t["veri"]))
        self.assertTrue(o["veri"]["olcu"].startswith("RR | OR | HR | MD | SMD, zorunlu"))
        self.assertEqual(list(o["veri"]["calismalar"]["her_oge"]), ["ad", "etki", "alt", "ust", "agirlik"])
        self.assertTrue(o["veri"]["calismalar"]["her_oge"]["etki"].startswith("sayı, zorunlu"))
        self.assertEqual(list(o["veri"]["kaynak"]["alanlar"]), ["makale", "sayfa", "ad"])
        self.assertIn("varsayılan Özet", o["veri"]["ozet"]["alanlar"]["etiket"])
        self.assertIn("draw{template:'orman-grafigi', veri:{...}", o["kullanim"])
        self.assertTrue(any("Taslak: veriler kaynaktan doğrulanmadı" in k for k in o["kurallar"]))
        self.assertTrue(any("Koordinat yazma" in k for k in o["kurallar"]))
        for alan in ("parcalar", "varyantlar"):
            self.assertNotIn(alan, o)

    def test_ornek_komut_gecerli_ve_ornek_oldugunu_soyler(self):
        ornek = self.sor(template="orman-grafigi")["ornek"]
        self.assertIn("uydurma", ornek["veri"]["baslik"])
        self.assertTrue(all(c["ad"].startswith("Örnek") for c in ornek["veri"]["calismalar"]))
        self.assertEqual(uyarilar(ornek), [])

    def test_anatomik_sablon_bilgisi_degismedi_bilinmeyen_ad_ikisini_de_sayar(self):
        o = self.sor(template="dis")
        self.assertIn("parcalar", o)
        self.assertNotIn("veri", o)
        with self.assertRaises(ValueError) as h:
            self.sor(template="kanit-piramidi")
        self.assertIn("orman-grafigi", str(h.exception))
        self.assertIn("dis", str(h.exception))


class AracAciklamasi(unittest.TestCase):
    def test_komut_aciklamasi_sablonu_ve_veri_alanlarini_soyler(self):
        import mcp_araclar
        aciklama = mcp_araclar.KOMUT_SEMASI["description"]
        t = kd.kavram_sablonu("orman-grafigi")
        for ad in kd.kavram_sablonlari():
            self.assertIn("template:" + ad, aciklama)
        self.assertIn("olcu:" + "|".join(t["veri"]["olcu"]["secenekler"]), aciklama)
        bolum = aciklama[aciklama.index("KAVRAMSAL ŞABLON"):aciklama.index("ANATOMİK ŞABLON")]
        for alan in t["veri"]:
            if alan not in ("log_olcek", "etkisizlik"):  # varsayılanı olan ince ayarlar: sablon_bilgisi söyler
                self.assertIn(alan, bolum)
        self.assertIn("sablon_bilgisi", bolum)
        bilgi = next(a for a in mcp_araclar.ARACLAR if a["name"] == "sablon_bilgisi")["description"]
        self.assertIn("orman-grafigi", bilgi)


class TahtaAraci(unittest.TestCase):
    """Kaynak kuralı canlı tahtada: kaynak dersin makale listesine bağlanır; listede olmayan makale kaynak sayılmaz."""

    def setUp(self):
        self.m = _mcp()
        self.giden = []
        self.m.gonder = lambda komut, bekle=True: (self.giden.append(json.loads(json.dumps(komut))) or {"durum": "bitti"})
        self.m._anlatim_izle = lambda *a, **k: None
        self.sorulan = []
        self._kaynaklar = self.m.makale_bulucu.kaynaklar
        self.m.makale_bulucu.kaynaklar = lambda ders: self.sorulan.append(ders) or (
            [{"id": "ornek-2020", "kisa": "Örnek ve ark. 2020"}] if ders == "ornek-ders" else [])

    def tearDown(self):
        self.m.makale_bulucu.kaynaklar = self._kaynaklar

    def gonder(self, veri, **a):
        r = json.loads(self.m.ar_tahta(dict({"adimlar": [{"komutlar": [ciz(veri)]}]}, **a))["content"][0]["text"])
        return r, self.giden[-1]["adimlar"][0]["komutlar"][0]["veri"]

    def test_kaynaksiz_grafik_oldugu_gibi_gider_uyari_almaz(self):
        r, veri = self.gonder(ORNEK, ders="ornek-ders")
        self.assertEqual(r, {"durum": "bitti"})
        self.assertEqual(veri, ORNEK)

    def test_dersin_makalesi_kisa_adiyla_gider(self):
        r, veri = self.gonder(degis(kaynak={"makale": "ornek-2020", "sayfa": 7, "ad": "Elle yazılmış ad"}), ders="ornek-ders")
        self.assertEqual(r, {"durum": "bitti"})
        self.assertEqual(veri["kaynak"], {"makale": "ornek-2020", "sayfa": 7, "ad": "Örnek ve ark. 2020"})
        self.assertEqual(self.sorulan, ["ornek-ders"])

    def test_derste_olmayan_makale_taslak_olarak_gider_ve_uyarilir(self):
        r, veri = self.gonder(degis(kaynak={"makale": "uydurma", "sayfa": 7, "ad": "Var olmayan dergi"}), ders="ornek-ders")
        self.assertNotIn("kaynak", veri)
        self.assertEqual(len(r["cizim_uyarilari"]), 1)
        self.assertIn("'uydurma' bu dersin makaleleri arasında yok (dersin makaleleri: ornek-2020); grafik taslak notuyla çizildi",
                      r["cizim_uyarilari"][0])

    def test_ders_bilinmiyorsa_kaynak_dogrulanamaz(self):
        self.m.OTURUM.ders = None
        r, veri = self.gonder(degis(kaynak={"makale": "ornek-2020", "sayfa": 7}))
        self.assertNotIn("kaynak", veri)
        self.assertIn("derste tanımlı makale yok", r["cizim_uyarilari"][0])

    def test_bozuk_veri_uyarisi_sonuca_eklenir_komut_yine_gider(self):
        r, veri = self.gonder(degis(olcu="XX"), ders="ornek-ders")
        self.assertEqual(veri["olcu"], "XX")
        self.assertIn("orman-grafigi: veri.olcu RR|OR|HR|MD|SMD olmalı", r["cizim_uyarilari"][0])


# ---------- Yerleşim hesabı (Node) ----------
BETIK = r"""
global.window = {};
require(process.argv[1]);
const K = window.AT.kavram;
const g = JSON.parse(process.argv[2]);
const kur = (v) => {
  const k = K.kur('orman-grafigi', v);
  const o = k.olcek;
  return { viewBox: k.viewBox, gruplar: k.gruplar, uyarilar: k.uyarilar.map((u) => u.kod), satirlar: k.satirlar, elmas: k.elmas || null,
    taslak: k.taslak, satirH: k.satirH, punto: k.punto,
    olcek: o && { log: o.log, alt: o.alt, ust: o.ust, cizgiler: o.cizgiler, sol: o.sol, sag: o.sag, etkisizlikX: o.etkisizlikX },
    x: o ? Object.fromEntries((v.calismalar || []).concat(v.ozet ? [v.ozet] : []).flatMap((c) => [c.alt, c.etki, c.ust])
      .filter((n) => typeof n === 'number').map((n) => [n.toFixed(6), o.x(n)])) : {} };
};
console.log(JSON.stringify({
  ornekler: Object.fromEntries(Object.entries(g.ornekler).map(([ad, v]) => [ad, kur(v)])),
  bozuklar: g.bozuklar.map((v) => K.kur('orman-grafigi', v).uyarilar.map((u) => u.kod)),
  sabitler: { taslak: K.TASLAK_YAZISI, olculer: K.OLCULER, oran: K.ORAN_OLCULERI, fark: K.FARK_OLCULERI, enCok: K.EN_COK_CALISMA,
    logCizgileri: K.LOG_CIZGILERI, alanlar: K.ALANLAR, sablonlar: Object.fromEntries(Object.entries(K.SABLONLAR).map(([k, s]) => [k, s.ad])) },
  sayilar: [0.72, 1, 12.345, -0.4, -0.001, 0, '0.5', 'x', null].map((n) => K.sayiYaz(n)),
  cizgiYazilari: [0.1, 0.5, 1, 10, -0.25, 0, -2].map((n) => K.cizgiYaz(n)),
  bilinmeyen: K.kur('kanit-piramidi', {}), sekiller: K.sekiller('orman-grafigi', g.ornekler.oran).length
}));
"""
ONBES = degis(calismalar=[{"ad": "Örnek çalışma %02d (uzun adlı bir merkez)" % i, "etki": round(0.5 + 0.09 * i, 2),
                           "alt": round((0.5 + 0.09 * i) * 0.6, 2), "ust": round((0.5 + 0.09 * i) * 1.7, 2), "agirlik": 2 + (i * 7) % 11}
                          for i in range(1, 16)], ozet={"etki": 1.12, "alt": 0.98, "ust": 1.28})
ORNEKLER = {
    "oran": ORNEK, "fark": FARK, "kaynakli": degis(kaynak={"makale": "ornek-2020", "sayfa": 7, "ad": "Örnek ve ark. 2020"}),
    "agirliksiz": degis(calismalar=[{k: v for k, v in c.items() if k != "agirlik"} for c in ORNEK["calismalar"]]),
    "onbes": ONBES, "bos": degis(calismalar=[], ozet=None),
    "genis": {"olcu": "OR", "calismalar": [{"ad": "Örnek", "etki": 15, "alt": 3, "ust": 70}, {"ad": "Örnek 2", "etki": 2, "alt": 0.5, "ust": 8}]},
    "tek": {"olcu": "SMD", "calismalar": [{"ad": "Örnek", "etki": 0.3, "alt": 0.3, "ust": 0.3}]},
    "tasan_ozet": degis(ozet={"etki": 0.82, "alt": 0.01, "ust": 40}),
    "eksen_disi": {"olcu": "OR", "calismalar": [{"ad": "Örnek", "etki": 300, "alt": 150, "ust": 600},
                                                {"ad": "Örnek 2", "etki": 0.002, "alt": 0.001, "ust": 0.004},
                                                {"ad": "Örnek 3", "etki": 2, "alt": 1, "ust": 4}]},
}


@unittest.skipUnless(shutil.which("node"), "Node yok")
class Yerlesim(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        girdi = {"ornekler": ORNEKLER, "bozuklar": [v for _, v, _ in BOZUKLAR]}
        cikti = subprocess.run(["node", "-e", BETIK, os.path.join(KOK, "js", "kavram.js"), json.dumps(girdi)],
                               capture_output=True, text=True, encoding="utf-8", check=True).stdout
        cls.d = json.loads(cikti)
        cls.o = cls.d["ornekler"]

    def yazilar(self, ad):
        return [s["text"] for g in self.o[ad]["gruplar"] for s in g["shapes"] if s["kind"] == "text"]

    def test_js_ile_sozluk_ayni_alanlari_ve_olculeri_tanir(self):
        t = kd.kavram_sablonu("orman-grafigi")
        s = self.d["sabitler"]
        self.assertEqual(s["sablonlar"], {ad: x["ad"] for ad, x in kd.kavram_sablonlari().items()})
        self.assertEqual(s["alanlar"]["veri"], list(t["veri"]))
        self.assertEqual(s["alanlar"]["calisma"], list(t["veri"]["calismalar"]["oge"]))
        self.assertEqual(s["alanlar"]["ozet"], list(t["veri"]["ozet"]["alanlar"]))
        self.assertEqual(s["alanlar"]["kaynak"], list(t["veri"]["kaynak"]["alanlar"]))
        self.assertEqual((s["olculer"], s["oran"], s["fark"]), (t["veri"]["olcu"]["secenekler"], t["oran_olculeri"], t["fark_olculeri"]))
        self.assertEqual(s["enCok"], t["en_cok_calisma"])
        self.assertEqual(t["veri"]["ozet"]["alanlar"]["etiket"]["varsayilan"], "Özet")

    def test_js_ile_python_ayni_veriye_ayni_uyarilari_verir(self):
        for (ad, _, kodlar), js in zip(BOZUKLAR, self.d["bozuklar"]):
            self.assertEqual(js, kodlar, ad)
        for ad in ("oran", "fark", "kaynakli", "agirliksiz", "onbes", "genis", "tek"):
            self.assertEqual(self.o[ad]["uyarilar"], [], ad)

    def test_uretilen_sekiller_tahtanin_bildigi_serbest_sekillerdir(self):
        """Şablon yeni şekil türü ya da alan icat etmez: ürettiği her şekil komut sözlüğünden uyarısız geçer."""
        for ad, k in self.o.items():
            sekiller = [s for g in k["gruplar"] for s in g["shapes"]]
            self.assertTrue(sekiller, ad)
            self.assertEqual(kd.cizim_uyarilari([{"komutlar": [{"type": "draw", "shapes": sekiller}]}]), [], ad)
            self.assertEqual(k["viewBox"], kd.sozluk()["komutlar"]["draw"]["alanlar"]["viewBox"]["varsayilan"], ad)
            for s in sekiller:  # hiçbir sayı NaN ya da sonsuz değil; her şey tahtanın içinde
                for alan in ("x", "y", "x1", "y1", "x2", "y2", "w", "h", "size"):
                    if alan in s:
                        self.assertIsInstance(s[alan], (int, float), (ad, s))
                        self.assertTrue(0 <= s[alan] <= 160, (ad, s))
                if s["kind"] == "path":
                    self.assertNotRegex(s["d"], r"NaN|Infinity|undefined", (ad, s))

    def test_eksen_butun_guven_araliklarini_kapsar_ya_da_okla_keser(self):
        for ad in ("oran", "fark", "onbes", "genis", "agirliksiz", "tek"):
            k, veri = self.o[ad], ORNEKLER[ad]
            o = k["olcek"]
            self.assertEqual(len(k["satirlar"]), len(veri["calismalar"]), ad)
            self.assertTrue(o["alt"] <= (1 if o["log"] else 0) <= o["ust"], "etkisizlik çizgisi eksenin içinde: " + ad)
            self.assertTrue(o["sol"] <= o["etkisizlikX"] <= o["sag"], ad)
            for c, s in zip(veri["calismalar"], k["satirlar"]):
                self.assertEqual(s["solOk"], c["alt"] < o["alt"], (ad, c))
                self.assertEqual(s["sagOk"], c["ust"] > o["ust"], (ad, c))
                self.assertEqual(s["x1"], o["sol"] if s["solOk"] else k["x"]["%.6f" % c["alt"]], (ad, c))
                self.assertEqual(s["x2"], o["sag"] if s["sagOk"] else k["x"]["%.6f" % c["ust"]], (ad, c))
                self.assertTrue(o["sol"] <= s["x1"] <= s["xm"] <= s["x2"] <= o["sag"], (ad, s))
        oran = self.o["oran"]
        self.assertEqual([(s["solOk"], s["sagOk"]) for s in oran["satirlar"]], [(False, False)] * 5 + [(True, True)],
                         "ötekilerden çok geniş tek aralık ekseni ezmez: iki ucu okla kesilir")
        oklar = [s for s in oran["gruplar"][6]["shapes"] if s["kind"] == "path"]
        self.assertEqual(len(oklar), 2, "kesilen her uçta bir ok ucu")
        self.assertEqual([len([s for s in g["shapes"] if s["kind"] == "path"]) for g in oran["gruplar"][1:6]], [0] * 5)

    def test_ekseni_tumuyle_asan_aralik_grafigin_disina_cizilmez(self):
        """Nokta kestirimi 0,01–100'ün de dışındaysa kare çizilmez; çizgi grafiğin kenarında okla kalır."""
        k = self.o["eksen_disi"]
        o = k["olcek"]
        self.assertEqual(o["cizgiler"], [0.01, 0.1, 1, 10, 100])
        sag, sol, orta = k["satirlar"]
        self.assertEqual((sag["x1"], sag["x2"], sag["kenar"], sag["sagOk"]), (o["sag"], o["sag"], 0, True))
        self.assertEqual((sol["x1"], sol["x2"], sol["kenar"], sol["solOk"]), (o["sol"], o["sol"], 0, True))
        self.assertGreater(orta["kenar"], 0)
        for s in k["satirlar"]:
            self.assertTrue(o["sol"] <= s["x1"] <= s["xm"] <= s["x2"] <= o["sag"], s)
        self.assertIn("300,00 [150,00; 600,00]", self.yazilar("eksen_disi"), "sayı sütununda gerçek değer yazar")

    def test_logaritmik_eksenin_cizgileri(self):
        izinli = self.d["sabitler"]["logCizgileri"]
        self.assertEqual(izinli, [0.1, 0.2, 0.5, 1, 2, 5, 10])
        for ad in ("oran", "onbes", "agirliksiz", "tasan_ozet"):
            c = self.o[ad]["olcek"]["cizgiler"]
            self.assertTrue(self.o[ad]["olcek"]["log"])
            i = izinli.index(c[0])
            self.assertEqual(c, izinli[i:i + len(c)], "çizgiler listenin kesintisiz bir parçası: " + ad)
            self.assertIn(1, c)
            self.assertGreaterEqual(len(c), 2)
            self.assertEqual((self.o[ad]["olcek"]["alt"], self.o[ad]["olcek"]["ust"]), (c[0], c[-1]))
        self.assertEqual(self.o["oran"]["olcek"]["cizgiler"], [0.2, 0.5, 1, 2])
        self.assertEqual(self.o["tasan_ozet"]["olcek"]["cizgiler"], izinli, "eksen 0,1–10 ile sınırlıdır")
        self.assertEqual(self.o["genis"]["olcek"]["cizgiler"], [0.1, 1, 10, 100], "nokta kestirimi 10'u aşınca onluk çizgiler")
        self.assertIn("0,2", self.yazilar("oran"))
        self.assertIn("0,5", self.yazilar("oran"))

    def test_dogrusal_eksen(self):
        o = self.o["fark"]["olcek"]
        self.assertFalse(o["log"])
        self.assertEqual(o["cizgiler"], [-1, -0.5, 0, 0.5, 1])
        self.assertTrue({"−1", "−0,5", "0", "0,5", "1"} <= set(self.yazilar("fark")))
        tek = self.o["tek"]["olcek"]
        self.assertLess(tek["alt"], tek["ust"], "tek noktalı veri de bir eksen aralığı alır")
        self.assertTrue(tek["alt"] <= 0 <= tek["ust"])

    def test_karenin_alani_agirlikla_orantili(self):
        k = self.o["oran"]
        oranlar = [s["kenar"] ** 2 / c["agirlik"] for c, s in zip(ORNEK["calismalar"], k["satirlar"])]
        for x in oranlar:
            self.assertAlmostEqual(x / oranlar[0], 1, delta=0.01)
        kenarlar = [s["kenar"] for s in k["satirlar"]]
        self.assertEqual(kenarlar.index(max(kenarlar)), 4, "en ağır çalışma en büyük kare")
        self.assertLessEqual(max(kenarlar), k["satirH"], "kare satırına sığar")
        kareler = [s for g in k["gruplar"] for s in g["shapes"] if s["kind"] == "rect"]
        self.assertEqual([(s["w"], s["h"]) for s in kareler], [(x, x) for x in kenarlar])
        for s, satir in zip(kareler, k["satirlar"]):
            self.assertAlmostEqual(s["x"] + s["w"] / 2, satir["xm"], delta=0.002, msg="kare nokta kestiriminin ortasında")

    def test_agirlik_yoksa_kareler_esit(self):
        kenarlar = {s["kenar"] for s in self.o["agirliksiz"]["satirlar"]}
        self.assertEqual(len(kenarlar), 1)
        self.assertGreater(kenarlar.pop(), 1)

    def test_elmas_ozetin_guven_araligini_kaplar(self):
        k = self.o["oran"]
        e = k["elmas"]
        self.assertEqual((e["x1"], e["xm"], e["x2"]), (k["x"]["0.720000"], k["x"]["0.820000"], k["x"]["0.940000"]))
        self.assertGreater(e["y"], k["satirlar"][-1]["y"], "elmas çalışmaların altında")
        yol = k["gruplar"][-2]["shapes"][1]
        self.assertEqual(yol["kind"], "path")
        self.assertEqual(yol["d"], "M%s,%s L%s,%s L%s,%s L%s,%s Z" % (e["x1"], e["y"], e["xm"], round(e["y"] - e["yari"], 3),
                                                                     e["x2"], e["y"], e["xm"], round(e["y"] + e["yari"], 3)))
        self.assertIsNone(self.o["genis"]["elmas"], "özet verilmezse elmas yok")
        t = self.o["tasan_ozet"]
        self.assertEqual((t["elmas"]["x1"], t["elmas"]["x2"]), (t["olcek"]["sol"], t["olcek"]["sag"]), "eksenden taşan elmas kenarda kesilir")

    def test_sayilar_turkce_ondalik_virgulle_yazilir(self):
        self.assertEqual(self.d["sayilar"], ["0,72", "1,00", "12,35", "−0,40", "0,00", "0,00", "0,50", "", ""])
        self.assertEqual(self.d["cizgiYazilari"], ["0,1", "0,5", "1", "10", "−0,25", "0", "−2"])
        y = self.yazilar("oran")
        self.assertIn("0,72 [0,51; 1,02]", y)
        self.assertIn("0,82 [0,72; 0,94]", y)
        self.assertIn("RR [alt; üst]", y)
        self.assertIn("−0,40 [−0,85; 0,05]", self.yazilar("fark"))
        for ad in self.o:
            for yazi in self.yazilar(ad):
                self.assertNotRegex(yazi, r"\d\.\d", "ondalık nokta: %s" % yazi)

    def test_sira_cerceve_calismalar_ozet_alt_yazi(self):
        k = self.o["oran"]
        self.assertEqual([g["ad"] for g in k["gruplar"]], ["cerceve"] + ["satir"] * 6 + ["ozet", "alt"])
        self.assertEqual([g["shapes"][0]["text"] for g in k["gruplar"][1:7]], [c["ad"] for c in ORNEK["calismalar"]])
        self.assertEqual(k["gruplar"][7]["shapes"][0]["text"], "Özet (örnek)")
        y = self.yazilar("oran")
        for yazi in ("Örnek veri (uydurma)", "Çalışma", "Deney lehine", "Kontrol lehine"):
            self.assertIn(yazi, y)
        self.assertEqual(self.d["sekiller"], sum(len(g["shapes"]) for g in k["gruplar"]))
        self.assertIsNone(self.d["bilinmeyen"])

    def test_kaynak_yoksa_taslak_notu_varsa_kaynak_satiri(self):
        self.assertEqual(self.d["sabitler"]["taslak"], "Taslak: veriler kaynaktan doğrulanmadı")
        for ad in ("oran", "fark", "bos", "onbes"):
            son = self.o[ad]["gruplar"][-1]
            self.assertEqual((son["ad"], [s["text"] for s in son["shapes"]]), ("alt", [self.d["sabitler"]["taslak"]]), ad)
            self.assertTrue(self.o[ad]["taslak"])
        k = self.o["kaynakli"]
        self.assertEqual([s["text"] for s in k["gruplar"][-1]["shapes"]], ["Kaynak: Örnek ve ark. 2020, s. 7"])
        self.assertFalse(k["taslak"])
        self.assertNotIn(self.d["sabitler"]["taslak"], self.yazilar("kaynakli"))

    def test_on_bes_calisma_sigar(self):
        k = self.o["onbes"]
        ys = [s["y"] for s in k["satirlar"]] + [k["elmas"]["y"]]
        self.assertEqual(ys, sorted(ys))
        self.assertLess(k["elmas"]["y"] + k["elmas"]["yari"], 71, "son satır eksenin üstünde kalır")
        self.assertGreaterEqual(min(b - a for a, b in zip(ys, ys[1:])), k["punto"], "satırlar üst üste binmez")
        self.assertGreaterEqual(k["punto"], 2.3)
        adlar = [g["shapes"][0]["text"] for g in k["gruplar"][1:16]]
        self.assertTrue(all(len(a) <= 40 for a in adlar))
        self.assertTrue(all(a.endswith("…") for a in adlar), "sütuna sığmayan ad kısaltılır")
        self.assertGreater(self.o["oran"]["satirH"], k["satirH"], "az çalışmada satırlar daha yüksek")

    def test_calisma_yoksa_bos_grafik_ve_not(self):
        k = self.o["bos"]
        self.assertEqual(k["uyarilar"], ["calisma-yok"])
        self.assertIn("Orman grafiği: çizilecek çalışma verisi yok", self.yazilar("bos"))
        self.assertEqual(k["satirlar"], [])


class Sayfalar(unittest.TestCase):
    def test_tahtayi_yukleyen_her_sayfa_kavram_js_i_tahtadan_once_yukler(self):
        # Öğrenci sürümünde (SURUM-TURU: ogrenci) ders hazırlama sayfası yoktur; öğretmen sürümünde olmak zorundadır.
        try:
            with open(os.path.join(KOK, "SURUM-TURU"), encoding="utf-8") as f:
                ogrenci_surumu = f.read().strip().lower() == "ogrenci"
        except OSError:
            ogrenci_surumu = False
        for sayfa in ("canli.html", "index.html") + (() if ogrenci_surumu else ("sihirbaz.html",)):
            with open(os.path.join(KOK, sayfa), encoding="utf-8") as f:
                betikler = re.findall(r'<script[^>]+src="(js/[^"?]+)', f.read())
            self.assertIn("js/board.js", betikler, sayfa)
            self.assertIn("js/kavram.js", betikler, sayfa)
            self.assertLess(betikler.index("js/kavram.js"), betikler.index("js/board.js"), sayfa)

    def test_oynatici_onbellegi_kavram_js_i_tasir(self):
        with open(os.path.join(KOK, "onbellek-listesi.json"), encoding="utf-8") as f:
            self.assertIn("js/kavram.js", json.load(f)["files"])

    def test_tahta_sablonu_tek_aramayla_bulur(self):
        with open(os.path.join(KOK, "js", "board.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertEqual(len(re.findall(r"AT\.kavram\.SABLONLAR", js)), 2, "kavramsal kayıt yalnız sablonBul içinde aranır")
        self.assertIn("const sablon = sablonBul(c.template);", js)


@unittest.skipUnless(shutil.which("node"), "Node yok")
class SablonArama(unittest.TestCase):
    def test_sablon_bul(self):
        betik = r"""
global.window = {};
require(process.argv[1]); require(process.argv[2]);
const B = window.AT.Board.sablonBul;
window.AT.anatomi = { SABLONLAR: { dis: { ad: 'Diş' } } };
console.log(JSON.stringify([B('orman-grafigi'), B('dis'), B('yok'), B(''), B(null), B('constructor'), B('toString')].map((x) => x && x.tur)));
"""
        cikti = subprocess.run(["node", "-e", betik, os.path.join(KOK, "js", "kavram.js"), os.path.join(KOK, "js", "board.js")],
                               capture_output=True, text=True, encoding="utf-8", check=True).stdout
        self.assertEqual(json.loads(cikti), ["kavram", "anatomik", None, None, None, None, None])


# ---------- Gerçek tahtada (isteğe bağlı) ----------
@unittest.skipUnless(tarayici.var(), "Playwright/Chromium yok")
class Tahtada(unittest.TestCase):
    OLC = """() => { const w = document.querySelector('.board-visual .board-draw'); if (!w) return null;
      const g = w.querySelector('.kv-sablon');
      return { kavramsal: w.classList.contains('kavramsal'), sablon: w.dataset.sablon, viewBox: w.querySelector('svg').getAttribute('viewBox'),
        sekil: g ? g.children.length : 0, kare: g ? g.querySelectorAll('rect').length : 0,
        yazilar: g ? [...g.querySelectorAll('text')].map((t) => t.textContent) : [],
        canlanan: g ? g.querySelectorAll('.stroke-in, .fade-in').length : 0, butunSolar: !!g && g.classList.contains('fade-in'),
        gecikmeler: g ? [...new Set([...g.children].map((n) => n.style.animationDelay).filter(Boolean))].length : 0,
        ustune: w.querySelectorAll('svg > [data-sid]').length, anatomik: w.classList.contains('anatomik') }; }"""

    def ciz(self, sayfa, komut, hemen=False):
        sayfa.evaluate("([c, h]) => { window.__tahta().run(c, h); }", [komut, hemen])
        return sayfa.evaluate(self.OLC)

    def test_canli_tahtada_cizilir_ve_satir_satir_belirir(self):
        with tarayici.tahta_sayfasi("canli") as sayfa:
            hatalar = []
            sayfa.on("pageerror", lambda e: hatalar.append(str(e)))
            d = self.ciz(sayfa, ciz(ORNEK))
            self.assertEqual((d["kavramsal"], d["sablon"], d["viewBox"], d["anatomik"]), (True, "orman-grafigi", "0 0 160 90", False))
            self.assertEqual(d["kare"], 6)
            for yazi in ("Örnek A 2001", "0,72 [0,51; 1,02]", "Özet (örnek)", "Taslak: veriler kaynaktan doğrulanmadı", "Deney lehine"):
                self.assertIn(yazi, d["yazilar"])
            self.assertEqual(d["canlanan"], d["sekil"], "her şekil belirerek gelir")
            self.assertFalse(d["butunSolar"])
            self.assertGreaterEqual(d["gecikmeler"], 9, "çerçeve, altı çalışma, özet ve alt yazı sırayla")
            # Aynı veri yeniden gelirse çizim yeniden canlanmaz.
            d = self.ciz(sayfa, ciz(ORNEK))
            self.assertEqual((d["canlanan"], d["kare"]), (0, 6))
            # Başka veri: yeni grafik bütün olarak solarak gelir (satır satır değil).
            d = self.ciz(sayfa, ciz(FARK, gecis=2))
            self.assertEqual((d["butunSolar"], d["canlanan"], d["kare"]), (True, 0, 3))
            # ekle:true şablonun üstüne şekil ekler; şablon yerinde kalır.
            d = self.ciz(sayfa, {"type": "draw", "ekle": True, "shapes": [{"id": "not", "kind": "kutu", "x": 120, "y": 60, "w": 36, "text": "Örnek not"}]})
            self.assertEqual((d["kavramsal"], d["kare"], d["ustune"]), (True, 3, 1))
            # Etkileşim alanları kavramsal şablonda yok sayılır (hata vermez).
            d = self.ciz(sayfa, ciz(ORNEK, isaretle={"soru": "?"}, etiket_surukle={"etiketler": ["x"]}, variant="x", gecis=3))
            self.assertEqual(d["kare"], 6)
            # Bozuk veri sayfayı düşürmez.
            for bozuk in [v for _, v, _ in BOZUKLAR]:
                self.ciz(sayfa, ciz(bozuk), True)
            self.assertEqual(hatalar, [])

    def test_hemen_cizimde_ve_az_hareket_ayarinda_canlandirma_yok(self):
        with tarayici.tahta_sayfasi("canli") as sayfa:
            d = self.ciz(sayfa, ciz(ORNEK), True)
            self.assertEqual((d["canlanan"], d["kare"]), (0, 6))
            sayfa.evaluate("() => window.__tahta().run({type: 'clear'}, true)")
            sayfa.emulate_media(reduced_motion="reduce")
            d = self.ciz(sayfa, ciz(ORNEK))
            self.assertEqual((d["canlanan"], d["kare"]), (0, 6), "az hareket isteyen kullanıcıda hepsi birden görünür")

    def test_oynaticida_da_cizilir_bilinmeyen_sablon_cizilmez(self):
        with tarayici.tahta_sayfasi("oynatici") as sayfa:
            d = self.ciz(sayfa, ciz(degis(kaynak={"makale": "ornek-2020", "sayfa": 7, "ad": "Örnek ve ark. 2020"})), True)
            self.assertEqual((d["kavramsal"], d["kare"]), (True, 6))
            self.assertIn("Kaynak: Örnek ve ark. 2020, s. 7", d["yazilar"])
            self.assertNotIn("Taslak: veriler kaynaktan doğrulanmadı", d["yazilar"])
            d = self.ciz(sayfa, {"type": "draw", "template": "kanit-piramidi", "veri": {}}, True)
            self.assertEqual((d["kavramsal"], d["sekil"]), (False, 0), "bilinmeyen şablon bugünkü gibi boş çizilir")


if __name__ == "__main__":
    unittest.main()

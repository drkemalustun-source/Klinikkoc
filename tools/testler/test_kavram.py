"""Kavramsal şablonlar (4.1.3, Aşama 7): veriyle beslenen çizimler; ilk şablon orman grafiği.

  - Sözlük ve denetleyici: verinin şeması schema/tahta-komutlari.json → kavram_sablonlari; tools/komut_denetle.py
    aynı şemayla denetler. Şablonu kullanan ders gereken_surum 4.1.3 taşır.
  - Kaynak kuralı: veri.kaynak dersin makale listesine bağlanır (kavram_kaynagini_bagla).
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import copy
import json
import unittest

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


if __name__ == "__main__":
    unittest.main()

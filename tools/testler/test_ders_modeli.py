"""Tek ders modeli (tools/ders_modeli.py), okuma tarafı: 4.1.3, Aşama 4.

Program artık dersi yalnız modelden okur (karne, vaka denetimi, eğitmen araçları, ana ekran). Eski okuyucular bu
dosyada DONDURULMUŞ kopyalarıyla durur (eski_… işlevleri: geçişten önceki kod, kelimesi kelimesine); geçişten önceki
commit'te aynı test programın o günkü (eski) işlevleriyle de geçmiştir.
Her test dersi için üç şey yan yana karşılaştırılır ve aynı sonucu (ya da aynı türden hatayı) vermelidir:
    dondurulmuş eski okuyucu  =  ders modeli  =  programın bugün kullandığı işlev
Dersler: örnek ders (iki dosya), yalnız egitmen.json, yalnız ders.json, hedefi boş egitmen.json + ders.json,
"Kendi makalelerim", sihirbazın paketlediği ders, görselli/sayfa görüntülü ders, boş klasör, olmayan klasör,
bozuk egitmen.json, bozuk ders.json.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import copy
import importlib.util
import json
import shutil
import tempfile
import unittest

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))

import ana_ekran  # noqa: E402,F401
import depo_json  # noqa: E402
import ders_modeli  # noqa: E402
import ders_paketi  # noqa: E402
import karne  # noqa: E402
import makale_bulucu  # noqa: E402
import sihirbaz as sh  # noqa: E402
import vaka_denetle  # noqa: E402

ORNEK = os.path.join(KOK, "ornek-dersler", "peri-implantitis-cerrahi")
_json_oku = depo_json.oku_kati


# ---------- Dondurulmuş eski okuyucular (4.1.2; değiştirilmez) ----------
def eski_karne_hedefleri(ders_klasoru):
    """tools/karne.py ders_hedefleri"""
    eg = os.path.join(ders_klasoru, "egitmen.json")
    if os.path.exists(eg):
        h = _json_oku(eg).get("hedefler") or []
        if h:
            return [{"id": x["id"], "baslik": x.get("baslik"), "bloom": x.get("bloom")} for x in h]
    d = os.path.join(ders_klasoru, "ders.json")
    if os.path.exists(d):
        dj = _json_oku(d)
        return [{"id": s["id"], "baslik": s.get("text"), "bloom": s.get("bloom")}
                for g in dj.get("goals") or [] for s in g.get("subgoals") or []]
    return []


def eski_vaka_bilgisi(klasor):
    """tools/vaka_denetle.py ders_bilgisi (klasör bulunduktan sonraki bölümü)"""
    hedefler, bolumler, yanilgilar = set(), set(), set()
    for ad in ("ders.json", "egitmen.json"):
        yol = os.path.join(klasor, ad)
        if not os.path.exists(yol):
            continue
        d = _json_oku(yol)
        for g in d.get("goals") or []:
            hedefler.add(g.get("id"))
            hedefler.update(s.get("id") for s in g.get("subgoals") or [])
        for s in d.get("sections") or []:
            bolumler.add(s.get("id"))
        for h in d.get("hedefler") or []:
            hedefler.add(h.get("id"))
        for y in (d.get("yanilgilar") or []) + (d.get("misconceptions") or []):
            yanilgilar.add(y.get("id"))
    return os.path.isdir(klasor), hedefler, bolumler, yanilgilar


def eski_egitmen_json(klasor):
    """tools/tahta-mcp.py egitmen_json (kişisel kitaplığı kurma yan etkisi dışında)"""
    yol = os.path.join(klasor, "egitmen.json")
    return _json_oku(yol) if os.path.exists(yol) else None


def eski_ders_json(klasor, ders):
    """tools/tahta-mcp.py ders_json"""
    yol = os.path.join(klasor, "ders.json")
    if os.path.exists(yol):
        return _json_oku(yol)
    eg = eski_egitmen_json(klasor)
    if not eg:
        raise ValueError("Ders bulunamadı: %s. dersler aracıyla listeye bak." % ders)
    assets = {k: {"src": g["src"], "caption": "%s. %s" % (g.get("baslik", k), g.get("aciklama", "")),
                  "alt": g.get("aciklama")} for k, g in (eg.get("gorseller") or {}).items()}
    kay = eg.get("kaynak") or {}
    if kay.get("sayfaGorseli"):
        for i in range(1, int(kay.get("sayfaSayisi") or 0) + 1):
            nn = "%02d" % i
            assets["sayfa-" + nn] = {"src": kay["sayfaGorseli"].replace("{nn}", nn), "caption": "Kaynak, sayfa %d" % i}
    return {"id": ders, "title": eg.get("baslik"), "level": eg.get("duzey"), "source": kay,
            "goals": eg.get("hedefler"), "sections": [], "assets": assets, "_canli": True}


def eski_hazirla_yedek_hedefler(d):
    """tools/tahta-mcp.py ar_egitmen_hazirla: egitmen.json yoksa hedefler"""
    return [{"id": s["id"], "baslik": s.get("text")} for g in d.get("goals", []) for s in g.get("subgoals", [])]


def eski_hazirla_kart(klasor, ders):
    """tools/tahta-mcp.py ar_egitmen_hazirla: ders kartının dosyalardan okunan alanları"""
    eg = eski_egitmen_json(klasor)
    d = eski_ders_json(klasor, ders)
    if not eg:
        eg = {"egitmen": "inci", "izinliEgitmenler": ["inci", "mercan"], "hedefler": eski_hazirla_yedek_hedefler(d)}
    return {"baslik": eg.get("baslik") or d.get("title"), "duzey": eg.get("duzey"),
            "kaynak": eg.get("kaynak") or d.get("source"), "hedefler": eg.get("hedefler"),
            "gorseller": {k: v.get("aciklama") for k, v in (eg.get("gorseller") or {}).items()}
            or {k: v.get("caption") for k, v in (d.get("assets") or {}).items()},
            "hazir_anlatim_bolumleri": [s["id"] for s in d.get("sections", [])]}


def eski_ders_oku_ozeti(klasor, ders):
    """tools/tahta-mcp.py ar_ders_oku: bölüm verilmeden dönen özet"""
    d = eski_ders_json(klasor, ders)
    return {"ders": d.get("id"), "baslik": d.get("title"), "duzey": d.get("level"), "kaynak": d.get("source"),
            "hedefler": d.get("goals"),
            "bolumler": [{"bolum": s["id"], "baslik": s.get("title"), "hedefler": s.get("goals"),
                          "adim": len(s.get("steps", []))} for s in d.get("sections", [])],
            "gorseller": {k: {"aciklama": v.get("alt"), "altyazi": v.get("caption")}
                          for k, v in (d.get("assets") or {}).items() if not k.startswith("sayfa-")},
            "not": "Kaynağın bir sayfasını okumak için ders_oku'yu sayfa ile çağır." if eski_egitmen_json(klasor) else None}


def eski_ana_ekran_alanlari(klasor, ders):
    """tools/ana_ekran.py dersler: dosyalardan okunan alanlar"""
    eg = depo_json.oku(os.path.join(klasor, "egitmen.json"), {}) or {}
    dj = depo_json.oku(os.path.join(klasor, "ders.json"), {}) or {}
    return {"baslik": eg.get("baslik") or dj.get("title") or ders,
            "duzey": eg.get("duzey") or dj.get("level"),
            "hedef": len(eg.get("hedefler") or []) or sum(len(g.get("subgoals") or []) for g in dj.get("goals") or [])}


# ---------- Yardımcılar ----------
def sonuc(islev, *a):
    """İşlevin sonucu ya da ('HATA', hata türü): eski ve yeni aynı durumda aynı türden hata vermeli."""
    try:
        return islev(*a)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        if os.environ.get("MODEL_TEST_HATA"):
            import traceback; traceback.print_exc()
        return ("HATA", "ValueError" if isinstance(e, ValueError) else type(e).__name__)


def _yaz(yol, veri):
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    with open(yol, "w", encoding="utf-8") as f:
        if isinstance(veri, str):
            f.write(veri)
        else:
            json.dump(veri, f, ensure_ascii=False)


def _mcp(kok):
    spec = importlib.util.spec_from_file_location("tahta_mcp_model", os.path.join(KOK, "tools", "tahta-mcp.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.KOK = kok
    return m


class Dersler(unittest.TestCase):
    """Bütün test derslerini geçici bir program klasörüne kurar."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.kok = os.path.join(cls.tmp.name, "program")
        cls.lessons = os.path.join(cls.kok, "lessons")
        os.makedirs(cls.lessons)
        shutil.copytree(os.path.join(KOK, "egitmenler"), os.path.join(cls.kok, "egitmenler"))  # egitmen_hazirla kuralları okur
        cls.eski = (ders_paketi.KOK, vaka_denetle.KOK, makale_bulucu.KOK)
        ders_paketi.KOK = vaka_denetle.KOK = makale_bulucu.KOK = cls.kok
        cls.ortam = {k: os.environ.get(k) for k in ("KLINIK_KOC_VERI", "KLINIK_KOC_MAKALE")}
        os.environ["KLINIK_KOC_VERI"] = os.path.join(cls.tmp.name, "veri")
        os.environ["KLINIK_KOC_MAKALE"] = os.path.join(cls.tmp.name, "Makaleler")
        eg = depo_json.oku_kati(os.path.join(ORNEK, "egitmen.json"))
        dj = depo_json.oku_kati(os.path.join(ORNEK, "ders.json"))
        k = lambda *a: os.path.join(cls.lessons, *a)  # noqa: E731
        shutil.copytree(ORNEK, k("ikisi"))
        _yaz(k("yalniz-egitmen", "egitmen.json"), eg)
        _yaz(k("yalniz-ders", "ders.json"), dj)
        _yaz(k("bos-hedef", "egitmen.json"), dict(eg, hedefler=[]))
        _yaz(k("bos-hedef", "ders.json"), dj)
        _yaz(k("kendi", "egitmen.json"), makale_bulucu.KENDI_EGITMEN)
        _yaz(k("kendi", "kaynaklar", "kaynaklar.json"), {"kaynaklar": []})
        gorselli = copy.deepcopy(eg)
        gorselli["kaynak"] = dict(gorselli.get("kaynak") or {}, sayfaGorseli="kaynak/sayfa-{nn}.png", sayfaSayisi=3)
        gorselli["gorseller"] = {"sekil-1": {"src": "gorseller/sekil-1.png", "baslik": "Şekil 1", "aciklama": "Defekt",
                                             "makaleden": {"kaynak": "K1", "sayfa": 4}},
                                 "foto": {"src": "gorseller/foto.jpg"}}
        gorselli["bolumler"] = [{"id": "b1", "baslik": "Giriş", "hedefler": ["H1.a"]}, {"baslik": "Kapanış"}]
        _yaz(k("gorselli", "egitmen.json"), gorselli)
        _yaz(k("gorselli", "kaynaklar", "kaynaklar.json"), {"kaynaklar": [{"id": "K1", "doi": "10.1000/k1", "kisa": "Su 2010"}]})
        os.makedirs(k("bos"))
        _yaz(k("bozuk-egitmen", "egitmen.json"), "{bozuk")
        _yaz(k("bozuk-egitmen", "ders.json"), dj)
        _yaz(k("bozuk-ders", "egitmen.json"), eg)
        _yaz(k("bozuk-ders", "ders.json"), "{bozuk")
        _yaz(k("bozuk-ders-bos-hedef", "egitmen.json"), dict(eg, hedefler=[]))
        _yaz(k("bozuk-ders-bos-hedef", "ders.json"), "[1, 2")
        # Sihirbazın paketleyip bu bilgisayara kurduğu ders (yalnız egitmen.json üretir)
        sh.yeni("akut-lezyon", "Akut periodontal lezyonlar")
        t = sh.taslak_oku("akut-lezyon")
        t["kaynaklar"].append({"id": "K1", "doi": "10.1000/k1", "kisa": "Su 2010", "baslik": "Kontur", "rol": "ana"})
        sh.taslak_yaz("akut-lezyon", t)
        sh.oge_kaydet("akut-lezyon", "hedefler", {"baslik": "Nekrotizan gingivitisi ayırt eder", "bloom": "cozumle"})
        sh.oge_kaydet("akut-lezyon", "hedefler", {"baslik": "Tedaviyi açıklar", "bloom": "anla"})
        sh.paketle("akut-lezyon", cikis=os.path.join(cls.tmp.name, "paketler"))
        cls.sihirbaz_dersi = "ozel-akut-lezyon"
        assert os.path.exists(k(cls.sihirbaz_dersi, "egitmen.json")), "sihirbaz dersi kurulmadı"
        cls.dersler = sorted(a for a in os.listdir(cls.lessons) if os.path.isdir(k(a))) + ["yok"]
        cls.m = _mcp(cls.kok)

    @classmethod
    def tearDownClass(cls):
        ders_paketi.KOK, vaka_denetle.KOK, makale_bulucu.KOK = cls.eski
        for a, v in cls.ortam.items():
            if v is None:
                os.environ.pop(a, None)
            else:
                os.environ[a] = v
        cls.tmp.cleanup()

    def klasor(self, ders):
        return os.path.join(self.lessons, ders)

    def model(self, ders, kati=True):
        return ders_modeli.oku(self.klasor(ders), kimlik=ders, kati=kati)


class EskiVeYeniOkuyucuAyni(Dersler):
    def test_ders_listesi_beklenen(self):
        self.assertEqual(len(self.dersler), 12)
        self.assertIn(self.sihirbaz_dersi, self.dersler)

    def test_karne_hedefleri(self):
        dolu = 0
        for ders in self.dersler:
            with self.subTest(ders=ders):
                eski = sonuc(eski_karne_hedefleri, self.klasor(ders))
                self.assertEqual(sonuc(self.model(ders).hedefler), eski)
                self.assertEqual(sonuc(karne.ders_hedefleri, self.klasor(ders)), eski)
                dolu += bool(eski) and eski[0] != "HATA"
        self.assertGreaterEqual(dolu, 8)

    def test_vaka_denetiminin_kimlikleri(self):
        for ders in self.dersler:
            with self.subTest(ders=ders):
                eski = sonuc(eski_vaka_bilgisi, self.klasor(ders))
                d = self.model(ders)
                yeni = sonuc(lambda: (os.path.isdir(d.klasor), d.hedef_kimlikleri(), d.bolum_kimlikleri(), d.yanilgi_kimlikleri()))
                self.assertEqual(yeni, eski)
                self.assertEqual(sonuc(vaka_denetle.ders_bilgisi, ders), eski)
        # üst hedefler de sayılır (H1 ve H1.a), bölümler ve yanılgılar okunur
        _, hedefler, bolumler, yanilgilar = eski_vaka_bilgisi(self.klasor("ikisi"))
        self.assertTrue({"H1", "H1.a"} <= hedefler)
        self.assertIn("giris", bolumler)
        self.assertTrue(yanilgilar)

    def test_oynatici_gorunumu_ders_json_koprusu(self):
        def yeni(ders):
            g = self.model(ders).oynatici_gorunumu()
            if g is None:
                raise ValueError("Ders bulunamadı")
            return g
        for ders in self.dersler:
            with self.subTest(ders=ders):
                eski = sonuc(eski_ders_json, self.klasor(ders), ders)
                self.assertEqual(sonuc(yeni, ders), eski)
                self.assertEqual(sonuc(self.m.ders_json, ders), eski)
                self.assertEqual(sonuc(self.m.egitmen_json, ders), sonuc(eski_egitmen_json, self.klasor(ders)))
                self.assertEqual(sonuc(lambda: self.model(ders).egitmen_json), sonuc(eski_egitmen_json, self.klasor(ders)))
        g = eski_ders_json(self.klasor("gorselli"), "gorselli")
        self.assertEqual(sorted(g["assets"]), ["foto", "sayfa-01", "sayfa-02", "sayfa-03", "sekil-1"])

    def test_egitmen_hazirla_yedek_hedefleri(self):
        for ders in self.dersler:
            with self.subTest(ders=ders):
                eski = sonuc(lambda: eski_hazirla_yedek_hedefler(eski_ders_json(self.klasor(ders), ders)))
                d = self.model(ders)
                if isinstance(eski, tuple) or d.ders_json is None:
                    continue  # ders açılmıyor ya da yedek yalnız ders.json'lı derste kullanılır
                self.assertEqual(d.alt_hedefler(), eski)
        self.assertEqual(len(self.model("yalniz-ders").alt_hedefler()), 22)

    def test_egitmen_hazirla_ders_karti(self):
        """egitmen_hazirla'nın döndürdüğü ders kartı (dosyalardan okunan alanlar) eski kodla aynı."""
        for ders in self.dersler:
            with self.subTest(ders=ders):
                eski = sonuc(eski_hazirla_kart, self.klasor(ders), ders)
                yeni = sonuc(lambda: json.loads(self.m.ar_egitmen_hazirla({"ders": ders})["content"][0]["text"])["ders"])
                if isinstance(eski, tuple):
                    self.assertEqual(yeni, eski)
                else:
                    self.assertEqual({a: yeni.get(a) for a in eski}, eski)

    def test_ders_oku_ozeti(self):
        for ders in self.dersler:
            with self.subTest(ders=ders):
                eski = sonuc(eski_ders_oku_ozeti, self.klasor(ders), ders)
                yeni = sonuc(lambda: json.loads(self.m.ar_ders_oku({"ders": ders})["content"][0]["text"]))
                self.assertEqual(yeni, eski)

    def test_ana_ekran_alanlari(self):
        for ders in self.dersler:
            with self.subTest(ders=ders):
                eski = eski_ana_ekran_alanlari(self.klasor(ders), ders)
                d = self.model(ders, kati=False)
                self.assertEqual({"baslik": d.baslik or ders, "duzey": d.duzey, "hedef": d.hedef_sayisi()}, eski)
        self.assertEqual(self.model("bozuk-egitmen", kati=False).hedef_sayisi(), 22)

    def test_gercek_ornek_ders_klasoru(self):
        """Depodaki örnek ders yerinden (ornek-dersler/) okunur; vaka denetimi oradan bulur."""
        eski = (vaka_denetle.KOK,)
        vaka_denetle.KOK = KOK
        try:
            self.assertEqual(vaka_denetle.ders_bilgisi("peri-implantitis-cerrahi"), eski_vaka_bilgisi(ORNEK))
        finally:
            vaka_denetle.KOK, = eski
        self.assertEqual(ders_modeli.oku(ORNEK).hedefler(), eski_karne_hedefleri(ORNEK))
        self.assertEqual(ders_modeli.oku(ORNEK).kimlik, "peri-implantitis-cerrahi")


class Model(Dersler):
    def test_dosyalar_yalniz_istenince_okunur(self):
        """egitmen.json'da hedef varsa ders.json hiç okunmaz (eski karne okuyucusu gibi): bozuk ders.json karneyi bozmaz."""
        d = self.model("bozuk-ders")
        self.assertEqual(len(d.hedefler()), 22)
        with self.assertRaises(ValueError):
            d.hedef_kimlikleri()
        self.assertEqual(self.model("bozuk-ders", kati=False).hedef_kimlikleri(), self.model("yalniz-egitmen").hedef_kimlikleri())

    def test_var_ve_kart(self):
        self.assertFalse(self.model("bos").var)
        self.assertFalse(self.model("yok").var)
        d = self.model("ikisi")
        self.assertTrue(d.var)
        self.assertEqual((d.kimlik, d.egitmen), ("ikisi", "mercan"))
        self.assertEqual(d.baslik, d.egitmen_json["baslik"])
        self.assertEqual(self.model("yalniz-ders").baslik, d.ders_json["title"])
        self.assertIsNone(self.model("yalniz-ders").egitmen)

    def test_hazir_bolumler(self):
        b = self.model("ikisi").hazir_bolumler()
        self.assertEqual(len(b), 23)
        self.assertEqual(b[0], {"id": "giris", "baslik": "Bu makale nasıl bir çalışma?", "hedefler": ["H1.a"], "adim": b[0]["adim"]})
        self.assertGreater(b[0]["adim"], 0)
        self.assertEqual(self.model("yalniz-egitmen").hazir_bolumler(), [])

    def test_bolum_plani_sirasi(self):
        """Plan: ders.json bölümleri → egitmen.json 'bolumler' → egitmen.json 'oturumlar'; hiçbiri yoksa None."""
        p = self.model("ikisi").bolum_plani()
        self.assertEqual((p["kaynak"], len(p["bolumler"])), ("ders.json", 23))
        self.assertEqual(p["bolumler"][1], {"id": "kanit", "baslik": "Kanıt çeşitliliği ve genelleme sınırı"})
        p = self.model("gorselli").bolum_plani()
        self.assertEqual(p, {"kaynak": "bolumler", "bolumler": [{"id": "b1", "baslik": "Giriş"}, {"baslik": "Kapanış"}]})
        p = self.model("yalniz-egitmen").bolum_plani()
        self.assertEqual((p["kaynak"], [b["id"] for b in p["bolumler"]]), ("oturumlar", ["G1", "G2", "G3"]))
        self.assertEqual(p["bolumler"][0]["baslik"], "Makaleyi ve başarıyı birlikte okuma")
        for ders in ("kendi", self.sihirbaz_dersi, "bos", "yok"):
            self.assertIsNone(self.model(ders).bolum_plani(), ders)

    def test_bolum_plani_bozuk_girdide_hata_vermez(self):
        k = os.path.join(self.tmp.name, "plan-bozuk")
        _yaz(os.path.join(k, "egitmen.json"), {"oturumlar": [None, "x", {"id": "a"}, {"baslik": "  "}, {"id": True, "baslik": "Tek"}],
                                                "bolumler": "yok"})
        self.assertEqual(ders_modeli.oku(k).bolum_plani(), {"kaynak": "oturumlar", "bolumler": [{"baslik": "Tek"}]})
        _yaz(os.path.join(k, "egitmen.json"), {"oturumlar": {"a": 1}})
        self.assertIsNone(ders_modeli.oku(k).bolum_plani())

    def test_gorseller_ve_kaynaklar(self):
        g = self.model("gorselli").gorseller()
        self.assertEqual(sorted(g), ["foto", "sekil-1"])
        self.assertEqual(g["sekil-1"]["makaleden"], {"kaynak": "K1", "sayfa": 4})
        self.assertEqual(g["sekil-1"]["nereden"], "egitmen.json")
        self.assertEqual([x["id"] for x in self.model("gorselli").kaynaklar()], ["K1"])
        self.assertEqual(self.model("kendi").kaynaklar(), [])
        self.assertEqual(self.model("yalniz-ders").kaynaklar(), [])
        ikisi = self.model("ikisi").gorseller()
        self.assertTrue(ikisi)
        self.assertFalse([a for a in ikisi if a.startswith("sayfa-")])
        self.assertTrue(all(v["nereden"] == "ders.json" for v in ikisi.values()))

    def test_model_dosyaya_yazmaz(self):
        once = {}
        for kok, _, dosyalar in os.walk(self.klasor("ikisi")):
            for f in dosyalar:
                y = os.path.join(kok, f)
                once[y] = (os.path.getsize(y), os.path.getmtime(y))
        d = self.model("ikisi")
        d.hedefler(), d.hedef_kimlikleri(), d.bolum_plani(), d.gorseller(), d.kaynaklar(), d.oynatici_gorunumu()
        sonra = {}
        for kok, _, dosyalar in os.walk(self.klasor("ikisi")):
            for f in dosyalar:
                y = os.path.join(kok, f)
                sonra[y] = (os.path.getsize(y), os.path.getmtime(y))
        self.assertEqual(once, sonra)


if __name__ == "__main__":
    unittest.main()

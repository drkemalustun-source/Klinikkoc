"""Ders sonu testleri: tamamlama raporu, tekrar kartları, depolama sınırı, arşivle → geri yükle.
Çalıştırma:  python -m unittest discover -s tools/testler -v   (internete çıkmaz)
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import importlib.util
import json
import tempfile
import unittest
os.environ.setdefault("KLINIK_KOC_ANLAM_KURMA", "1")  # testler anlam aramasını arka planda kurmaya kalkmasın
import zipfile

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bilgi_bankasi  # noqa: E402
import ders_paketi  # noqa: E402
import ders_sonu as ds  # noqa: E402
import degerlendirme as dg  # noqa: E402
import makale_sekil  # noqa: E402
import makale_bulucu as mb  # noqa: E402
from test_makale import makale_pdf  # noqa: E402

PYPDF = importlib.util.find_spec("pypdf") is not None
DERS = "akut-ders"
DOI = "10.1111/jcpe.12946"

EGITMEN = {
    "surum": 1, "baslik": "Akut periodontal lezyonlar", "duzey": "Lisans", "egitmen": "inci",
    "kaynak": {"baslik": "Not", "sayfaMetni": "kaynak/sayfa-{nn}.txt", "sayfaSayisi": 1},
    "hedefler": [{"id": "H1", "baslik": "Nekrotizan gingivitisi tanır", "bloom": "anla"},
                 {"id": "H2", "baslik": "Apseyi ayırt eder", "bloom": "cozumle"}],
    "soruBankasi": [{"id": "S1", "metin": "Nekrotizan gingivitisin üç temel bulgusu nedir?", "tur": "acik",
                     "bloom": "hatirla", "hedef": "H1", "ornek_cevap": "Papil nekrozu, ağrı, kanama."},
                    {"id": "S2", "metin": "Kolay soru?", "tur": "acik", "hedef": "H1"}],
}
VAKA = {"id": "v1", "baslik": "Ağrılı diş eti", "basvuru": {"sikayet": "Üç gündür diş etim kanıyor"},
        "dugumler": [{"id": "tani", "tur": "karar", "soru": "En olası tanı hangisi?", "hedef": "H2",
                      "secenekler": [{"metin": "Periodontal apse", "sonuc": "dogru"},
                                     {"metin": "Gingivit", "sonuc": "yanlis"}]}]}


class DersSonuTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.kok = os.path.join(t, "program")
        os.makedirs(os.path.join(self.kok, "lessons"))
        self.eski = (mb.KOK, bilgi_bankasi.KOK, bilgi_bankasi.DIZIN, ders_paketi.KOK)
        mb.KOK = bilgi_bankasi.KOK = ders_paketi.KOK = self.kok
        bilgi_bankasi.DIZIN = os.path.join(self.kok, ".dizin", "bilgi.sqlite")
        anahtarlar = ("KLINIK_KOC_VERI", "KLINIK_KOC_KAYIT", "KLINIK_KOC_MAKALE", "HOME", "OneDrive")
        self.ortam = {k: os.environ.get(k) for k in anahtarlar}
        os.environ["KLINIK_KOC_VERI"] = os.path.join(t, "veri")
        os.environ["KLINIK_KOC_KAYIT"] = os.path.join(t, "veri", "kayitlar")
        os.environ["KLINIK_KOC_MAKALE"] = os.path.join(t, "ev", "Documents", "KlinikKoç Makaleler")
        os.environ["HOME"] = os.path.join(t, "ev")
        os.environ.pop("OneDrive", None)
        os.makedirs(os.path.join(t, "ev", "Documents"))
        self.arsiv = os.path.join(t, "arsiv")
        self.ders_kur()

    def tearDown(self):
        mb.KOK, bilgi_bankasi.KOK, bilgi_bankasi.DIZIN, ders_paketi.KOK = self.eski
        for k, v in self.ortam.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    # --- hazırlık ---
    def ders_kur(self):
        zip_yolu = os.path.join(self.tmp.name, "paket.zip")
        with zipfile.ZipFile(zip_yolu, "w") as z:
            z.writestr(DERS + "/egitmen.json", json.dumps(EGITMEN, ensure_ascii=False))
            z.writestr(DERS + "/kaynak/sayfa-01.txt", "Nekrotizan gingivitis papil nekrozu ağrı ve kanama ile seyreder.")
            z.writestr(DERS + "/kaynaklar/kaynaklar.json", json.dumps(
                {"kaynaklar": [{"id": "herrera", "doi": DOI, "kisa": "Herrera 2018"}]}))
            z.writestr(DERS + "/vakalar/v1.json", json.dumps(VAKA, ensure_ascii=False))
        ders_paketi.yukle(zip_yolu)
        # Bu bilgisayarda üretilenler: makale metni, ses
        mm = os.path.join(self.kok, "lessons", DERS, "makale-metin", "herrera")
        os.makedirs(mm)
        with open(os.path.join(mm, "sayfa-001.txt"), "w", encoding="utf-8") as f:
            f.write("Peri-implant text " * 200)
        os.makedirs(os.path.join(self.kok, "lessons", DERS, "audio"))
        with open(os.path.join(self.kok, "lessons", DERS, "audio", "a.mp3"), "wb") as f:
            f.write(b"\0" * 5000)
        self.pdf = os.path.join(mb.makale_klasoru(DERS), mb.dosya_adi({"doi": DOI}))
        os.makedirs(os.path.dirname(self.pdf))
        with open(self.pdf, "wb") as f:
            f.write(makale_pdf(DOI, "arsiv"))
        d = mb.durum_oku(DERS)
        d["kaynaklar"]["herrera"] = {"durum": "hazir", "nereden": "klasor", "dosya": self.pdf}
        mb.durum_yaz(DERS, d)
        bilgi_bankasi.dizinle([DERS], sessiz=True, yol=bilgi_bankasi.DIZIN)

    def kayit_ac(self):
        dp = ds.depo()
        kimlik = dp.kimlik_olustur("Ayşe Yılmaz", "123")
        c = lambda **x: dict(x, tarih="2026-11-01", en_yuksek=x.get("en_yuksek", 1))  # noqa: E731
        k = {"ogrenci": "Ayşe Yılmaz", "ders": DERS, "hedefler": {"H1": {"durum": "destekle_yapti"}},
             "yanilgilar": {"Y1": {"durum": "acik"}}, "guven": [], "sorular": [{"soru": "Ateş olur mu?"}],
             "testler": [], "vakalar": [{"vaka": "v1", "sonuc": "kotu", "tarih": "2026-11-01"}],
             "oturumlar": [{"tarih": "2026-11-01", "sure_dk": 25}, {"tarih": "2026-11-03", "sure_dk": 50}],
             "cevaplar": [c(soru="S1", hedef="H1", bloom="hatirla", puan=0, en_yuksek=2, ilk_deneme=True, tur="acik"),
                          c(soru="S1", hedef="H1", bloom="hatirla", puan=2, en_yuksek=2, ilk_deneme=False, tur="acik"),
                          c(soru="S2", hedef="H1", puan=1, ilk_deneme=True, tur="acik"),
                          c(vaka="v1", dugum="tani", soru="tani", hedef="H2", bloom="uygula", puan=0, ilk_deneme=True,
                            tur="vaka_karar")]}
        dp.yaz(kimlik, DERS, k)
        return kimlik

    # --- testler ---
    def test_sinir(self):
        self.assertEqual(ds.sinir_gb(), 2.0)
        self.assertEqual(ds.sinir_ayarla("0,5".replace(",", ".")), 0.5)
        self.assertEqual(ds.sinir_gb(), 0.5)
        for kotu in ("abc", 0, 5000):
            with self.assertRaises(ValueError):
                ds.sinir_ayarla(kotu)

    def test_depolama_ve_yerlesik(self):
        d = ds.depolama()
        satir = next(x for x in d["dersler"] if x["ders"] == DERS)
        self.assertGreater(satir["ders_bayt"], 5000)
        self.assertGreater(satir["dizin_bayt"], 0)
        self.assertGreater(satir["pdf_bayt"], 0)
        self.assertFalse(satir["yerlesik"])
        self.assertFalse(d["asildi"])
        self.assertEqual(d["arsiv_adaylari"], [DERS])
        ds.sinir_ayarla(0.1)
        with open(os.path.join(self.kok, "lessons", DERS, "audio", "buyuk.bin"), "wb") as f:
            f.truncate(int(0.11 * 1024 ** 3))  # seyrek dosya: diskte yer kaplamaz
        self.assertTrue(ds.depolama()["asildi"])
        with open(os.path.join(self.kok, "onbellek-listesi.json"), "w") as f:
            json.dump({"files": ["./", "lessons/%s/egitmen.json" % DERS]}, f)
        self.assertTrue(ds.yerlesik_mi(DERS))
        self.assertEqual(ds.depolama()["arsiv_adaylari"], [])
        with self.assertRaises(ValueError):
            ds.arsivle(DERS, cikis=self.arsiv)

    def test_soru_bilgisi(self):
        k = os.path.join(self.kok, "lessons", DERS)
        b = ds.soru_bilgisi(k, {"soru": "S1"})
        self.assertEqual(b["soru"], EGITMEN["soruBankasi"][0]["metin"])
        self.assertEqual(b["ornek_cevap"], "Papil nekrozu, ağrı, kanama.")
        v = ds.soru_bilgisi(k, {"vaka": "v1", "dugum": "tani", "soru": "tani"})
        self.assertEqual((v["soru"], v["dogru"], v["vaka_ozeti"]), ("En olası tanı hangisi?", [0], "Üç gündür diş etim kanıyor"))
        self.assertEqual(ds.soru_bilgisi(k, {"soru": "Bilinmeyen kısa soru"})["soru"], "Bilinmeyen kısa soru")

    def test_tamamlama_raporu_ve_kartlar(self):
        kimlik = self.kayit_ac()
        r = ds.tamamlama_raporu(kimlik, DERS, ogrenci_notu="Apseyi tekrar okuyacağım.")
        self.assertEqual(r["kart_sayisi"], 2)
        with open(r["dosya"], encoding="utf-8") as f:
            md = f.read()
        for parca in ("# Ders tamamlama raporu: Akut periodontal lezyonlar", "2 oturum, 2026-11-01 – 2026-11-03",
                      "toplam 1 saat 15 dakika", "## Zorlandığın konular", "H2 Apseyi ayırt eder",
                      "Açık kalan yanılgılar: Y1", "kötü sonuç", "Ateş olur mu?", "Apseyi tekrar okuyacağım.",
                      "Nekrotizan gingivitisin üç temel bulgusu nedir?"):
            self.assertIn(parca, md)
        k, _ = ds.depo().yukle(kimlik, DERS)
        self.assertTrue(k["tamamlandi"])
        kartlar = ds.kartlari_oku(kimlik)["kartlar"][DERS]
        self.assertEqual({x["soru"] for x in kartlar}, {"En olası tanı hangisi?", EGITMEN["soruBankasi"][0]["metin"]})
        self.assertLess(len(json.dumps(kartlar, ensure_ascii=False)), 3000)  # küçük kalır
        # Kart dosyası ders kaydı sanılmaz
        self.assertEqual(ds.depo().bilgi(kimlik)["dersler"], [DERS])
        # Zamanı gelmeden listede yok, gelince var
        self.assertEqual(ds.zamani_gelen_kartlar(kimlik), [])
        self.assertEqual(len(ds.zamani_gelen_kartlar(kimlik, "2099-01-01")), 2)
        # Tekrar düzeni: doğru → üst kutu, yanlış → 1. kutu; 4. kutuda doğru → öğrenildi
        kid = kartlar[0]["id"]
        self.assertEqual(ds.kart_sonucu(kimlik, DERS, kid, True)["kutu"], 2)
        self.assertEqual(ds.kart_sonucu(kimlik, DERS, kid, False)["kutu"], 1)
        for _ in range(3):
            ds.kart_sonucu(kimlik, DERS, kid, True)
        self.assertTrue(ds.kart_sonucu(kimlik, DERS, kid, True)["ogrenildi"])
        self.assertEqual(len(ds.zamani_gelen_kartlar(kimlik, "2099-01-01")), 1)
        with self.assertRaises(ValueError):
            ds.kart_sonucu(kimlik, DERS, "yok", True)
        # Rapor yeniden yazılınca kartın tekrar düzeni korunur
        ds.tamamlama_raporu(kimlik, DERS)
        self.assertTrue(next(x for x in ds.kartlari_oku(kimlik)["kartlar"][DERS] if x["id"] == kid)["ogrenildi"])

    def test_degerlendirme_formu(self):
        kimlik = self.kayit_ac()
        k, _ = ds.depo().yukle(kimlik, DERS)
        k["sorular"].append({"soru": "Lazer kullanılır mı?", "kaynakta_yok": True})
        ds.depo().yaz(kimlik, DERS, k)
        dg.claude_notu(kimlik, DERS, [{"tur": "soru", "ayrinti": "S2'nin örnek cevabı yok", "yer": "S2"},
                                      {"tur": "soru", "ayrinti": "S2'nin örnek cevabı yok", "yer": "S2"},  # tekrar
                                      {"tur": "uydurma", "ayrinti": "x"}])
        dg.otomatik_not(kimlik, DERS, {"tur": "teknik", "ayrinti": "tahta aracı hata verdi"})
        f = dg.form(DERS, kimlik)
        self.assertEqual(f["baslik"], "Akut periodontal lezyonlar")
        turler = [(t["tur"], t.get("kaynak")) for t in f["tespitler"]]
        self.assertEqual(turler[:2], [("soru", "claude"), ("diger", "claude")])
        self.assertIn(("teknik", "otomatik"), turler)
        self.assertTrue(any("Lazer" in t["ayrinti"] for t in f["tespitler"]))
        self.assertEqual(f["ozet"]["oturum"], 2)
        self.assertEqual(f["ozet"]["dakika"], 75)
        with self.assertRaises(ValueError):
            dg.kaydet(DERS, {}, kimlik)  # boş form
        r = dg.kaydet(DERS, {"anlatim": 4, "vaka_katki": 0, "hedef_acik": 9, "sure": "Uzun", "zorluk": "yok",
                             "begendim": "Vaka", "bilinmeyen": "x"}, kimlik, f["tespitler"][:1])
        form = r["form"]
        self.assertEqual(form["cevaplar"], {"anlatim": 4, "vaka_katki": 0, "sure": "Uzun", "begendim": "Vaka"})
        self.assertIsNone(r["mailto"])  # derste öğretmen adresi yok
        # Kimliksiz: ad, kimlik, ayırt edici yok
        ham = json.dumps(form, ensure_ascii=False)
        for gizli in ("Ayşe", kimlik, "123"):
            self.assertNotIn(gizli, ham)
        self.assertTrue(os.path.dirname(r["dosya"]).endswith("KlinikKoç Değerlendirmeler"))
        self.assertIn("KLINIKKOC-FORM", r["metin"])
        self.assertTrue(dg.form(DERS, kimlik)["gonderildi"])
        # Öğretmen adresi tanımlıysa e-posta bağlantısı hazırlanır
        yol = os.path.join(self.kok, "lessons", DERS, "egitmen.json")
        with open(yol, encoding="utf-8") as fh:
            eg = json.load(fh)
        eg["geriBildirim"] = {"eposta": "hoca@ornek.edu.tr", "sorular": ["Vaka fotoğrafları yeterli miydi?"]}
        with open(yol, "w", encoding="utf-8") as fh:
            json.dump(eg, fh, ensure_ascii=False)
        self.assertEqual(dg.form(DERS)["sorular"][-1]["metin"], "Vaka fotoğrafları yeterli miydi?")
        r2 = dg.kaydet(DERS, {"anlatim": 2, "ek1": "Hayır", "degistir": "Daha kısa"}, kimlik, [], ozet_ekle=False)
        self.assertTrue(r2["mailto"].startswith("mailto:hoca@ornek.edu.tr?subject="))
        self.assertNotIn("calisma_ozeti", r2["form"])
        # Öğretmen: e-postadan kaydedilmiş metin de okunur; aynı form iki kez sayılmaz
        posta = os.path.join(self.tmp.name, "posta.eml")
        with open(posta, "w", encoding="utf-8") as fh:
            fh.write("From: ogrenci\n\n" + r2["metin"])
        oz = dg.topla([r["klasor"], posta])
        self.assertEqual(oz["form_sayisi"], 2)
        self.assertIn("| Anlatım anlaşılırdı. | 2 | 3.0 | 0 | 1 | 0 | 1 | 0 |", oz["metin"])
        self.assertIn("Dersin uzunluğu: Kısa 0, Uygun 0, Uzun 1", oz["metin"])
        self.assertIn("S2'nin örnek cevabı yok", oz["metin"])
        self.assertIn("Vaka (Akut periodontal lezyonlar)", oz["metin"])
        self.assertIn("ek1: Hayır", oz["metin"])

    @unittest.skipUnless(makale_sekil.cizici_var(), "pypdfium2 yok")
    def test_makaleden_sekil(self):
        klasor = os.path.join(self.kok, "lessons", DERS)
        r = makale_sekil.tanimla(DERS, "sekil1", "herrera", 1, [0.1, 0.1, 0.9, 0.5], "Şekil 1", "Defekt sınıfları")
        with open(os.path.join(klasor, "egitmen.json"), encoding="utf-8") as fh:
            g = json.load(fh)["gorseller"]["sekil1"]
        self.assertEqual(g["src"], "gorseller/sekil1.png")
        self.assertEqual(g["makaleden"], {"kaynak": "herrera", "sayfa": 1, "bolge": [0.1, 0.1, 0.9, 0.5]})
        with self.assertRaises(ValueError):
            makale_sekil.gorsel_tanimi("../x", "herrera", 1)
        with self.assertRaises(ValueError):
            makale_sekil.gorsel_tanimi("s", "herrera", 1, [0.5, 0.5, 0.51, 0.9])
        hedef = os.path.join(klasor, "gorseller", "sekil1.png")
        if makale_sekil.cizici_var():
            self.assertEqual(r["durum"], "hazir")
            with open(hedef, "rb") as fh:
                self.assertEqual(fh.read(8), b"\x89PNG\r\n\x1a\n")
        else:
            self.assertEqual(makale_sekil.cikar(DERS), {"sekil1": "cizici-yok"})
            makale_sekil.png_yaz(hedef, 2, 1, [b"\xff\x00\x00\x00\xff\x00"])  # öğrencide çizilmiş gibi
        self.assertEqual(makale_sekil.cikar(DERS), {"sekil1": "var"})
        self.assertEqual(mb.ozet(DERS)["sekiller"]["hazir"], 1)
        # Çizilen şekil pakete girmez; tanımı girer
        z = ders_paketi.paket_olustur(klasor, os.path.join(self.tmp.name, "p.zip"))
        with zipfile.ZipFile(z) as zf:
            adlar = zf.namelist()
            self.assertNotIn(DERS + "/gorseller/sekil1.png", adlar)
            self.assertIn("makaleden", zf.read(DERS + "/egitmen.json").decode("utf-8"))
        # Makale yoksa eksik kalır, ders bozulmaz
        os.remove(hedef)
        d = mb.durum_oku(DERS)
        d["kaynaklar"]["herrera"]["durum"] = "eksik"
        mb.durum_yaz(DERS, d)
        self.assertEqual(makale_sekil.cikar(DERS), {"sekil1": "makale-yok"})

    def test_baslikla_esle(self):
        adaylar = [{"id": "su", "baslik": "Considerations of implant abutment and crown contour: critical contour and subcritical contour"},
                   {"id": "x", "baslik": "Peri-implantitis surgical therapy"}]
        sayfa = "INT J PERIODONTICS RESTORATIVE DENT 2010\nConsiderations of Implant Abutment and Crown Contour: Critical Contour and Subcritical Contour\nHomer Su ..."
        self.assertEqual(mb.baslikla_esle(sayfa, adaylar)["id"], "su")
        self.assertIsNone(mb.baslikla_esle("Başka bir makale", adaylar))

    def test_png_yaz(self):
        yol = os.path.join(self.tmp.name, "k.png")
        makale_sekil.png_yaz(yol, 3, 2, [b"\x00" * 9, b"\xff" * 9])
        import struct
        import zlib
        with open(yol, "rb") as fh:
            v = fh.read()
        self.assertEqual(v[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", v[16:24]), (3, 2))
        i = v.index(b"IDAT")
        n = struct.unpack(">I", v[i - 4:i])[0]
        self.assertEqual(zlib.decompress(v[i + 4:i + 4 + n]), b"\x00" + b"\x00" * 9 + b"\x00" + b"\xff" * 9)

    def test_en_cok_on_kart(self):
        dp = ds.depo()
        kimlik = dp.kimlik_olustur("Can", "9")
        cevaplar = [{"soru": "Soru %d?" % i, "hedef": "H1", "puan": 0, "en_yuksek": 1, "ilk_deneme": True} for i in range(15)]
        dp.yaz(kimlik, DERS, {"ogrenci": "Can", "ders": DERS, "hedefler": {}, "yanilgilar": {}, "cevaplar": cevaplar,
                              "oturumlar": []})
        self.assertEqual(ds.tamamlama_raporu(kimlik, DERS)["kart_sayisi"], 10)

    def test_yeni_surum_isteyen_ders_arsivden_yine_geri_yuklenir(self):
        # İnceleme Ö4: paket kurarken reddedilen ders, öğrencinin kendi arşivinden geri yüklenirken reddedilmez
        # (kayıtları da onunla gelir); yalnız uyarı verilir.
        kimlik = self.kayit_ac()
        yol = os.path.join(self.kok, "lessons", DERS, "egitmen.json")
        with open(yol, encoding="utf-8") as f:
            eg = json.load(f)
        eg["gereken_surum"] = "99.0.0"
        with open(yol, "w", encoding="utf-8") as f:
            json.dump(eg, f, ensure_ascii=False)
        r = ds.arsivle(DERS, cikis=self.arsiv)
        os.remove(ds.depo().kayit_yolu(kimlik, DERS))
        g = ds.geri_yukle(r["dosya"], makale_ara=False)
        self.assertEqual(g["kayit_geri"], [kimlik])
        self.assertTrue(os.path.exists(yol))
        self.assertEqual([u for u in g["uyarilar"] if "ya da sonrası ister" in u],
                         ["Bu ders KlinikKoç 99.0.0 ya da sonrası ister; önce programı güncelleyin. Güncellenene kadar "
                          "dersteki bazı çizimler eksik görünebilir."])

    def test_arsivle_ve_geri_yukle(self):
        kimlik = self.kayit_ac()
        once = ds.depolama()
        r = ds.arsivle(DERS, cikis=self.arsiv)
        self.assertTrue(os.path.exists(r["dosya"]))
        self.assertGreater(r["acilan_yer"], 5000)
        self.assertTrue(any("ses" in u for u in r["uyarilar"]))
        with zipfile.ZipFile(r["dosya"]) as z:
            adlar = set(z.namelist())
            m = json.loads(z.read("arsiv.json"))
        self.assertIn("ders/%s/egitmen.json" % DERS, adlar)
        self.assertIn("kayitlar/%s/%s.json" % (kimlik, DERS), adlar)
        self.assertIn("kayitlar/%s/raporlar/%s_tamamlama.md" % (kimlik, DERS), adlar)
        self.assertIn("makaleler/durum.json", adlar)
        self.assertFalse([a for a in adlar if "makale-metin" in a or "/audio/" in a or a.endswith(".pdf")])
        self.assertEqual(m["pdfler"], [os.path.basename(self.pdf)])
        # Silinenler ve kalanlar
        self.assertFalse(os.path.exists(os.path.join(self.kok, "lessons", DERS)))
        with open(os.path.join(self.kok, "lessons", "katalog.json"), encoding="utf-8") as f:
            self.assertNotIn(DERS, f.read())
        self.assertEqual(ds.dizin_payi(DERS), 0)
        self.assertFalse(os.path.exists(mb.durum_yolu(DERS)))
        self.assertTrue(os.path.exists(self.pdf), "PDF silinmemeli")
        self.assertTrue(os.path.exists(ds.depo().kayit_yolu(kimlik, DERS)), "kayıt silinmemeli")
        sonra = ds.depolama()
        self.assertEqual(sonra["dersler"], [])
        self.assertLess(sonra["toplam_bayt"], once["toplam_bayt"])
        self.assertEqual([a["ders"] for a in sonra["arsiv"]], [DERS])
        self.assertTrue(sonra["arsiv"][0]["dosya_var"])
        # Tekrar kartları arşivin dışında kalır
        kartlar = ds.zamani_gelen_kartlar(kimlik, "2099-01-01")
        self.assertEqual(len(kartlar), 2)
        self.assertTrue(all(k["ders_arsivde"] for k in kartlar))

        # Geri yükleme: kayıt silinmiş olsun (yeni bilgisayar gibi)
        os.remove(ds.depo().kayit_yolu(kimlik, DERS))
        g = ds.geri_yukle(r["dosya"], makale_ara=False)
        self.assertEqual(g["kayit_geri"], [kimlik])
        self.assertTrue(os.path.exists(os.path.join(self.kok, "lessons", DERS, "egitmen.json")))
        with open(os.path.join(self.kok, "lessons", "katalog.json"), encoding="utf-8") as f:
            self.assertIn(DERS, f.read())
        k, _ = ds.depo().yukle(kimlik, DERS)
        self.assertEqual(len(k["cevaplar"]), 4)
        self.assertEqual(ds.arsiv_listesi(), [])
        self.assertTrue(os.path.exists(mb.durum_yolu(DERS)))
        if PYPDF:
            self.assertEqual(mb.ozet(DERS)["makaleler"][0]["durum"], "hazir")
            self.assertGreater(ds.dizin_payi(DERS), 0)

    def sekilli_ders(self):
        """Derse makaleden kesilen bir şekil (tanımı + çizilmiş PNG) ve öğretmenin kendi görseli eklenir."""
        klasor = os.path.join(self.kok, "lessons", DERS)
        with open(os.path.join(klasor, "egitmen.json"), encoding="utf-8") as f:
            eg = json.load(f)
        eg["gorseller"] = {"sekil1": {"src": "gorseller/sekil1.png", "baslik": "Şekil 1",
                                      "makaleden": {"kaynak": "herrera", "sayfa": 1, "bolge": [0.1, 0.1, 0.9, 0.5]}},
                           "cizim": {"src": "gorseller/cizim.png", "baslik": "Öğretmenin çizimi"}}
        with open(os.path.join(klasor, "egitmen.json"), "w", encoding="utf-8") as f:
            json.dump(eg, f, ensure_ascii=False)
        for ad in ("sekil1", "cizim"):
            makale_sekil.png_yaz(os.path.join(klasor, "gorseller", ad + ".png"), 2, 1, [b"\xff\x00\x00\x00\xff\x00"])
        return klasor

    def test_arsive_makaleden_sekil_girmez(self):
        """B5 (Fable incelemesi): ders paketi makaleden kesilen şekli dışarıda bırakıyor, arşiv ise içine alıyordu."""
        klasor = self.sekilli_ders()
        sekil = os.path.join(klasor, "gorseller", "sekil1.png")
        r = ds.arsivle(DERS, cikis=self.arsiv)
        with zipfile.ZipFile(r["dosya"]) as z:
            adlar = set(z.namelist())
            self.assertIn("makaleden", z.read("ders/%s/egitmen.json" % DERS).decode("utf-8"), "şeklin tanımı arşivde kalır")
            self.assertIn("telif nedeniyle bu arşivde yoktur", z.read("BENIOKU.txt").decode("utf-8"),
                          "BENİOKU şekillerin neden olmadığını söyler (Kemal, 29 Kasım)")
        self.assertNotIn("ders/%s/gorseller/sekil1.png" % DERS, adlar, "makaleden kesilen şekil arşive girmez")
        self.assertIn("ders/%s/gorseller/cizim.png" % DERS, adlar, "öğretmenin kendi görseli arşive girer")
        self.assertFalse(os.path.exists(klasor), "ders arşive kaldırıldı")
        # Geri yükleme: şekil öğrencinin makale klasöründeki PDF'ten yeniden çizilir (çizim taklit edilir).
        eski = (makale_sekil.cizici_var, makale_sekil.sayfa_ciz)
        makale_sekil.cizici_var = lambda: True
        makale_sekil.sayfa_ciz = lambda pdf, sayfa, bolge=None, olcek=None: (2, 1, [b"\x00\xff\x00\x00\x00\xff"])
        try:
            ds.geri_yukle(r["dosya"], makale_ara=False)
            self.assertTrue(os.path.exists(os.path.join(klasor, "gorseller", "cizim.png")))
            if PYPDF:  # makale ancak PDF okunabiliyorsa "hazır" olur
                self.assertTrue(os.path.exists(sekil), "şekil PDF'ten yeniden çizilmeli")
                self.assertEqual(mb.durum_oku(DERS)["sekiller"], {"sekil1": "hazir"})
            # PDF artık yoksa: şekil eksik kalır ("şekil makalede" notu), ders yine açılır.
            r2 = ds.arsivle(DERS, cikis=self.arsiv)
            os.remove(self.pdf)
            ds.geri_yukle(r2["dosya"], makale_ara=False)
            self.assertFalse(os.path.exists(sekil))
            self.assertEqual(makale_sekil.cikar(DERS), {"sekil1": "makale-yok"})
            self.assertTrue(os.path.exists(os.path.join(klasor, "egitmen.json")))
        finally:
            makale_sekil.cizici_var, makale_sekil.sayfa_ciz = eski

    def test_eski_arsiv_makaleden_sekille_de_acilir(self):
        # 4.1.2 ve öncesinin arşivinde makaleden kesilen şekil de vardır: aynen açılır.
        klasor = self.sekilli_ders()
        r = ds.arsivle(DERS, cikis=self.arsiv)
        with zipfile.ZipFile(r["dosya"], "a") as z:
            z.writestr("ders/%s/gorseller/sekil1.png" % DERS, b"eski arsivdeki sekil")
        os.remove(self.pdf)
        ds.geri_yukle(r["dosya"], makale_ara=False)
        with open(os.path.join(klasor, "gorseller", "sekil1.png"), "rb") as f:
            self.assertEqual(f.read(), b"eski arsivdeki sekil")

    def test_geri_yuklemede_yeni_kayit_korunur(self):
        kimlik = self.kayit_ac()
        r = ds.arsivle(DERS, cikis=self.arsiv)
        dp = ds.depo()
        k, _ = dp.yukle(kimlik, DERS)
        k["cevaplar"].append({"soru": "yeni", "puan": 1, "en_yuksek": 1})
        dp.yaz(kimlik, DERS, k)  # arşivden sonra çalışılmış
        g = ds.geri_yukle(r["dosya"], makale_ara=False)
        self.assertEqual(g["kayit_korundu"], [kimlik])
        ds.arsivle(DERS, cikis=self.arsiv)
        self.assertEqual(ds.geri_yukle(ds.arsiv_listesi()[0]["dosya"], makale_ara=False)["kayit_ayni"], [kimlik])
        self.assertEqual(len(dp.yukle(kimlik, DERS)[0]["cevaplar"]), 5)

    def test_ornek_dersten_paket(self):
        """Program derssiz gelir: örnek ders ornek-dersler/ klasöründen pakete çevrilip kurulur."""
        import shutil
        kaynak = os.path.join(self.tmp.name, "peri-implantitis-cerrahi")
        shutil.copytree(os.path.join(KOK, "ornek-dersler", "peri-implantitis-cerrahi"), kaynak)
        for ic in ("audio/a.mp3", "makale-metin/x/sayfa-001.txt", "videolar/v.mp4", "vakalar/ozel-gercek.json"):
            yol = os.path.join(kaynak, ic)
            os.makedirs(os.path.dirname(yol), exist_ok=True)
            with open(yol, "w") as f:
                f.write("x")
        zip_yolu = ders_paketi.paket_olustur(kaynak, os.path.join(self.tmp.name, "cikti", "peri.zip"))
        with zipfile.ZipFile(zip_yolu) as z:
            adlar = z.namelist()
        self.assertIn("peri-implantitis-cerrahi/ders.json", adlar)
        self.assertIn("peri-implantitis-cerrahi/vakalar/ornek-implant-kanama.json", adlar)
        for yasak in ("/audio/", "/makale-metin/", "/videolar/", "/vakalar/ozel-"):
            self.assertFalse([a for a in adlar if yasak in a], yasak)
        r = ders_paketi.yukle(zip_yolu)
        self.assertEqual(r["ders"], "peri-implantitis-cerrahi")
        with open(os.path.join(self.kok, "lessons", "katalog.json"), encoding="utf-8") as f:
            self.assertIn("peri-implantitis-cerrahi", [g["id"] for g in json.load(f)["lessons"]])
        with self.assertRaises(ValueError):
            ders_paketi.paket_olustur(os.path.join(self.tmp.name, "cikti"))

    def test_kendi_makalelerim(self):
        """Hiç ders seçili değilken eklenen PDF, derse bağlı olmayan kişisel kitaplığa girer."""
        self.assertEqual(mb.makaleli_dersler()[-1]["ders"], mb.KENDI)
        self.assertEqual(mb.makaleli_dersler()[-1]["makale"], 0)
        r = mb.elle_ekle("", makale_pdf("10.9999/kendi.1", "kendi makalem"), "Benim makalem.pdf")
        self.assertTrue(r["ogrenci"])
        k = os.path.join(self.kok, "lessons", mb.KENDI)
        self.assertTrue(os.path.isfile(os.path.join(k, "egitmen.json")))
        self.assertTrue(os.path.isfile(r["pdf"]))
        self.assertIn("Kendi makalelerim", r["pdf"])
        self.assertEqual(mb.makaleli_dersler()[-1]["makale"], 1)
        self.assertEqual([d["ders"] for d in mb.makaleli_dersler()].count(mb.KENDI), 1)
        o = mb.ozet(mb.KENDI)
        self.assertEqual(o["baslik"], "Kendi makalelerim")
        self.assertEqual(len(o["makaleler"]), 1)
        # Ders listesinde (ana sayfa) görünmez
        with open(os.path.join(self.kok, "lessons", "katalog.json"), encoding="utf-8") as f:
            self.assertNotIn(mb.KENDI, [g["id"] for g in json.load(f)["lessons"]])
        if PYPDF:
            self.assertEqual(r["durum"], "hazir")
            self.assertTrue(bilgi_bankasi.ara("surgical therapy", ders=mb.KENDI, yol=bilgi_bankasi.DIZIN))
        with self.assertRaises(ValueError):
            mb.elle_ekle("olmayan-ders", makale_pdf("10.9999/x", "x"), "x.pdf")

    def test_gecersiz_arsiv(self):
        y = os.path.join(self.tmp.name, "x.zip")
        with zipfile.ZipFile(y, "w") as z:
            z.writestr(DERS + "/egitmen.json", "{}")
        with self.assertRaises(ValueError):
            ds.geri_yukle(y)
        with zipfile.ZipFile(y, "w") as z:
            z.writestr("arsiv.json", json.dumps({"ders": DERS}))
            z.writestr("../kotu.txt", "x")
        with self.assertRaises(ValueError):
            ds.geri_yukle(y)


if __name__ == "__main__":
    unittest.main()

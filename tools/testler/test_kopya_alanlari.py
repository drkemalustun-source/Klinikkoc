"""Kopya denetimi, liste ögeleri dışındaki alanlarda (4.1.3; Kemal, 29 Kasım 2026): makale şeklinin başlığı ve
açıklaması, hedef metni, öğrenciye açıklama ve vaka kartının yazıları. Kural aynı: içerik, alıntı yaptığı kaynağın
kademesini alır (makale metni ve paylaşılmayan not: yalnız bu bilgisayar; "Yalnız fakülte" not: fakülte paketi).
Paketten çıkarılamayan ögelerde (hedef, makale şekli) öge kalır, yalnız yazısı yer tutucuyla değişir.

Çalıştırma:  python -m unittest discover -s tools/testler
"""
import copy
import json
import os
import unittest

import yalitim  # noqa: F401  (ilk içe aktarma: test yalıtımı)
import test_yazma_tarafi as yt

sh = yt.sh
KOK = yt.KOK
YER = "(metin öğretmenin bilgisayarında)"
MAKALE_IZI, GIZLI_IZI, FAKULTE_IZI = "critical contour showed a strong association", "hocanın kendi gizli notunda", "ağız gargarası"
YEREL_SONU = "alıntı var; yalnız sizin bilgisayarınızda kullanılır, paketlere girmez."


def vaka_karti(kimlik, **degisen):
    """Depodaki örnek vaka kartından, taslağın H1 hedefine bağlı bir kart."""
    with open(os.path.join(KOK, "ornek-dersler", "peri-implantitis-cerrahi", "vakalar", "ornek-implant-kanama.json"),
              encoding="utf-8") as f:
        v = copy.deepcopy(json.load(f))
    v["id"] = kimlik
    v["hedefler"] = ["H1"]
    for d in v["dugumler"]:
        if d.get("hedef"):
            d["hedef"] = "H1"
    v.update(degisen)
    return v


class Temel(yt.KopyaDenetimiTemeli):
    def egitmen(self, paket, d="akut"):
        ad = ("%s/egitmen.json" % d) if paket == "acik" else ("ozel-%s/egitmen.json" % d)
        return json.loads(self.paket_dosyalari(d)[paket][ad].decode("utf-8"))

    def ders_json(self, paket, d="akut"):
        ad = ("%s/ders.json" % d) if paket == "acik" else ("ozel-%s/ders.json" % d)
        return json.loads(self.paket_dosyalari(d)[paket][ad].decode("utf-8"))

    def pakette_yok(self, paket, iz, d="akut"):
        self.assertEqual([n for n, v in self.paket_dosyalari(d)[paket].items() if iz.encode("utf-8") in v], [], paket)

    def kisitlar(self, d):
        r = sh.denetle(d)
        self.assertEqual(r["hatalar"], [])
        return ([(x["tur"], x["id"]) for x in r.get("yerel_kalanlar", [])], [(x["tur"], x["id"]) for x in r.get("fakulte_kalanlar", [])], r)


class MakaleSekli(Temel):
    """Şeklin alt yazısı makaleden aynen alınabilir: başlık ve açıklama da denetimden geçer. Şekli bölümler kimliğiyle
    gösterdiği için şekil paketten çıkarılmaz; yeri (makale, sayfa, bölge) kalır, yazısı yer tutucu olur."""

    def test_makaleden_alinan_alt_yazi_hicbir_pakete_girmez(self):
        d = self.taslak()
        sh.oge_kaydet(d, "gorseller", {"id": "sekil1", "baslik": "Figure 1", "aciklama": yt.IN_MAKALE_CUMLESI, "hedef": "H1"})
        self.bolum(d, kademe="acik")  # sekil1'i gösteren açık bölüm: ders.json her pakette üretilir
        yerel, fakulte, r = self.kisitlar(d)
        self.assertEqual((yerel, fakulte), ([("gorseller", "sekil1")], []))
        y = r["yerel_kalanlar"][0]
        self.assertEqual(y["not"], "Bu şekil yazısında makaleden " + YEREL_SONU)
        self.assertTrue(y["ad"].startswith("Makale şekli sekil1 (Figure 1)"), y["ad"])
        self.assertIn("makalenin metninden (K1)", y["nedenler"][0])
        self.assertIn("Şeklin yeri (makale, sayfa, bölge) pakette kalır", y["nedenler"][-1])
        self.assertIn(YER, y["nedenler"][-1])
        p = sh.paketle(d, cikis=self.cikis)
        self.assertEqual(len(p["yerel_kalanlar"]), 1)
        yer = {"kaynak": "K1", "sayfa": 3, "bolge": [0.1, 0.1, 0.9, 0.5]}
        for paket in ("acik", "fakulte"):
            self.pakette_yok(paket, MAKALE_IZI)
            self.assertEqual(self.egitmen(paket)["gorseller"], {"sekil1": {"src": "gorseller/sekil1.png", "aciklama": YER,
                                                                            "makaleden": yer, "hedef": "H1"}})
            dj = self.ders_json(paket)
            self.assertEqual(dj["assets"], {"sekil1": {"src": "gorseller/sekil1.png", "caption": YER, "alt": YER, "makaleden": yer}})
            self.assertEqual(yt.sema_hatalari(dj), [])
            self.assertIn({"type": "image", "asset": "sekil1"}, dj["sections"][0]["steps"][1]["board"], "bölüm şekli göstermeyi sürdürür")
        # Öğretmenin bu bilgisayardaki dersinde alt yazı olduğu gibi durur.
        kurulu = self.oku(self.kurulu(d, "egitmen.json"))["gorseller"]["sekil1"]
        self.assertEqual((kurulu["baslik"], kurulu["aciklama"]), ("Figure 1", yt.IN_MAKALE_CUMLESI))
        self.assertIn(MAKALE_IZI, self.oku(self.kurulu(d, "ders.json"))["assets"]["sekil1"]["caption"])
        # Alt yazı kendi cümleleriyle yazılınca bildirim kalkar, yazı paketlere girer.
        sh.oge_kaydet(d, "gorseller", {"id": "sekil1", "aciklama": "Kritik konturun yeri"})
        self.assertEqual(self.kisitlar(d)[:2], ([], []))
        sh.paketle(d, cikis=self.cikis)
        self.assertEqual(self.egitmen("acik")["gorseller"]["sekil1"]["aciklama"], "Kritik konturun yeri")

    def test_fakulte_notundan_alinan_alt_yazi_acik_pakete_girmez(self):
        d = self.taslak()
        sh.oge_kaydet(d, "gorseller", {"id": "sekil1", "baslik": "Şekil 1", "aciklama": yt.FAKULTE_CUMLESI})
        yerel, fakulte, r = self.kisitlar(d)
        self.assertEqual((yerel, fakulte), ([], [("gorseller", "sekil1")]))
        self.assertEqual(r["fakulte_kalanlar"][0]["not"], yt.FAKULTE_NOTU)
        sh.paketle(d, cikis=self.cikis)
        self.pakette_yok("acik", FAKULTE_IZI)
        self.assertEqual(self.egitmen("acik")["gorseller"]["sekil1"]["aciklama"], YER)
        self.assertNotIn("baslik", self.egitmen("acik")["gorseller"]["sekil1"])
        f = self.egitmen("fakulte")["gorseller"]["sekil1"]
        self.assertEqual((f["baslik"], f["aciklama"]), ("Şekil 1", yt.FAKULTE_CUMLESI))

    def test_pakete_girmeyen_sekil_denetlenmez(self):
        # Kaynağı taslakta olmayan şekil pakete girmez: bildirimi de olmaz.
        d = self.taslak()
        t = sh.taslak_oku(d)
        t["gorseller"].append({"id": "yetim", "aciklama": yt.IN_MAKALE_CUMLESI, "makaleden": {"kaynak": "K9", "sayfa": 1}})
        sh.taslak_yaz(d, t)
        self.assertEqual(self.kisitlar(d)[:2], ([], []))


class HedefMetni(Temel):
    """Hedefe bölümler, sorular ve vakalar kimliğiyle bağlıdır: hedef paketten çıkarılmaz; alıntı taşıyan metni giremediği
    pakette yer tutucu olur."""

    def test_fakulte_notundan_alinan_hedef(self):
        d = self.taslak()
        sh.oge_kaydet(d, "hedefler", {"baslik": yt.FAKULTE_CUMLESI, "bloom": "anla"})
        self.bolum(d, kademe="acik")
        yerel, fakulte, r = self.kisitlar(d)
        self.assertEqual((yerel, fakulte), ([], [("hedefler", "H2")]))
        self.assertEqual(r["fakulte_kalanlar"][0]["not"], yt.FAKULTE_NOTU)
        self.assertIn("Hedef pakette kalır", r["fakulte_kalanlar"][0]["nedenler"][-1])
        self.assertNotIn("kademesini", r["fakulte_kalanlar"][0]["nedenler"][0].split("notundan", 1)[1])
        sh.paketle(d, cikis=self.cikis)
        self.pakette_yok("acik", FAKULTE_IZI)
        acik = self.egitmen("acik")["hedefler"]
        self.assertEqual(acik[1], {"id": "H2", "baslik": YER, "bloom": "anla"})
        self.assertEqual(acik[0]["baslik"], "NG'yi ayırt eder")
        self.assertEqual(self.egitmen("fakulte")["hedefler"][1]["baslik"], yt.FAKULTE_CUMLESI)
        alt = {p: {h["id"]: h["text"] for h in self.ders_json(p)["goals"][0]["subgoals"]} for p in ("acik", "fakulte")}
        self.assertEqual(alt["acik"], {"H1": "NG'yi ayırt eder", "H2": YER})
        self.assertEqual(alt["fakulte"]["H2"], yt.FAKULTE_CUMLESI)
        self.assertEqual(yt.sema_hatalari(self.ders_json("acik")), [])

    def test_gizli_nottan_alinan_hedef_ve_ogretmen_kontrolu(self):
        d = self.taslak()
        sh.oge_kaydet(d, "hedefler", {"baslik": "Kısa hedef", "bloom": "anla"})
        t = sh.taslak_oku(d)
        t["hedefler"][1]["ogretmenKontrolu"] = yt.IN_GIZLI_CUMLE
        sh.taslak_yaz(d, t)
        yerel, fakulte, r = self.kisitlar(d)
        self.assertEqual((yerel, fakulte), ([("hedefler", "H2")], []))
        self.assertEqual(r["yerel_kalanlar"][0]["not"], "Bu hedef metninde paylaşılmayan nottan " + YEREL_SONU)
        sh.paketle(d, cikis=self.cikis)
        for paket in ("acik", "fakulte"):
            self.pakette_yok(paket, GIZLI_IZI)
            self.assertEqual(self.egitmen(paket)["hedefler"][1], {"id": "H2", "baslik": YER, "bloom": "anla"})
        kurulu = self.oku(self.kurulu(d, "egitmen.json"))["hedefler"][1]
        self.assertEqual((kurulu["baslik"], kurulu["ogretmenKontrolu"]), ("Kısa hedef", yt.IN_GIZLI_CUMLE))


class OgrenciyeAciklama(Temel):
    def test_alinti_tasiyan_aciklama(self):
        d = self.taslak()
        sh.kart_guncelle(d, {"aciklama_ogrenci": "Bu derste: " + yt.IN_MAKALE_CUMLESI})
        yerel, fakulte, r = self.kisitlar(d)
        self.assertEqual((yerel, fakulte), ([("aciklama", "")], []))
        self.assertEqual((r["yerel_kalanlar"][0]["ad"], r["yerel_kalanlar"][0]["not"]),
                         ("Öğrenciye açıklama", "Bu açıklamada makaleden " + YEREL_SONU))
        sh.paketle(d, cikis=self.cikis)
        for paket in ("acik", "fakulte"):
            self.pakette_yok(paket, MAKALE_IZI)
            self.assertNotIn("aciklama", self.egitmen(paket))
        self.assertIn(MAKALE_IZI, self.oku(self.kurulu(d, "egitmen.json"))["aciklama"])
        # "Yalnız fakülte" nottan: fakülte paketine yazılır, açık pakete yazılmaz.
        sh.kart_guncelle(d, {"aciklama_ogrenci": yt.FAKULTE_CUMLESI})
        self.assertEqual(self.kisitlar(d)[:2], ([], [("aciklama", "")]))
        sh.paketle(d, cikis=self.cikis)
        self.assertNotIn("aciklama", self.egitmen("acik"))
        self.assertEqual(self.egitmen("fakulte")["aciklama"], yt.FAKULTE_CUMLESI)
        # Kendi cümleleriyle: her pakette.
        sh.kart_guncelle(d, {"aciklama_ogrenci": "Akut lezyonları tanımayı öğreneceksiniz."})
        self.assertEqual(self.kisitlar(d)[:2], ([], []))
        sh.paketle(d, cikis=self.cikis)
        self.assertEqual(self.egitmen("acik")["aciklama"], "Akut lezyonları tanımayı öğreneceksiniz.")


class VakaKarti(Temel):
    """Vaka kartının yazıları da denetlenir; vakanın kendi kademesi vardır (soru gibi): alıntı taşıyan vaka, alıntı
    yaptığı kaynağın gidebildiği pakete girer."""

    def vaka(self, d, kimlik, kademe, metin):
        v = vaka_karti(kimlik)
        v["bulgular"][0]["metin"] = metin
        r = sh.vaka_ekle(d, json.dumps(v, ensure_ascii=False).encode("utf-8"), kimlik + ".json", kademe)
        self.assertEqual(r["hata"], [])

    def vakalar(self, paket, d="akut"):
        return sorted(n.split("/")[-1] for n in self.paket_dosyalari(d)[paket] if "/vakalar/" in n and n.endswith(".json"))

    def test_alinti_tasiyan_vaka_kaynagin_kademesini_alir(self):
        d = self.taslak()
        self.vaka(d, "temiz", "acik", "Dişeti kenarında kanama ve hafif şişlik izleniyor.")
        self.vaka(d, "makaleli", "acik", yt.IN_MAKALE_CUMLESI)
        self.vaka(d, "gizli", "fakulte", yt.IN_GIZLI_CUMLE)
        self.vaka(d, "fakulteli", "acik", yt.FAKULTE_CUMLESI)
        self.vaka(d, "fakulteli-fakulte", "fakulte", yt.FAKULTE_CUMLESI)  # notla aynı kademe: kısıt yok
        self.vaka(d, "kapali", "paylasilmaz", yt.IN_MAKALE_CUMLESI)       # zaten hiçbir pakete girmez: bildirim yok
        yerel, fakulte, r = self.kisitlar(d)
        self.assertEqual((yerel, fakulte), ([("vakalar", "makaleli"), ("vakalar", "gizli")], [("vakalar", "fakulteli")]))
        self.assertEqual(r["yerel_kalanlar"][0]["not"], "Bu vakada makaleden " + YEREL_SONU)
        self.assertIn("ya da paylaşım kademesini notunkiyle aynı yapın", r["yerel_kalanlar"][1]["nedenler"][0])
        self.assertEqual(r["fakulte_kalanlar"][0]["not"], yt.FAKULTE_NOTU)
        sh.paketle(d, cikis=self.cikis)
        self.assertEqual(self.vakalar("acik"), ["temiz.json"])
        self.assertEqual(self.vakalar("fakulte"), ["ozel-fakulteli-fakulte.json", "ozel-fakulteli.json", "ozel-temiz.json"])
        for paket in ("acik", "fakulte"):
            self.pakette_yok(paket, MAKALE_IZI)
            self.pakette_yok(paket, GIZLI_IZI)
        self.pakette_yok("acik", FAKULTE_IZI)
        kurulu = sorted(os.listdir(self.kurulu(d, "vakalar")))
        self.assertEqual(kurulu, sorted("ozel-%s.json" % x for x in ("fakulteli", "fakulteli-fakulte", "gizli", "kapali", "makaleli", "temiz")))


class SihirbazdaBildirim(yt.SunucudaNotOnayi):
    def test_tarayicida_hedef_sekil_ve_aciklama_bildirimi(self):
        """Bildirim (mevcut uyarı görünümü) hedefin ve makale şeklinin altında, açıklama kutusunun altında görünür."""
        import tarayici
        if not tarayici.var():
            self.skipTest("Playwright / Chromium yok")
        from playwright.sync_api import sync_playwright
        d = self.taslak()
        sh.not_ekle(d, ("# Gizli\n\n" + yt.IN_GIZLI_CUMLE + ". " + "Ek açıklama cümlesi burada yer alır. " * 10).encode("utf-8"),
                    "gizli.md", "paylasilmaz")
        sh.oge_kaydet(d, "kaynaklar", {"id": "K1", "kisa": "Su 2010", "doi": "10.1000/k1", "baslik": "Kontur", "rol": "ana"})
        sh.oge_kaydet(d, "gorseller", {"id": "sekil1", "baslik": "Şekil 1", "aciklama": yt.IN_GIZLI_CUMLE,
                                       "makaleden": {"kaynak": "K1", "sayfa": 3}})
        sh.oge_kaydet(d, "hedefler", {"baslik": yt.FAKULTE_CUMLESI, "bloom": "anla"})
        sh.kart_guncelle(d, {"aciklama_ogrenci": yt.IN_GIZLI_CUMLE})
        kok = self.adres.replace("/api/sihirbaz/", "/")
        with sync_playwright() as p:
            b = p.chromium.launch()
            try:
                s = b.new_page(viewport={"width": 1280, "height": 1000})
                s.goto(kok + "sihirbaz.html?ders=akut#a1")
                aciklama = s.locator("#a1 .sh-form > .sh-yerel-oge")
                aciklama.wait_for(state="attached")
                self.assertIn("Yalnız bu bilgisayarda: Bu açıklamada paylaşılmayan nottan alıntı var", aciklama.inner_text())
                sekil = s.locator("#gorselListe li[data-yerel='gorseller:sekil1'] .sh-yerel-oge")
                self.assertIn("Yalnız bu bilgisayarda: Bu şekil yazısında paylaşılmayan nottan alıntı var", sekil.inner_text())
                hedef = s.locator("#hedefListe li[data-yerel='hedefler:H2'] .sh-yerel-oge")
                self.assertTrue(hedef.inner_text().startswith(yt.FAKULTE_NOTU), hedef.inner_text())
                self.assertEqual(s.locator("#hedefListe li[data-yerel='hedefler:H1'] .sh-yerel-oge").count(), 0)
                self.assertEqual(s.locator(".sh-yerel-oge").count(), 3)
            finally:
                b.close()


if __name__ == "__main__":
    unittest.main()

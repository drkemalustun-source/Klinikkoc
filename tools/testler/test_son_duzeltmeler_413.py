"""4.1.3 yayın öncesi son düzeltmeler (son denetim, 29 Kasım 2026).

K1: Kurulu derse elle eklenen ders.json ve yan dosyaları (ders.js, kaynak dizini, vaka paketi, sihirbazın üretmediği
görseller) öğretmenin bu bilgisayarındaki derste kalır ama hiçbir pakete ve öğrenci arşivine girmez (Kemal, 29 Kasım:
"Yalnız benim bilgisayarımda kalsın"). Paketle sonucu ve 9. adım bunları listeler.

"Taslağa al": taslağa alınan görsel dosyaları öğretmen sihirbazda tek tek onaylayana kadar hiçbir pakete girmez
(onaylanan yalnız fakülte paketine); makaleden kesildiği bilinen görsel hiç onaylanamaz. Taslağa alınan dersin üst
bilgisi (künye, hedefler, yanılgılar...) fakülte paketine girerken kopya denetiminden geçer.

Çalıştırma:  python -m unittest discover -s tools/testler
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import json  # noqa: E402
import unittest  # noqa: E402
import zipfile  # noqa: E402

import test_yazma_tarafi as yt  # noqa: E402

sh = yt.sh
MAKALE_IZI = "critical contour showed a strong association"
GIZLI_IZI = "hocanın kendi gizli notunda"
PIKSEL = b"\xff\xd8\xff JPG-MAKALE-SEKLI-PIKSEL"
# 1x1 piksellik gerçek bir PNG (tarayıcı testi görselin gerçekten görüntülendiğini ölçer)
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
                    "0000000d49444154789c63f8cfc0f01f0005000201a5f6a8f50000000049454e44ae426082")
ELLE_CUMLESI = "Elle eklenen dosyalar yalnız bu bilgisayarda kalır; paylaşmak için sihirbazda 'taslağa al' deyin."


class Temel(yt.KopyaDenetimiTemeli):
    def tum_baytlar(self):
        return {paket: b"".join(dosyalar.values()) for paket, dosyalar in self.paket_dosyalari().items()}

    def elle_ders_koy(self, d, say=None, gorsel=None):
        """Kurulu derse Claude Code ile yazılmış eski usul bir ders: bölümünde makalenin cümlesi, görsel listesinde
        makaleden kesilmiş ama bayraksız bir şekil (assets/fig2.jpg), yanında ders.js, kaynak dizini ve vaka paketi."""
        os.makedirs(self.kurulu(d, "assets"), exist_ok=True)
        with open(self.kurulu(d, "assets", "fig2.jpg"), "wb") as f:
            f.write(PIKSEL)
        ders_ = {"schemaVersion": 1, "id": "ozel-" + d, "title": "Kanıta dayalı", "language": "tr-TR",
                 "source": {"label": "Su 2010"},
                 "goals": [{"id": "G", "title": "G", "subgoals": [{"id": "H1", "text": "Orman grafiğini okur"}]}],
                 "assets": gorsel or {"fig2": {"src": "assets/fig2.jpg", "alt": "Şekil 2", "credit": "Su ve ark. 2010"}},
                 "sections": [{"id": "s1", "title": "Bulgu", "steps": [
                     {"id": "x1", "say": say or yt.IN_MAKALE_CUMLESI, "board": [{"type": "image", "asset": "fig2"}]}]}]}
        with open(self.kurulu(d, "ders.json"), "w", encoding="utf-8") as f:
            json.dump(ders_, f, ensure_ascii=False)
        yan = {"ders.js": "AT.registerLesson(%s);" % json.dumps(ders_, ensure_ascii=False),
               "kaynak-dizini.json": json.dumps({"metin": yt.IN_MAKALE_CUMLESI}), "vaka-paketi.json": "{}"}
        for ad, icerik in yan.items():
            with open(self.kurulu(d, ad), "w", encoding="utf-8") as f:
                f.write(icerik)
        return ders_

    def ogrenciye_kur_ve_arsivle(self, paket, d="akut"):
        """Paketi öğrencinin bilgisayarı gibi boş bir program kopyasına kurar, öğrencinin 'arşive kaldır'ını
        (ders_sonu.arsivle) çalıştırır. Döner: {arşivdeki yol: bayt}."""
        import bilgi_bankasi
        import ders_paketi
        import ders_sonu
        import makale_bulucu as mb
        import vaka_denetle
        kok = os.path.join(self.tmp.name, "ogrenci-" + paket)
        os.makedirs(os.path.join(kok, "lessons"))
        onceki = (ders_paketi.KOK, vaka_denetle.KOK, mb.KOK, bilgi_bankasi.KOK, bilgi_bankasi.DIZIN,
                  os.environ.get("KLINIK_KOC_VERI"), os.environ.get("KLINIK_KOC_KAYIT"))
        ders_paketi.KOK = vaka_denetle.KOK = mb.KOK = bilgi_bankasi.KOK = kok
        bilgi_bankasi.DIZIN = os.path.join(kok, ".dizin", "bilgi.sqlite")
        os.environ["KLINIK_KOC_VERI"] = os.path.join(self.tmp.name, "ogrenci-veri-" + paket)
        os.environ["KLINIK_KOC_KAYIT"] = os.path.join(self.tmp.name, "ogrenci-veri-" + paket, "kayitlar")
        try:
            r = ders_paketi.yukle(os.path.join(self.cikis, "%s-%s.zip" % (d, paket)), surum_denetimi=False)
            a = ders_sonu.arsivle(r["ders"], cikis=os.path.join(self.tmp.name, "arsiv-" + paket))
            with zipfile.ZipFile(a["dosya"]) as z:
                return {n: z.read(n) for n in z.namelist()}
        finally:
            (ders_paketi.KOK, vaka_denetle.KOK, mb.KOK, bilgi_bankasi.KOK, bilgi_bankasi.DIZIN) = onceki[:5]
            for k, v in (("KLINIK_KOC_VERI", onceki[5]), ("KLINIK_KOC_KAYIT", onceki[6])):
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


YER = sh.YER_TUTUCU if sh else None
BEKLEYEN_NOTU = ("Bu bölümde onayınızı bekleyen bir görsel var (fig2); görseli 9. adımda onaylayana kadar yalnız sizin "
                 "bilgisayarınızda kullanılır, paketlere girmez.")


class ElleEklenenlerYalnizBuBilgisayarda(Temel):
    """K1: elle yazılmış ders.json ve görselleri fakülte paketine denetimsiz giriyordu (2cf2180)."""

    def test_elle_yazilmis_ders_hicbir_pakete_ve_ogrenci_arsivine_girmez(self):
        d = self.taslak()
        self.elle_ders_koy(d)
        beklenen = {"not": ELLE_CUMLESI, "dosyalar": ["assets/fig2.jpg", "ders.js", "ders.json", "kaynak-dizini.json",
                                                      "vaka-paketi.json"]}
        self.assertEqual(sh.denetle(d)["hatalar"], [])
        r = sh.paketle(d, cikis=self.cikis)
        for paket, baytlar in self.tum_baytlar().items():
            self.assertFalse(MAKALE_IZI.encode() in baytlar, "%s paketinde makale cümlesi var" % paket)
            self.assertFalse(PIKSEL in baytlar, "%s paketinde şeklin pikselleri var" % paket)
        for paket, dosyalar in self.paket_dosyalari().items():
            adlar = [n.split("/", 1)[1] for n in dosyalar]
            self.assertFalse([n for n in adlar if n in beklenen["dosyalar"]], paket)
        self.assertEqual(sh.ELLE_NOTU, ELLE_CUMLESI)
        self.assertEqual(r["elle_kalanlar"], beklenen, "Paketle sonucu elle eklenenleri listeler")
        self.assertEqual(sh.denetle(d)["elle_kalanlar"], beklenen, "9. adım elle eklenenleri listeler")
        # Öğretmenin bu bilgisayardaki dersinde hepsi aynen kalır (silinmez; B4).
        with open(self.kurulu(d, "assets", "fig2.jpg"), "rb") as f:
            self.assertEqual(f.read(), PIKSEL)
        for ad in ("ders.json", "ders.js", "kaynak-dizini.json", "vaka-paketi.json"):
            self.assertTrue(os.path.isfile(self.kurulu(d, ad)), ad)
        self.assertTrue(self.yerelde_var(d, MAKALE_IZI))
        # Yeniden paketleme de aynı: liste değişmez, dosyalar yerinde.
        self.assertEqual(sh.paketle(d, cikis=self.cikis)["elle_kalanlar"], beklenen)
        # Fakülte paketini kuran öğrencinin arşivinde de yok.
        for paket in ("acik", "fakulte"):
            arsiv = self.ogrenciye_kur_ve_arsivle(paket)
            hepsi = b"".join(arsiv.values())
            self.assertFalse(MAKALE_IZI.encode() in hepsi, "%s: öğrenci arşivinde makale cümlesi var" % paket)
            self.assertFalse(PIKSEL in hepsi, "%s: öğrenci arşivinde şeklin pikselleri var" % paket)
            self.assertFalse([n for n in arsiv if n.endswith(("/ders.json", "/ders.js", ".jpg"))], paket)

    def test_elle_eklenen_yoksa_liste_yok(self):
        d = self.taslak()
        self.assertNotIn("elle_kalanlar", sh.denetle(d))
        self.assertNotIn("elle_kalanlar", sh.paketle(d, cikis=self.cikis))


class TaslagaAlinanGorseller(Temel):
    """Son denetim R2/S10: taslağa alınmış elle dersin görsel dosyası, hiçbir bölüm göstermese bile fakülte paketine
    giriyordu. Şimdi her görsel öğretmenin onayını bekler (varsayılan); makaleden kesildiği bilinen görsel onaylanamaz."""

    def ice_al(self, d, **k):
        ders_ = self.elle_ders_koy(d, **k)
        sh.ders_json_ice_al(d)
        return ders_

    def durumlar(self, d):
        return {g["id"]: g["durum"] for g in sh.denetle(d).get("ice_alinan_gorseller", [])}

    def test_onay_bekleyen_gorsel_hicbir_pakete_girmez_onaylaninca_yalniz_fakulteye(self):
        d = self.taslak()
        self.ice_al(d, say="Kendi cümlelerimle bulguyu anlatıyorum.")
        self.assertEqual(self.durumlar(d), {"fig2": "bekliyor"})
        # Görseli gösteren bölüm, görsel onaylanana kadar yalnız bu bilgisayarda kalır (sihirbazda bildirimi görünür).
        b = sh.taslak_oku(d)["bolumler"][0]
        self.assertEqual(b["yerel"]["not"], BEKLEYEN_NOTU)
        r = sh.paketle(d, cikis=self.cikis)
        self.assertEqual([y.split(":")[0] for y in r["yerel_kalanlar"]], ["Bölüm s1 (Bulgu)"])
        self.assertEqual(r["elle_kalanlar"]["dosyalar"], ["kaynak-dizini.json", "vaka-paketi.json"],
                         "taslağa alınan görselin kendi (onay) listesi var")
        for paket, baytlar in self.tum_baytlar().items():
            self.assertFalse(PIKSEL in baytlar, paket)
            self.assertFalse(b"Kendi c\xc3\xbcmlelerimle" in baytlar, paket)
            self.assertFalse(b"assets/fig2.jpg" in baytlar, "%s: onay bekleyen görselin tanımı da girmez" % paket)
        self.assertTrue(self.yerelde_var(d, "Kendi cümlelerimle"), "öğretmenin dersinde durur")
        # Araç süreci onaylayamaz; makaleden olmayan görseli öğretmen onaylar.
        t = sh.gorsel_onayla(d, "fig2")
        self.assertNotIn("yerel", t["bolumler"][0], "bölümün bildirimi kalkar")
        g = sh.denetle(d)["ice_alinan_gorseller"][0]
        self.assertEqual((g["durum"], bool(g["tarih"])), ("onayli", True))
        sh.paketle(d, cikis=self.cikis)
        p = self.paket_dosyalari()
        self.assertEqual(p["fakulte"]["ozel-akut/assets/fig2.jpg"], PIKSEL)
        self.assertIn("fig2", yt.json.loads(p["fakulte"]["ozel-akut/ders.json"])["assets"])
        self.assertFalse(PIKSEL in b"".join(p["acik"].values()), "açık pakete girmez")
        # Dosya değişirse onay düşer.
        with open(self.kurulu(d, "assets", "fig2.jpg"), "wb") as f:
            f.write(PIKSEL + b" degisti")
        self.assertEqual(self.durumlar(d), {"fig2": "bekliyor"})
        sh.paketle(d, cikis=self.cikis)
        self.assertFalse([n for n in self.paket_dosyalari()["fakulte"] if n.endswith(".jpg")])

    def test_makaleden_kesilen_gorsel_onaylanamaz(self):
        # Aynı kimlik (sekil1) taslakta bir makale şekli; bayraksız elle tanım ve Paketle'nin makaleden çizdiği yol.
        d = self.taslak()
        os.makedirs(self.kurulu(d, "gorseller"), exist_ok=True)
        with open(self.kurulu(d, "gorseller", "sekil1.png"), "wb") as f:
            f.write(b"PNG-OGRETMENIN-PDFINDEN-CIZILEN")
        self.ice_al(d, say="Kendi cümlem.", gorsel={
            "fig2": {"src": "assets/fig2.jpg", "makaleden": {"kaynak": "K1", "sayfa": 2}},
            "sekil1": {"src": "gorseller/sekil1.png", "caption": "Şekil 1"}})
        self.assertEqual(self.durumlar(d), {"fig2": "makaleden", "sekil1": "makaleden"})
        for gid in ("fig2", "sekil1"):
            with self.assertRaises(ValueError):
                sh.gorsel_onayla(d, gid)
        sh.paketle(d, cikis=self.cikis)
        for paket, baytlar in self.tum_baytlar().items():
            self.assertFalse(PIKSEL in baytlar or b"PNG-OGRETMENIN-PDFINDEN-CIZILEN" in baytlar, paket)
        dj = yt.json.loads(self.paket_dosyalari()["fakulte"]["ozel-akut/ders.json"])
        self.assertEqual(dj["assets"]["sekil1"]["makaleden"]["kaynak"], "K1", "pakete sihirbazın (makaleden) tanımı girer")
        self.assertEqual(dj["assets"]["fig2"], {"src": "assets/fig2.jpg", "makaleden": {"kaynak": "K1", "sayfa": 2}})
        self.assertEqual(yt.sema_hatalari(dj), [])

    def test_ust_bilgideki_alinti_fakulte_paketinde_yer_tutucu_olur(self):
        d = self.taslak()
        ders_ = self.ice_al(d, say="Kendi cümlem.")
        t = sh.taslak_oku(d)
        isk = t["ders_iskeleti"]
        isk["source"]["label"] = yt.IN_MAKALE_CUMLESI  # makale cümlesi künye etiketinde
        isk["goals"][0]["subgoals"][0]["text"] = yt.IN_GIZLI_CUMLE  # "Hiç paylaşılmaz" not hedefte
        isk["misconceptions"] = [{"id": "Y1", "goal": "H1", "text": "Yanılgı: " + yt.IN_MAKALE_CUMLESI}]
        isk["sessions"] = [{"id": "d1", "title": " ".join(yt.IN_MAKALE_CUMLESI.split()[:6]), "sections": ["s1"]}]
        isk["subtitle"] = " ".join(yt.IN_MAKALE_CUMLESI.split()[6:14])  # alıntı alt başlık ile dilim adına bölünmüş değil
        sh.taslak_yaz(d, t)
        sh.gorsel_onayla(d, "fig2")
        den = sh.denetle(d)
        self.assertEqual(den["hatalar"], [])
        iskelet = {x["id"]: x for x in den["yerel_kalanlar"] if x["tur"] == "iskelet"}
        self.assertEqual(sorted(iskelet), ["goals[0].subgoals[0].text", "misconceptions[0].text", "source.label"])
        self.assertEqual(iskelet["source.label"]["not"], "Bu üst bilgide makaleden alıntı var; yalnız sizin bilgisayarınızda "
                                                         "kullanılır, paketlere girmez.")
        self.assertIn(YER, iskelet["source.label"]["nedenler"][-1])
        sh.paketle(d, cikis=self.cikis)
        for paket, baytlar in self.tum_baytlar().items():
            self.assertFalse(MAKALE_IZI.encode() in baytlar, paket)
            self.assertFalse(GIZLI_IZI.encode() in baytlar, paket)
        dj = yt.json.loads(self.paket_dosyalari()["fakulte"]["ozel-akut/ders.json"])
        self.assertEqual((dj["source"]["label"], dj["goals"][0]["subgoals"][0]["text"], dj["misconceptions"][0]["text"]),
                         (YER, YER, YER))
        self.assertEqual(dj["goals"][0]["subgoals"][0]["id"], "H1", "kimlikler kalır")
        self.assertEqual(dj["subtitle"], isk["subtitle"], "temiz alan kalır")
        self.assertEqual(yt.sema_hatalari(dj), [])
        # Öğretmenin bu bilgisayardaki dersinde aynen durur.
        kurulu = self.oku(self.kurulu(d, "ders.json"))
        self.assertEqual(kurulu["source"]["label"], yt.IN_MAKALE_CUMLESI)
        self.assertEqual(kurulu["goals"][0]["subgoals"][0]["text"], yt.IN_GIZLI_CUMLE)
        self.assertNotEqual(ders_, None)

    def test_ust_bilgiye_bolunmus_alinti(self):
        d = self.taslak()
        self.ice_al(d, say="Kendi cümlem.")
        t = sh.taslak_oku(d)
        k = yt.IN_MAKALE_CUMLESI.split()
        isk = t["ders_iskeleti"]
        # Alıntı, dosyada art arda gelen başlık ve alt başlığa (7'şer sözcük) bölünmüş: tek tek temiz görünürler.
        t["ders_iskeleti"] = dict([("title", " ".join(k[:7])), ("subtitle", " ".join(k[7:14]))]
                                  + [(a, v) for a, v in isk.items() if a not in ("title", "subtitle")])
        sh.taslak_yaz(d, t)
        sh.gorsel_onayla(d, "fig2")
        sh.paketle(d, cikis=self.cikis)
        dj = yt.json.loads(self.paket_dosyalari()["fakulte"]["ozel-akut/ders.json"])
        self.assertEqual((dj["title"], dj["subtitle"]), (YER, YER))
        self.assertEqual(yt.sema_hatalari(dj), [])


class SablonEtiketleri(Temel):
    """Ö2: anatomik şablonun etiket yazıları (labels[].text) tahtada öğrenciye görünür; okunan yazıya katılır. Alıntı
    etiketlere bölünse de birleşince yakalanır (S07)."""

    def etiketli_bolum(self, d, metin, parca=6):
        k = metin.split()
        etiketler = [{"part": p, "text": " ".join(k[i * parca:(i + 1) * parca]), "side": "sol", "color": "accent"}
                     for i, p in enumerate(("kron", "mine", "dentin", "pulpa", "kok", "sement")) if k[i * parca:(i + 1) * parca]]
        self.taslaga_bolum_koy(d, [{"type": "draw", "template": "dis", "labels": etiketler}], say="Dişin bölümlerine bakalım.")

    def test_etiketlere_bolunmus_alinti_pakete_girmez(self):
        for ad, metin, iz in (("makale", yt.IN_MAKALE_CUMLESI, MAKALE_IZI), ("gizli not", yt.IN_GIZLI_CUMLE, GIZLI_IZI)):
            with self.subTest(ad):
                d = self.taslak(ders="etiket-" + ad.replace(" ", "-"))
                self.etiketli_bolum(d, metin, parca=6 if ad == "makale" else 5)
                den = sh.denetle(d)
                self.assertEqual(den["hatalar"], [])
                self.assertEqual([x["id"] for x in den.get("yerel_kalanlar", [])], ["B1"])
                sh.paketle(d, cikis=self.cikis)
                parcalar = [" ".join(metin.split()[i:i + 5]) for i in range(0, 20, 5)]
                for paket, dosyalar in self.paket_dosyalari(d).items():
                    hepsi = b"".join(dosyalar.values())
                    self.assertEqual([p for p in parcalar if p.encode("utf-8") in hepsi], [], paket)
                    self.assertFalse([n for n in dosyalar if n.endswith(("ders.json", "ders.js"))], paket)
                self.assertTrue(self.yerelde_var(d, metin.split()[6]), "öğretmenin dersinde durur")

    def test_temiz_etiketler_ve_parca_adlari_alinti_sayilmaz(self):
        d = self.taslak()
        self.taslaga_bolum_koy(d, [{"type": "draw", "template": "dis", "labels": [
            "kron", "mine", {"part": "dentin", "text": "Dentin"}, {"part": "pulpa", "text": "Pulpa odası", "side": "sag"}]}])
        self.assertNotIn("yerel_kalanlar", sh.denetle(d))
        sh.paketle(d, cikis=self.cikis)
        self.assertIn("akut/ders.json", self.paket_dosyalari()["acik"])

    def test_etiket_yazisi_okunan_yazidir(self):
        import anlatim_kaydi as ak
        c = {"type": "draw", "template": "dis", "labels": ["kron", {"part": "mine", "text": "Mine yazısı", "side": "sol",
                                                                    "color": "accent"}], "title": "Başlık"}
        self.assertEqual(ak.okunan_yazilar(c), ["Mine yazısı", "Başlık"])
        self.assertEqual(ak.yapi_yazilari(c), ["draw", "dis", "kron", "mine", "sol", "accent"])


def tr_buyuk(metin):
    """Türkçe kuralıyla büyük harf (i -> İ, ı -> I)."""
    return metin.replace("i", "İ").replace("ı", "I").upper()


NFD_CUMLESI = ("Şişkin dişeti çeperindeki ölçümler güçlü bir ilişkiyi gösterdiği için öğrenci önce sondalama "
               "değerlerini özenle çizelgeye işler ve çıkan sonucu hocasıyla tartışır")


class TurkceBuyukHarfVeUnicode(Temel):
    """Ö3: kopya denetimi iki tarafı da aynı biçime indirir (NFKC, biçim karakterleri, Türkçe I/İ/ı, casefold).
    Büyük harfle yazılmış Türkçe alıntı ve ayrışık harfli (NFD) kaynak ya da kopya yakalanır."""

    def test_sozcukler_ayni_bicime_iner(self):
        import anlatim_kaydi as ak
        import unicodedata
        t = yt.IN_GIZLI_CUMLE
        beklenen = ak._sozcukler(t)
        for ad, v in (("Türkçe büyük harf", tr_buyuk(t)), ("Python upper", t.upper()), ("NFD", unicodedata.normalize("NFD", t)),
                      ("NFD büyük", unicodedata.normalize("NFD", tr_buyuk(t))), ("yumuşak tire", t.replace("kesinlikle", "kesin\u00adlikle")),
                      ("sıfır genişlikli", t.replace(" girmemesi", " gir\u200bmemesi"))):
            self.assertEqual(ak._sozcukler(v), beklenen, ad)
        self.assertEqual(ak._sozcukler("IMPLANT İMPLANT ımplant Implant ﬁbrin"), ["implant"] * 4 + ["fibrin"])

    def test_buyuk_harfli_ve_nfd_alinti_pakete_girmez(self):
        import unicodedata
        d = self.taslak()
        # Ayrışık harfli (NFD) kaynak: "Hiç paylaşılmaz" bir not.
        sh.not_ekle(d, unicodedata.normalize("NFD", "# NFD\n\n" + NFD_CUMLESI + ". " + "Ek cümle burada durur. " * 10)
                    .encode("utf-8"), "nfd.md", "paylasilmaz")
        ogeler = {"N1": tr_buyuk(yt.IN_GIZLI_CUMLE), "N2": yt.IN_GIZLI_CUMLE.upper(), "N3": yt.IN_MAKALE_CUMLESI.upper(),
                  "N4": yt.IN_MAKALE_CUMLESI.title(), "N5": NFD_CUMLESI, "N6": unicodedata.normalize("NFD", yt.IN_GIZLI_CUMLE),
                  "N7": tr_buyuk(NFD_CUMLESI)}
        for i, metin in ogeler.items():
            sh.oge_kaydet(d, "onemli", {"id": i, "metin": metin})
        sh.oge_kaydet(d, "onemli", {"id": "N8", "metin": "Kendi cümlemle yazdığım KISA ve TEMİZ bir önemli nokta; ILIK ışık."})
        den = sh.denetle(d)
        self.assertEqual(den["hatalar"], [])
        self.assertEqual(sorted(x["id"] for x in den.get("yerel_kalanlar", [])), sorted(ogeler))
        sh.paketle(d, cikis=self.cikis)
        for paket in ("acik", "fakulte"):
            eg = yt.json.loads(self.paket_dosyalari()[paket]["%s/egitmen.json" % ("akut" if paket == "acik" else "ozel-akut")])
            self.assertEqual([x["id"] for x in eg.get("onemliNoktalar", [])], ["N8"], paket)


class SunucudaGorselOnayi(yt.SunucudaNotOnayi):
    kurulu = yt.PaketteBolumler.kurulu
    elle_ders_koy = Temel.elle_ders_koy

    def test_arac_sureci_gorseli_onaylayamaz(self):
        d = self.taslak()
        sh.paketle(d, cikis=self.cikis)
        self.elle_ders_koy(d, say="Kendi cümlem.")
        sh.ders_json_ice_al(d)
        kod, _ = self.iste("gorsel_onayla", {"ders": d, "id": "fig2"}, arac=True)
        self.assertEqual(kod, 403)
        self.assertNotIn("gorsel_onaylari", sh.taslak_oku(d))
        kod, t = self.iste("gorsel_onayla", {"ders": d, "id": "fig2"})
        self.assertEqual((kod, sorted(t["gorsel_onaylari"])), (200, ["fig2"]))

    def test_tarayicida_gorsel_onayi_ve_elle_eklenenler(self):
        """9. adım: taslağa alınan görsel "onayınızı bekliyor" etiketiyle ve kendisiyle görünür; "Önizledim, onayla"
        deyince "onaylı" olur. Elle eklenen dosyalar Kemal'in cümlesiyle listelenir."""
        import tarayici
        if not tarayici.var():
            self.skipTest("Playwright / Chromium yok")
        from playwright.sync_api import sync_playwright
        d = self.taslak()
        sh.paketle(d, cikis=self.cikis)
        self.elle_ders_koy(d, say="Kendi cümlem.")
        with open(self.kurulu(d, "assets", "fig2.jpg"), "wb") as f:
            f.write(PNG)
        sh.ders_json_ice_al(d)
        kok = self.adres.replace("/api/sihirbaz/", "/")
        istenen = []

        def kurulu_ders(route):  # sayfanın gösterdiği görsel, bu bilgisayara kurulu dersten gelir
            istenen.append(route.request.url)
            yol = self.kurulu(d, *route.request.url.split("/lessons/ozel-%s/" % d, 1)[1].split("/"))
            with open(yol, "rb") as f:
                route.fulfill(status=200, body=f.read(), content_type="image/png")
        with sync_playwright() as p:
            b = p.chromium.launch()
            try:
                s = b.new_page(viewport={"width": 1280, "height": 1000})
                s.route("**/lessons/ozel-%s/**" % d, kurulu_ders)
                s.goto(kok + "sihirbaz.html?ders=%s#a9" % d)
                li = s.locator("#denetim .sh-ice-gorseller li")
                li.wait_for(state="visible")
                self.assertIn("onayınızı bekliyor", li.inner_text())
                self.assertIn("onaylarsanız yalnız fakülte paketine girer", li.inner_text())
                s.wait_for_function("() => { const i = document.querySelector('#denetim img.sh-ice-gorsel'); "
                                    "return i && i.complete && i.naturalWidth > 0; }")
                self.assertTrue(istenen[0].endswith("/lessons/ozel-%s/assets/fig2.jpg" % d), istenen)
                self.assertIn(ELLE_CUMLESI, s.locator("#denetim").inner_text())
                li.get_by_role("button", name="Önizledim, onayla").click()
                s.wait_for_function("() => /onaylı/.test(document.querySelector('#denetim .sh-ice-gorseller').innerText)")
                self.assertEqual(s.locator("#denetim .sh-ice-gorseller button").count(), 0)
                self.assertEqual(sorted(sh.taslak_oku(d)["gorsel_onaylari"]), ["fig2"])
            finally:
                b.close()


if __name__ == "__main__":
    unittest.main()

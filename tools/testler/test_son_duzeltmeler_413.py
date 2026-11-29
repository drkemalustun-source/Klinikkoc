"""4.1.3 yayın öncesi son düzeltmeler (son denetim, 29 Kasım 2026).

K1: Kurulu derse elle eklenen ders.json ve yan dosyaları (ders.js, kaynak dizini, vaka paketi, sihirbazın üretmediği
görseller) öğretmenin bu bilgisayarındaki derste kalır ama hiçbir pakete ve öğrenci arşivine girmez (Kemal, 29 Kasım:
"Yalnız benim bilgisayarımda kalsın"). Paketle sonucu ve 9. adım bunları listeler.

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


if __name__ == "__main__":
    unittest.main()

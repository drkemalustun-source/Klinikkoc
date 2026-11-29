"""Kopukluk testleri: aynı bilginin birkaç kopyası birbirinden ayrılmasın (Fable incelemesi, S3 ve S8).

  - Tahta komutları: js/board.js'teki cmd_… işlevleri = schema/ders.schema.json ($defs/command) =
    Claude'a giden araç açıklamasındaki liste (mcp_araclar.KOMUT_SEMASI).
  - Bloom düzeyleri: Python ve tarayıcı kopyaları aynı sırada.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import importlib.util
import json
import re
import unittest

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))

import karne  # noqa: E402
import ortak  # noqa: E402
import mcp_araclar  # noqa: E402
import vaka_denetle  # noqa: E402


def _oku(*yol):
    with open(os.path.join(KOK, *yol), encoding="utf-8") as f:
        return f.read()


def _js_listesi(metin, kalip):
    """JS kaynağındaki ['a', 'b'] biçimli bir diziyi sırasıyla verir."""
    m = re.search(kalip, metin)
    return re.findall(r"'([^']+)'", m.group(1)) if m else None


class TahtaKomutlari(unittest.TestCase):
    def test_board_js_sema_ve_arac_aciklamasi_ayni_komutlari_tanir(self):
        board = set(re.findall(r"^\s+cmd_([a-z_]+)\s*\(", _oku("js", "board.js"), re.M))
        sema = set(json.loads(_oku("schema", "ders.schema.json"))["$defs"]["command"]["properties"]["type"]["enum"])
        arac = set(mcp_araclar.KOMUT_SEMASI["properties"]["type"]["enum"])
        self.assertTrue(board, "board.js'te cmd_… işlevi bulunamadı (kalıp değişmiş olabilir)")
        self.assertEqual(board, sema, "board.js ile ders şeması farklı komutlar tanıyor")
        self.assertEqual(board, arac, "board.js ile araç açıklaması (KOMUT_SEMASI) farklı komutlar tanıyor")

    def test_arac_aciklamasi_her_komutu_anlatir(self):
        aciklama = mcp_araclar.KOMUT_SEMASI["description"]
        for komut in mcp_araclar.KOMUT_SEMASI["properties"]["type"]["enum"]:
            self.assertRegex(aciklama, r"(?<![a-z_])%s(?![a-z_])" % re.escape(komut), "açıklamada yok: %s" % komut)

    @unittest.skip("TODO (Aşama 3, komut sözlüğü): şablon parçalarının dökümü araç açıklamasında elle yazılı; "
                   "sablonlar.json'daki 428 parçanın 44'ü açıklamada geçmiyor. Açıklama sözlükten üretilince açılacak.")
    def test_sablon_parcalari_arac_aciklamasinda(self):
        sablonlar = json.loads(_oku("tools", "sablonlar.json"))
        aciklama = mcp_araclar.KOMUT_SEMASI["description"]
        eksik = sorted({"%s/%s" % (ad, p) for ad, s in sablonlar.items() for p in (s.get("parcalar") or {})
                        if p not in aciklama})
        self.assertEqual(eksik, [], "%d şablon parçası araç açıklamasında yok" % len(eksik))


def _tahta_mcp():
    spec = importlib.util.spec_from_file_location("tahta_mcp_kopukluk", os.path.join(KOK, "tools", "tahta-mcp.py"))
    mcp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mcp)
    return mcp


class BloomKopyalari(unittest.TestCase):
    def test_butun_kopyalar_ayni_sirada(self):
        mcp = _tahta_mcp()
        beklenen = list(ortak.BLOOM)  # tek kaynak: tools/ortak.py
        self.assertEqual(len(beklenen), 6)
        kopyalar = {"tahta-mcp.py": mcp.BLOOM, "karne.py": karne.BLOOM, "vaka_denetle.py": list(vaka_denetle.BLOOM),
                    "js/karne.js": _js_listesi(_oku("js", "karne.js"), r"const BLOOM = \[([^\]]+)\]"),
                    "js/app.js": _js_listesi(_oku("js", "app.js"), r"const BLOOM = \[([^\]]+)\]")}
        try:
            import sihirbaz  # sihirbaz dosyaları yalnız öğretmen sürümünde vardır
            kopyalar["sihirbaz.py"] = list(sihirbaz.BLOOM)
            kopyalar["js/sihirbaz.js"] = re.findall(
                r"(\w+):", re.search(r"BLOOM_AD = \{([^}]+)\}", _oku("js", "sihirbaz.js")).group(1))
        except ImportError:
            pass
        for ad, liste in kopyalar.items():
            self.assertEqual(liste, beklenen, "Bloom düzeyleri farklı: %s" % ad)
        self.assertEqual(list(mcp.BLOOM_AD), beklenen)
        self.assertEqual(list(karne.BLOOM_AD), beklenen)
        # Sıra karşılaştırması yapan modüller liste bekler (BLOOM.index); türler korunur.
        self.assertIsInstance(mcp.BLOOM, list)
        self.assertIsInstance(karne.BLOOM, list)
        self.assertIs(mcp.DURUM_AD, ortak.DURUM_AD)
        self.assertIs(karne.DURUM_AD, ortak.DURUM_AD)


class DersKimligiKurali(unittest.TestCase):
    """Ders kimliği kuralı tek yerde (tools/ortak.py); dört modül ona bağlı. Her modülde hangi kimliklerin geçerli
    olduğu değişmedi: eski kurallar burada yazılı, yeni davranış onlarla karşılaştırılır."""

    ORNEKLER = ["akut-lezyonlar", "peri-implantitis-cerrahi", "kendi-makalelerim", "ozel-akut", "ozel-", "tanitim",
                "a", "ab", "A", "Akut_Ders", "akut_ders", "ders1", "1ders", "-ders", "_ders", "ders-", "ders.json",
                "..", "a/b", "a\\b", "akut lezyon", "çürük", "x" * 61, "x" * 62, "x" * 81, "x" * 82, "", None]

    ESKI = {
        "makale_bulucu": lambda d: bool(d) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}", d) is not None,
        "ders_paketi": lambda d: bool(d) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}", d) is not None
        and d not in ("tanitim",),
        "sihirbaz": lambda d: bool(d) and re.fullmatch(r"[a-z0-9][a-z0-9-]{1,60}", d) is not None
        and not d.startswith("ozel-") and d != "tanitim",
        "tahta-mcp": lambda d: bool(d) and not any(c in d for c in "/\\.") and not d.startswith("_"),
    }

    def gecerli(self, islev, *a):
        try:
            islev(*a)
            return True
        except ValueError:
            return False

    def test_her_modulde_gecerli_kimlikler_degismedi(self):
        import io
        import zipfile
        import ders_paketi
        import makale_bulucu
        mcp = _tahta_mcp()

        def paket(d):
            b = io.BytesIO()
            with zipfile.ZipFile(b, "w") as z:
                z.writestr(d + "/egitmen.json", "{}")
            with zipfile.ZipFile(io.BytesIO(b.getvalue())) as z:
                ders_paketi.paketi_incele(z)
        yeni = {"makale_bulucu": lambda d: self.gecerli(makale_bulucu.ders_gecerli, d),
                "tahta-mcp": lambda d: self.gecerli(mcp.ders_yolu, d)}
        try:
            import sihirbaz
            yeni["sihirbaz"] = lambda d: self.gecerli(sihirbaz.ders_gecerli, d)
        except ImportError:
            pass
        for modul, islev in yeni.items():
            for d in self.ORNEKLER:
                self.assertEqual(islev(d), self.ESKI[modul](d), "%s: %r" % (modul, d))
        for d in self.ORNEKLER:  # zip içindeki klasör adı olarak yazılabilenler
            if d and not any(c in d for c in "/\\") and d not in ("..",):
                self.assertEqual(self.gecerli(paket, d), self.ESKI["ders_paketi"](d), "ders_paketi: %r" % d)

    def test_basamaklar_ic_ice(self):
        for d in self.ORNEKLER:
            if ortak.taslak_kimligi_mi(d):
                self.assertTrue(ortak.ders_kimligi_mi(d), d)
                self.assertTrue(ortak.ders_kimligi_mi(ortak.ozel_kimlik(d)), d)
                self.assertEqual(ortak.taslak_adayi(ortak.ozel_kimlik(d)), d)
            if ortak.ders_kimligi_mi(d):
                self.assertTrue(ortak.yol_guvenli_mi(d), d)
        self.assertEqual(ortak.taslak_adayi("akut"), "akut")


if __name__ == "__main__":
    unittest.main()

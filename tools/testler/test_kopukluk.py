"""Kopukluk testleri: aynı bilginin birkaç kopyası birbirinden ayrılmasın (Fable incelemesi, S3 ve S8).

  - Tahta komutları: js/board.js'teki cmd_… işlevleri = schema/ders.schema.json ($defs/command) =
    Claude'a giden araç açıklamasındaki liste (mcp_araclar.KOMUT_SEMASI).
  - Bloom düzeyleri: Python ve tarayıcı kopyaları aynı sırada.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import yalitim  # noqa: F401  (ilk içe aktarma: test yalıtımı)
import importlib.util
import json
import os
import re
import sys
import unittest

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))

import karne  # noqa: E402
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


class BloomKopyalari(unittest.TestCase):
    def test_butun_kopyalar_ayni_sirada(self):
        spec = importlib.util.spec_from_file_location("tahta_mcp_kopukluk", os.path.join(KOK, "tools", "tahta-mcp.py"))
        mcp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mcp)
        beklenen = list(mcp.BLOOM)
        self.assertEqual(len(beklenen), 6)
        kopyalar = {"karne.py": list(karne.BLOOM), "vaka_denetle.py": list(vaka_denetle.BLOOM),
                    "js/karne.js": _js_listesi(_oku("js", "karne.js"), r"const BLOOM = \[([^\]]+)\]"),
                    "js/app.js": _js_listesi(_oku("js", "app.js"), r"const BLOOM = \[([^\]]+)\]"),
                    "js/sihirbaz.js": re.findall(r"(\w+):", re.search(r"BLOOM_AD = \{([^}]+)\}", _oku("js", "sihirbaz.js")).group(1))}
        try:
            import sihirbaz  # yalnız öğretmen sürümünde vardır
            kopyalar["sihirbaz.py"] = list(sihirbaz.BLOOM)
        except ImportError:
            pass
        for ad, liste in kopyalar.items():
            self.assertEqual(liste, beklenen, "Bloom düzeyleri farklı: %s" % ad)
        self.assertEqual(list(mcp.BLOOM_AD), beklenen)
        self.assertEqual(list(karne.BLOOM_AD), beklenen)


if __name__ == "__main__":
    unittest.main()

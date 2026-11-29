"""Dersin istediği program sürümü (gereken_surum) okunur (4.1.3, bağımsız inceleme Ö4).

Yeni şekil ya da komut kullanan ders dosyası gereken_surum taşır (tools/komut_denetle.py yazar). Program o sürümden
eskiyse: paket KURULMAZ ("önce programı güncelleyin"); zaten kurulu ders açılır ama uyarı verilir (egitmen_hazirla,
oynatıcı, arşivden geri yükleme). Karşılaştırma güncelleme denetimindekiyle aynıdır (surum.yeni_mi).
Öğrenci sürümünde de çalışır.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
import zipfile

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "tools"))

import ders_paketi  # noqa: E402
import ders_sonu  # noqa: E402
import surum  # noqa: E402

ILETI = "Bu ders KlinikKoç %s ya da sonrası ister; önce programı güncelleyin."


def paket_yap(yol, ders="yeni-ders", ders_json=None, egitmen_json=None):
    with zipfile.ZipFile(yol, "w") as z:
        if ders_json is not None:
            z.writestr(ders + "/ders.json", json.dumps(dict({"schemaVersion": 1, "id": ders, "title": "Yeni ders",
                                                             "goals": [], "sections": []}, **ders_json), ensure_ascii=False))
        if egitmen_json is not None:
            z.writestr(ders + "/egitmen.json", json.dumps(dict({"surum": 1, "baslik": "Yeni ders", "egitmen": "inci",
                                                                "izinliEgitmenler": ["inci"], "hedefler": []}, **egitmen_json),
                                                          ensure_ascii=False))
    return yol


class Temel(unittest.TestCase):
    PROGRAM = "4.1.3"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kok = os.path.join(self.tmp.name, "program")
        os.makedirs(os.path.join(self.kok, "lessons"))
        self.eski = (ders_paketi.KOK, surum.surum)
        ders_paketi.KOK = self.kok
        surum.surum = lambda: self.PROGRAM  # çalışan programın sürümü (depodaki SURUM dosyasına bağlı kalmasın)
        self.zip = os.path.join(self.tmp.name, "paket.zip")

    def tearDown(self):
        ders_paketi.KOK, surum.surum = self.eski
        self.tmp.cleanup()

    def kurulu(self, *parca):
        return os.path.join(self.kok, "lessons", "yeni-ders", *parca)


class PaketKurma(Temel):
    def test_yeni_surum_isteyen_paket_kurulmaz(self):
        for dosyalar in ({"ders_json": {"gereken_surum": "4.1.4"}},
                         {"egitmen_json": {"gereken_surum": "4.2"}},
                         {"ders_json": {"gereken_surum": "4.1.3"}, "egitmen_json": {"gereken_surum": "5.0.0"}}):
            paket_yap(self.zip, **dosyalar)
            with self.assertRaises(ValueError) as h:
                ders_paketi.yukle(self.zip)
            istenen = max(x["gereken_surum"] for x in dosyalar.values())
            self.assertEqual(str(h.exception), ILETI % istenen)
            self.assertEqual(os.listdir(os.path.join(self.kok, "lessons")), [], "hiçbir dosya yazılmadı, liste değişmedi")

    def test_ayni_ya_da_eski_surum_isteyen_ve_hic_istemeyen_paket_kurulur(self):
        for i, dosyalar in enumerate(({"ders_json": {"gereken_surum": "4.1.3"}}, {"egitmen_json": {"gereken_surum": "4.1.2"}},
                                      {"ders_json": {}}, {"egitmen_json": {"gereken_surum": ""}},
                                      {"ders_json": {"gereken_surum": 5}}, {"ders_json": {"gereken_surum": "sürüm"}})):
            paket_yap(self.zip, **dosyalar)
            self.assertEqual(ders_paketi.yukle(self.zip, uzerine=True)["ders"], "yeni-ders", i)
            self.assertIsNone(ders_paketi.kurulu_dersin_surum_uyarisi("yeni-ders"), i)

    def test_guncelleme_paketi_reddedilince_kurulu_ders_yerinde_kalir(self):
        paket_yap(self.zip, ders_json={"title": "Eski hâli"})
        ders_paketi.yukle(self.zip)
        paket_yap(self.zip, ders_json={"title": "Yeni hâli", "gereken_surum": "4.1.4"})
        with self.assertRaises(ValueError):
            ders_paketi.yukle(self.zip, uzerine=True)
        with open(self.kurulu("ders.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["title"], "Eski hâli")
        self.assertFalse([a for a in os.listdir(os.path.join(self.kok, "lessons")) if a.startswith(".kur-") or a.endswith(".eski")])

    def test_ders_paketi_sayfasi_ve_ders_paketi_ekle_araci_ayni_iletiyi_verir(self):
        paket_yap(self.zip, ders_json={"gereken_surum": "4.1.4"})
        # 1) Ders paketleri sayfası (sunucu ucu): hata iletisi sayfada gösterilir.
        import http.server
        import threading
        import urllib.error
        import urllib.request
        import sunucu
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), sunucu.Isleyici)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with open(self.zip, "rb") as f:
                istek = urllib.request.Request("http://127.0.0.1:%d/api/makale/paket" % srv.server_address[1], data=f.read())
            with self.assertRaises(urllib.error.HTTPError) as h:
                urllib.request.urlopen(istek, timeout=10)
            self.assertEqual((h.exception.code, json.loads(h.exception.read().decode("utf-8"))), (400, {"hata": ILETI % "4.1.4"}))
        finally:
            srv.shutdown()
            srv.server_close()
        # 2) Claude'un ders_paketi_ekle aracı: araç hatası olarak aynı ileti.
        spec = importlib.util.spec_from_file_location("tahta_mcp_kur", os.path.join(KOK, "tools", "tahta-mcp.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        m._hatayi_forma_yaz = lambda *a, **k: None
        r = m.isle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "ders_paketi_ekle", "arguments": {"zip": self.zip}}})
        sonuc = r["result"] if "result" in r else r
        self.assertTrue(sonuc.get("isError"))
        self.assertEqual(sonuc["content"][0]["text"], "Hata: " + ILETI % "4.1.4")
        self.assertEqual(os.listdir(os.path.join(self.kok, "lessons")), [])

    def test_komut_satirinda_ileti(self):
        paket_yap(self.zip, ders_json={"gereken_surum": "9.9.9"})
        # Depodaki sürüm kaç olursa olsun 9.9.9'dan eskidir; kurulum geçici bir program klasörüne denenir.
        betik = ("import sys; sys.path.insert(0, %r); import ders_paketi; ders_paketi.KOK = %r\n"
                 "sys.argv = ['ders_paketi.py', '--yukle', %r, '--makalesiz']; sys.exit(ders_paketi.main())\n"
                 % (os.path.join(KOK, "tools"), self.kok, self.zip))
        r = subprocess.run([sys.executable, "-c", betik], capture_output=True, text=True, encoding="utf-8",
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("Kurulamadı: " + ILETI % "9.9.9", r.stdout)
        self.assertFalse(os.path.exists(self.kurulu()))

    def test_karsilastirma_guncelleme_denetimiyle_ayni(self):
        for gereken, program, beklenen in (("4.1.3", "4.1.2", True), ("4.1.3", "4.1.3", False), ("4.1.3", "4.2", False),
                                           ("4.10.0", "4.9.9", True), ("4.1", "4.1.0", False), ("4.1.3", "4.1.3-beta", False)):
            self.PROGRAM = program
            self.assertEqual(surum.yeni_mi(gereken), beklenen)
            self.assertEqual(ders_paketi.surum_uyarisi(gereken), (ILETI % gereken) if beklenen else None, (gereken, program))
        self.assertIsNone(ders_paketi.surum_uyarisi(None))


class KuruluDers(Temel):
    """Zaten kurulu ders (ör. program eski sürüme döndürüldü ya da ders elle kopyalandı): çökmez, uyarır."""

    def kur(self, **dosyalar):
        paket_yap(self.zip, **dosyalar)
        ders_paketi.yukle(self.zip, uzerine=True, surum_denetimi=False)

    def test_kurulu_dersin_uyarisi(self):
        self.kur(ders_json={"gereken_surum": "4.1.4"}, egitmen_json={})
        self.assertEqual(ders_paketi.kurulu_dersin_surum_uyarisi("yeni-ders"), ILETI % "4.1.4")
        self.PROGRAM = "4.1.4"
        self.assertIsNone(ders_paketi.kurulu_dersin_surum_uyarisi("yeni-ders"))
        self.assertIsNone(ders_paketi.kurulu_dersin_surum_uyarisi("olmayan-ders"))
        with open(self.kurulu("ders.json"), "w", encoding="utf-8") as f:
            f.write("{bozuk")
        self.assertIsNone(ders_paketi.kurulu_dersin_surum_uyarisi("yeni-ders"), "bozuk dosya çökertmez")

    def test_egitmen_hazirla_uyarir(self):
        spec = importlib.util.spec_from_file_location("tahta_mcp_surum", os.path.join(KOK, "tools", "tahta-mcp.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.kur(egitmen_json={"gereken_surum": "4.1.4", "hedefler": [{"id": "H1", "baslik": "Hedef", "bloom": "anla"}]})
        shutil.copytree(os.path.join(KOK, "egitmenler"), os.path.join(self.kok, "egitmenler"))
        m.KOK = self.kok
        m.KAYIT_KOK, m.ESKI_KAYIT_KOK, m._DEPO = os.path.join(self.tmp.name, "kayitlar"), os.path.join(self.tmp.name, "eski"), None
        r = m.ISLEYICILER["egitmen_hazirla"]({"ders": "yeni-ders"})
        self.assertFalse(r.get("isError"), r["content"][0]["text"][:300])
        ders = json.loads(r["content"][0]["text"])["ders"]
        self.assertEqual(ders["surum_uyarisi"], ILETI % "4.1.4" + " Güncellenene kadar bu dersin bazı çizimleri tahtada eksik "
                         "görünebilir; derse başlamadan öğrenciye programı güncellemesini söyle.")
        self.PROGRAM = "4.1.4"
        r = m.ISLEYICILER["egitmen_hazirla"]({"ders": "yeni-ders"})
        self.assertNotIn("surum_uyarisi", json.loads(r["content"][0]["text"])["ders"])

    def test_egitmen_hazirla_yalniz_ders_json_damgaliysa_da_uyarir(self):
        # Sihirbazın bölümlü dersi: kutu/ekle bölümdeyse damga yalnız ders.json'dadır (egitmen.json'da olmayabilir).
        spec = importlib.util.spec_from_file_location("tahta_mcp_surum2", os.path.join(KOK, "tools", "tahta-mcp.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        bolum = {"id": "B1", "title": "Bölüm", "goals": ["H1"], "steps": [{"id": "B1-a1", "say": "Anlatım.", "board": [
            {"type": "draw", "shapes": [{"kind": "kutu", "x": 5, "y": 5, "w": 40, "text": "Kutu"}]}]}]}
        hedefler = [{"id": "G", "title": "Hedef", "subgoals": [{"id": "H1", "text": "Hedef", "bloom": "anla"}]}]
        shutil.copytree(os.path.join(KOK, "egitmenler"), os.path.join(self.kok, "egitmenler"))
        m.KOK = self.kok
        m.KAYIT_KOK, m.ESKI_KAYIT_KOK, m._DEPO = os.path.join(self.tmp.name, "kayitlar"), os.path.join(self.tmp.name, "eski"), None
        for dosyalar in ({"ders_json": {"gereken_surum": "4.1.4", "goals": hedefler, "sections": [bolum]}},
                         {"ders_json": {"gereken_surum": "4.1.4", "goals": hedefler, "sections": [bolum]},
                          "egitmen_json": {"hedefler": [{"id": "H1", "baslik": "Hedef", "bloom": "anla"}]}}):
            shutil.rmtree(self.kurulu(), ignore_errors=True)
            self.kur(**dosyalar)
            if hasattr(m.ders_modeli, "_ONBELLEK"):
                m.ders_modeli._ONBELLEK.clear()
            r = m.ISLEYICILER["egitmen_hazirla"]({"ders": "yeni-ders"})
            self.assertFalse(r.get("isError"), r["content"][0]["text"][:300])
            self.assertTrue(json.loads(r["content"][0]["text"])["ders"].get("surum_uyarisi", "").startswith(ILETI % "4.1.4"),
                            sorted(dosyalar))

    @unittest.skipUnless(shutil.which("node"), "Node yok")
    def test_oynatici_uyarisi(self):
        betik = ("global.window = {AT: {config: {version: process.argv[2]}}}; require(process.argv[1]); const AT = window.AT;"
                 "console.log(JSON.stringify([AT.dersSurumUyarisi({gereken_surum: '4.1.4'}), AT.dersSurumUyarisi({gereken_surum: '4.1.3'}),"
                 "AT.dersSurumUyarisi({}), AT.dersSurumUyarisi({gereken_surum: 5}), AT.surumYeniMi('4.10', '4.9.9'),"
                 "AT.surumYeniMi('4.1', '4.1.0'), AT.surumYeniMi('4.1.3', '4.1.3-beta'), AT.surumYeniMi('x', '0')]))")
        r = subprocess.run(["node", "-e", betik, os.path.join(KOK, "js", "core.js"), "4.1.3"], capture_output=True, text=True,
                           encoding="utf-8", check=True)
        self.assertEqual(json.loads(r.stdout), [
            ILETI % "4.1.4" + " Güncellenene kadar bazı çizimler eksik görünebilir.", "", "", "", True, False, False, False])
        with open(os.path.join(KOK, "js", "app.js"), encoding="utf-8") as f:
            self.assertIn("AT.dersSurumUyarisi(lesson)", f.read(), "oynatıcı dersi açarken uyarıyı gösterir")


if __name__ == "__main__":
    unittest.main()

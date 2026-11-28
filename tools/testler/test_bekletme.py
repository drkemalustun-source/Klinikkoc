"""Komut bekletme testleri (4.1.3, Aşama 5).

Öğrencinin cevaplanmamış sözü varken gelen anlatım reddedilmez, sunucuda bekletilir; Claude öğrenciye cevap verip
anlatima_devam çağırınca sırayla oynar, anlatima_devam(birak) ile atılır. Bekletmeyi bilmeyen eski araç süreci
bugünkü ret cevabını alır (yoksa bölüm iki kez oynardı). Gerçek sunucu ve gerçek araç süreci çalışır.
Çalıştırma:  python -m unittest discover -s tools/testler -v
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tek dosya çalıştırılırken de yalitim bulunsun
import yalitim  # noqa: E402,F401  (ilk içe aktarma: test yalıtımı)
import json
import threading
import time
import unittest
import urllib.request

from test_canli_akis import AkisTemeli  # noqa: E402

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
A1 = {"tur": "adimlar", "adimlar": [{"anlat": "Birinci bölüm."}]}
A2 = {"tur": "adimlar", "adimlar": [{"anlat": "İkinci bölüm."}]}
CEVAP = {"tur": "adimlar", "adimlar": [{"anlat": "Sorunuzun cevabı."}]}


class SunucudaBekletme(AkisTemeli):
    """Sunucunun kuralı (tools/sunucu.py, Canli.gonder ve bitti)."""

    def devam(self, birak=False, sayfa_sonucu=None):
        """anlatima_devam'ın sunucudaki karşılığı: devam komutu gider, sahte sayfa uygulandığını bildirir."""
        r = self.c.gonder({"tur": "devam", "birak": birak}, 0)
        self.c.bitti(r["no"], sayfa_sonucu or {"durum": "devam_edilecek_anlatim_yok"}, {})
        return self.c.sonuclar[r["no"]]

    def test_bekletilir_soz_verilir_devamla_sirayla_oynar(self):
        self.c.soyle("bir sorum var")
        r = self.c.gonder(A1, 0, bekletir=True)
        self.assertEqual(r["durum"], "bekletildi")
        self.assertEqual(r["kullanici_konustu"], "bir sorum var", "öğrencinin sözü bekletme cevabıyla Claude'a gider")
        self.assertNotIn("gonderilmedi", r, "gonderilmedi 'yeniden gönder' demektir; bekletilen komut yeniden gönderilmez")
        self.assertNotIn("no", r, "bekletilen komut numarasını tahtaya giderken alır")
        self.assertIn("yeniden gönderme", r["not"])
        self.assertEqual(self.c.kuyruk, [], "bekletilen komut tahtaya gitmedi")
        self.assertEqual(self.c.durum()["bekletilen"], 1)
        # Claude öğrenciye cevap verir: bekleyen söz kalmadığı için cevap doğrudan tahtaya gider.
        c = self.c.gonder(CEVAP, 0)
        self.assertEqual((c["durum"], self.c.kuyruk[-1]["adimlar"]), ("sürüyor", CEVAP["adimlar"]))
        self.c.bitti(c["no"], {"durum": "bitti"}, {})
        # anlatima_devam: devam tahtada uygulanınca bekletilen komut numara alır ve sıraya girer.
        d = self.devam()
        self.assertEqual([x["bekletme"] for x in d["bekletilen"]], [r["bekletme"]])
        no = d["bekletilen"][0]["no"]
        k = self.c.kuyruk[-1]
        self.assertEqual((k["no"], k["adimlar"], k["bekletilmis"]), (no, A1["adimlar"], True))
        self.assertGreater(no, c["no"], "numara sayfanın son gördüğünden büyük olmalı (yoksa sayfa komutu hiç almaz)")
        self.assertEqual(self.c.bekletilen, [])
        self.c.bitti(no, {"durum": "bitti"}, {})
        self.assertEqual(self.c.sonuclar_ver([no, 999]), {"sonuclar": {str(no): {"durum": "bitti"}}})

    def test_birakinca_atilir(self):
        self.c.soyle("konu değişsin")
        r = self.c.gonder(A1, 0, bekletir=True)
        d = self.devam(birak=True, sayfa_sonucu={"durum": "birakildi"})
        self.assertEqual(d["birakilan_bekletme"], [r["bekletme"]])
        self.assertNotIn("bekletilen", d)
        self.assertEqual((self.c.bekletilen, self.c.kuyruk), ([], []))

    def test_durdur_bekletileni_de_atar(self):
        self.c.soyle("dur")
        self.c.gonder(A1, 0, bekletir=True)
        self.c.gonder({"tur": "dur"}, 0)
        self.assertEqual(self.c.bekletilen, [])
        self.assertNotIn("bekletilen", self.devam())

    def test_eski_arac_sureci_bugunku_reddi_alir(self):
        """Karma sürüm: bekletmeyi bildirmeyen (eski) araç süreci için hiçbir şey değişmez."""
        self.c.soyle("eski araç")
        r = self.c.gonder(A1, 0)
        self.assertEqual((r["durum"], r["gonderilmedi"], r["kullanici_konustu"]), ("kullanici_konustu", True, "eski araç"))
        self.assertIn("yeniden gönder", r["not"])
        self.assertEqual((self.c.bekletilen, self.c.kuyruk), ([], []))

    def test_yalniz_anlatim_bekletilir(self):
        for komut in ({"tur": "soru", "soru": "Hangisi?", "secenekler": ["A", "B"]}, {"tur": "temizle"}):
            self.c.soyle("söz")
            r = self.c.gonder(komut, 0, bekletir=True)
            self.assertTrue(r.get("gonderilmedi"), komut["tur"])
            self.assertEqual(self.c.bekletilen, [])

    def test_cevap_bekletilmez(self):
        """Söz Claude'a verildikten sonra gelen ilk komut büyük olasılıkla cevaptır: öğrenci o arada yeniden
        konuştuysa cevap bekletilmez, bugünkü gibi reddedilir (bekletilseydi anlatima_devam'a kadar tahtaya çıkmazdı)."""
        self.c.soyle("ilk soru")
        self.assertEqual(self.c.dinle(0)["metin"], "ilk soru")  # söz Claude'a verildi
        self.c.soyle("bir şey daha")
        r = self.c.gonder(CEVAP, 0, bekletir=True)
        self.assertEqual((r["durum"], r.get("gonderilmedi")), ("kullanici_konustu", True))
        # Cevap tahtaya gittikten sonra gelen anlatım yeniden bekletilebilir.
        self.c.gonder(CEVAP, 0, bekletir=True)
        self.c.soyle("üçüncü söz")
        self.assertEqual(self.c.gonder(A1, 0, bekletir=True)["durum"], "bekletildi")

    def test_teslim_edilemeyen_soz_cevap_beklentisi_dogurmaz(self):
        self.c.soyle("ulaşmayan söz")
        y = self.c.dinle(0, teslim=True)
        self.c.teslim_et(y["teslim"], False)  # Claude'a yazılamadı: söz kuyruğa döner
        self.assertEqual(self.c.gonder(A1, 0, bekletir=True)["durum"], "bekletildi")

    def test_ayni_yuk_yeniden_gonderilirse_iki_kez_oynamaz(self):
        self.c.soyle("soru")
        self.c.gonder(A1, 0, bekletir=True)
        self.c.gonder(A2, 0, bekletir=True)  # söz artık Claude'da: bu doğrudan gider
        self.assertEqual(len(self.c.bekletilen), 1)
        self.c.gonder(dict(A1), 0, bekletir=True)  # Claude bekletileni (eski alışkanlıkla) yeniden gönderdi
        self.assertEqual(self.c.bekletilen, [], "yeniden gönderilen anlatımın bekletilen kopyası düşer")
        self.assertNotIn("bekletilen", self.devam())

    def test_bayat_bekletilen_dusmus_olur(self):
        self.c.soyle("soru")
        self.c.gonder(A1, 0, bekletir=True)
        self.c.bekletilen[0]["t"] -= self.sunucu.BEKLETME_SN + 1
        self.assertNotIn("bekletilen", self.devam())

    def test_sinir_asilinca_ret(self):
        for i in range(self.sunucu.EN_COK_BEKLETILEN):
            self.c.cevap_bekleniyor = False
            self.c.soyle("söz %d" % i)
            self.assertEqual(self.c.gonder({"tur": "adimlar", "adimlar": [{"anlat": str(i)}]}, 0, bekletir=True)["durum"], "bekletildi")
        self.c.cevap_bekleniyor = False
        self.c.soyle("fazlası")
        self.assertTrue(self.c.gonder(A2, 0, bekletir=True).get("gonderilmedi"))

    def test_sirayla_iki_bekletilen(self):
        self.c.soyle("soru")
        r1 = self.c.gonder(A1, 0, bekletir=True)
        self.c.cevap_bekleniyor = False
        self.c.soyle("ek")
        r2 = self.c.gonder(A2, 0, bekletir=True)
        d = self.devam()
        self.assertEqual([x["bekletme"] for x in d["bekletilen"]], [r1["bekletme"], r2["bekletme"]])
        self.assertEqual([k["adimlar"] for k in self.c.kuyruk], [A1["adimlar"], A2["adimlar"]])


class AracSurecindeBekletme(AkisTemeli):
    """Gerçek araç süreci (tools/tahta-mcp.py) bekletmeyi bildiğini söyler ve bekletilenin bitişini bekler."""

    def sayfa_baslat(self):
        """Sahte tahta sayfası: anlatımı hemen bitirir; 'devam'a 'devam edilecek anlatım yok' der."""
        self.oynayan = []

        def sayfa():
            son = 0
            while True:
                try:
                    r = json.loads(urllib.request.urlopen(
                        "http://127.0.0.1:%d/api/canli/al?son=%d" % (self.port, son), timeout=30).read())
                except OSError:
                    return
                for k in r["komutlar"]:
                    son = max(son, k["no"])
                    if k["tur"] == "adimlar":
                        self.oynayan.append((k["adimlar"][0]["anlat"], bool(k.get("bekletilmis"))))
                        self.c.bitti(k["no"], {"durum": "bitti"}, {})
                    elif k["tur"] == "devam":
                        self.c.bitti(k["no"], {"durum": "birakildi" if k.get("birak") else "devam_edilecek_anlatim_yok"}, {})
        threading.Thread(target=sayfa, daemon=True).start()

    def test_bekletilen_bolum_yeniden_yazilmadan_oynar(self):
        cl = self.sahte_claude()
        self.sayfa_baslat()
        self.soyle("bir sorum var")
        y = cl.icerik(cl.yanit(cl.arac("tahta", {"adimlar": [{"anlat": "İkinci bölüm."}]}), 10))
        self.assertEqual((y["durum"], y["kullanici_konustu"]), ("bekletildi", "bir sorum var"))
        self.assertNotIn("gonderilmedi", y)
        self.assertEqual(self.oynayan, [])
        y = cl.icerik(cl.yanit(cl.arac("tahta", {"adimlar": [{"anlat": "Cevap."}]}), 10))
        self.assertEqual(y["durum"], "bitti")
        y = cl.icerik(cl.yanit(cl.arac("anlatima_devam"), 20))
        self.assertEqual(y["durum"], "bitti", "anlatima_devam bekletilen anlatımın bitişini bekler")
        self.assertEqual(len(y["bekletilen"]), 1)
        self.assertEqual(self.oynayan, [("Cevap.", False), ("İkinci bölüm.", True)])

    def test_birak_bekletileni_atar(self):
        cl = self.sahte_claude()
        self.sayfa_baslat()
        self.soyle("başka konuya geçelim")
        self.assertEqual(cl.icerik(cl.yanit(cl.arac("tahta", {"adimlar": [{"anlat": "İkinci bölüm."}]}), 10))["durum"], "bekletildi")
        y = cl.icerik(cl.yanit(cl.arac("anlatima_devam", {"birak": True}), 10))
        self.assertEqual(len(y["birakilan_bekletme"]), 1)
        time.sleep(0.3)
        self.assertEqual(self.oynayan, [])

    def test_arac_sureci_bekletmeyi_bildirir(self):
        with open(os.path.join(KOK, "tools", "tahta-mcp.py"), encoding="utf-8") as f:
            self.assertEqual(f.read().count('"bekletir": True'), 2, "gonder'in iki yolu da bekletmeyi bildirmeli")


class SayfadaBekletme(unittest.TestCase):
    def test_bekletilmis_komut_araya_girmez(self):
        with open(os.path.join(KOK, "js", "canli.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn("!k.bekletilmis && calisan && calisan.tur === 'adimlar'", js)


if __name__ == "__main__":
    unittest.main()

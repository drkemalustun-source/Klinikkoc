"""Çalışma oturumunun durumu (araç süreci, tools/tahta-mcp.py): tek yerde ve diskte.

Şimdilik "önce anlat" denetiminin gerektirdiği kadar: hangi öğrenci, hangi ders ve bu oturumda hangi hedeflerin
anlatımı GERÇEKTEN bitti. Öğrenci + ders başına küçük bir dosyada saklanır:
  <veri>/oturum/<öğrenci kimliği>/<ders>.json
Claude masaüstü yeniden açılırsa (araç süreci yeniden başlar) oturum kaldığı yerden sürer. Son etkinliğin üzerinden
OMUR_SN geçmişse oturum bitmiş sayılır ve yeni oturum boş başlar. Dosya öğrencinin cihazında kalır; kayıt klasörüne,
pakete ya da arşive girmez. Yalnız Python'un kendi kitaplığını kullanır.
"""
import json
import os
import threading
import time

import kayit_deposu as kd
import veri_yeri

SURUM = 1
OMUR_SN = 6 * 3600  # son etkinlikten bu kadar sonra oturum bitmiş sayılır
EN_COK_BEKLEYEN = 50


def _guvenli(ad):
    ad = str(ad or "")
    return bool(ad) and not any(c in ad for c in "/\\\x00") and ad not in (".", "..")


class Oturum:
    def __init__(self, kok=None):
        self.kok = kok            # None: veri klasöründeki "oturum" (her kullanımda sorulur; testler değiştirebilir)
        self.ders = None
        self.ogrenci = None       # egitmen_hazirla'dan kimlik; kayit_oku / kayit_yaz'dan ad ya da kimlik
        self._anlatilan = {}      # ders -> {hedef}: bu çalıştırmada anlatımı biten hedefler (öğrenci bilinmese de)
        self._bekleyen = {}       # komut no -> (ders, [hedef]): gönderilmiş, bitişi henüz görülmemiş anlatımlar
        self._kilit = threading.RLock()  # araçlar ayrı iş parçacıklarında çalışır

    # ---- kim, hangi ders ----
    def ac(self, ogrenci=None, ders=None):
        with self._kilit:
            if ders:
                self.ders = ders
            if ogrenci:
                self.ogrenci = ogrenci

    # ---- diskteki durum ----
    def klasor(self):
        return self.kok or os.path.join(veri_yeri.veri_kok(), "oturum")

    def yol(self, kimlik, ders):
        if not (_guvenli(kimlik) and _guvenli(ders)):
            return None
        return os.path.join(self.klasor(), kimlik, ders + ".json")

    def _oku(self, kimlik, ders):
        """Süren oturumun diskteki durumu; yoksa, bozuksa ya da süresi dolmuşsa None."""
        yol = self.yol(kimlik, ders)
        if not yol or not os.path.exists(yol):
            return None
        try:
            with open(yol, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return None
        if not isinstance(d, dict) or time.time() - float(d.get("son_etkinlik_t") or 0) > OMUR_SN:
            return None
        return d

    def _yaz(self, kimlik, ders, **alanlar):
        yol = self.yol(kimlik, ders)
        if not yol:
            return
        simdi = time.time()
        d = self._oku(kimlik, ders) or {"surum": SURUM, "ogrenci": kimlik, "ders": ders, "baslangic_t": simdi,
                                        "baslangic": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(simdi)),
                                        "anlatilan": []}
        d.update(alanlar)
        d["son_etkinlik_t"] = simdi
        try:
            kd.atomik_yaz(yol, d, yedekle=False)
        except OSError:
            pass  # disk yazılamasa da ders sürer; durum bellekte kalır

    # ---- anlatılan hedefler ----
    def anlatilanlar(self, kimlik, ders):
        """Bu oturumda anlatımı bitmiş hedefler: bu çalıştırmada görülenler + diskteki süren oturum."""
        with self._kilit:
            out = set(self._anlatilan.get(ders, ()))
            d = self._oku(kimlik, ders) if kimlik and ders else None
            if d:
                out.update(str(h) for h in d.get("anlatilan") or [])
            return out

    def anlatildi(self, kimlik, ders, hedefler):
        with self._kilit:
            self._anlatilan.setdefault(ders, set()).update(hedefler)
            if kimlik and ders:
                onceki = (self._oku(kimlik, ders) or {}).get("anlatilan") or []
                self._yaz(kimlik, ders, anlatilan=sorted(set(onceki) | set(hedefler)))

    # ---- bitişi beklenen anlatımlar ----
    def anlatim_bekliyor(self, no, ders, hedefler):
        """no'lu komut gönderildi. Hedefi varsa bitişi izlenir; yoksa aynı numaralı eski bir iz silinir."""
        with self._kilit:
            self._bekleyen.pop(no, None)
            if hedefler:
                self._bekleyen[no] = (ders, list(hedefler))
                for eski in sorted(self._bekleyen)[:-EN_COK_BEKLEYEN]:
                    del self._bekleyen[eski]

    def anlatim_al(self, no):
        """no'lu anlatımın izini kaldırır ve (ders, hedefler) döndürür; izlenmiyorsa None."""
        with self._kilit:
            return self._bekleyen.pop(no, None)

    def bekleyenleri_birak(self):
        with self._kilit:
            self._bekleyen.clear()

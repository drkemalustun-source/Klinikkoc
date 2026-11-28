"""Çalışma oturumunun durumu (araç süreci, tools/tahta-mcp.py): tek yerde ve diskte.

Araç sürecinin oturumla ilgili bildiği her şey tek bir Oturum nesnesinde durur (eskiden dört ayrı genel değişkendi:
OTURUM, _SON_EGITMEN, _AKTIF, _sessizlik):
  - kim, hangi ders          ogrenci, ders, kimlik          ("önce anlat" denetimi)
  - seçilen eğitmen          egitmenler[ders]               (sürüm damgası)
  - son araç çağrısı         aktif {ogrenci, ders}          (araç hatası o dersin değerlendirme formuna yazılır)
  - anlatılan hedefler       anlatilanlar / anlatildi       (yalnız anlatımı GERÇEKTEN biten hedefler)
  - bitişi beklenen anlatım  anlatim_bekliyor / anlatim_al  (komut no -> ders, hedefler)
  - bekletilen anlatım       bekletildi / bekletilen_al     (bekletme jetonu -> ders, hedefler)
  - sessizlik sayacı         sessizlik_bas                  (uzun sessizlikte dinlemeyi bırakma)

Diskte, öğrenci + ders başına küçük bir dosya:  <veri>/oturum/<öğrenci kimliği>/<ders>.json
  {surum, ogrenci, ders, egitmen, baslangic, baslangic_t, son_etkinlik_t, anlatilan: [hedef]}
Claude masaüstü yeniden açılırsa (araç süreci yeniden başlar) oturum kaldığı yerden sürer. Son etkinliğin üzerinden
OMUR_SN geçmişse oturum bitmiş sayılır ve yeni oturum boş başlar. Bellekte kalanlar (eğitmen seçimi, son çağrı,
bekleyen anlatımlar, sessizlik sayacı) yalnız o çalıştırmaya aittir; diskten geri yüklenmez.

Burada KURAL yoktur: nesne yalnız durumu tutar. Hangi durumda ne yapılacağına araçlar karar verir.
Dosya öğrencinin cihazında kalır; kayıt klasörüne, pakete ya da arşive girmez. Yalnız Python'un kendi kitaplığını kullanır.
"""
import os
import threading
import time

import depo_json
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
        self.kimlik = None        # ogrenci'nin çözülmüş kalıcı kimliği (çözülebildiyse)
        self.egitmenler = {}      # ders -> bu çalıştırmada egitmen_hazirla'nın seçtiği eğitmen
        self.aktif = {}           # {ogrenci, ders}: öğrenci ve ders verilen son araç çağrısı
        self.sessizlik_bas = None  # kesintisiz sessizliğin başladığı an (yoksa None)
        self._anlatilan = {}      # ders -> {hedef}: bu çalıştırmada anlatımı biten hedefler (öğrenci bilinmese de)
        self._bekleyen = {}       # komut no -> (ders, [hedef]): gönderilmiş, bitişi henüz görülmemiş anlatımlar
        self._bekletilen = {}     # bekletme jetonu -> (ders, [hedef]): sunucunun beklettiği, henüz numara almamış anlatımlar
        self.vaka_dersleri = set()  # vaka kartı açık dersler: vaka_oku ekler; hedefli tahta ya da egitmen_hazirla çıkarır (vaka soruları muaf)
        self._kilit = threading.RLock()  # araçlar ayrı iş parçacıklarında çalışır

    # ---- kim, hangi ders ----
    def ac(self, ogrenci=None, ders=None, kimlik=None):
        """Oturumun öğrencisini ve dersini işler (verilmeyen alan olduğu gibi kalır). kimlik: ogrenci'nin çözülmüş
        kalıcı kimliği; verilirse oturum diske de işlenir (yeni oturumsa başlangıç saati yazılır)."""
        with self._kilit:
            if ders:
                self.ders = ders
            if ogrenci:
                self.ogrenci = ogrenci
                self.kimlik = kimlik
            if ogrenci and kimlik and self.ders:
                self._yaz(kimlik, self.ders)

    def baslangic(self, kimlik, ders):
        """Süren oturumun başlangıç anı (time.time() değeri); süren oturum yoksa None."""
        d = self._oku(kimlik, ders) if kimlik and ders else None
        return d.get("baslangic_t") if d else None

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
        d = depo_json.oku(yol)
        try:
            if not isinstance(d, dict) or time.time() - float(d.get("son_etkinlik_t") or 0) > OMUR_SN:
                return None
        except (TypeError, ValueError):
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
        if self.egitmenler.get(ders):
            d["egitmen"] = self.egitmenler[ders]
        d["son_etkinlik_t"] = simdi
        try:
            depo_json.yaz(yol, d)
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
            self._bekletilen.clear()

    # ---- sunucunun beklettiği anlatımlar (öğrencinin sözü cevaplanana kadar) ----
    def bekletildi(self, jeton, ders, hedefler):
        """Sunucu anlatımı bekletti (numarası yok, jetonu var). anlatima_devam ile numara alınca izlenir."""
        with self._kilit:
            self._bekletilen[jeton] = (ders, list(hedefler or []))
            for eski in sorted(self._bekletilen)[:-EN_COK_BEKLEYEN]:
                del self._bekletilen[eski]

    def bekletilen_al(self, jeton):
        """Bekletilen anlatımın (ders, hedefler) kaydını kaldırıp döndürür; yoksa None."""
        with self._kilit:
            return self._bekletilen.pop(jeton, None)

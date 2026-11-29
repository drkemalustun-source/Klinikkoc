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
  - etkin süre              ornek / etkin_sure             (tahta bağlı ve mola verilmemişken geçen süre; aşağıda)
  - gösterilen şekiller     gorsel_bekliyor / gosterildi   (tahtada gösterimi BİTEN görseller)
  - yapılan hatırlatmalar   bitis_onerildi, hatirlatildi   (kural tablosu aynı şeyi iki kez söylemesin)
  - kayda işlenmeyen cevap  cevap_sayildi / kayit_islendi  (cevaplanan soru sayacı)
  - sessiz kip              sessize_al / sessiz_mi         (sınav ya da ölçme testi sürerken hatırlatma yapılmaz)

Diskte, öğrenci + ders başına küçük bir dosya:  <veri>/oturum/<öğrenci kimliği>/<ders>.json
  {surum, ogrenci, ders, egitmen, baslangic, baslangic_t, son_etkinlik_t, anlatilan: [hedef],
   etkin_sn, bitis_onerisi_t, gosterilen: [görsel], hatirlatilan: [görsel]}        (son dördü 4.1.3; yoksa boş sayılır)
Claude masaüstü yeniden açılırsa (araç süreci yeniden başlar) oturum kaldığı yerden sürer. Son etkinliğin üzerinden
OMUR_SN geçmişse oturum bitmiş sayılır ve yeni oturum boş başlar. Bellekte kalanlar (eğitmen seçimi, son çağrı,
bekleyen anlatımlar, sessizlik sayacı) yalnız o çalıştırmaya aittir; diskten geri yüklenmez.

Etkin süre nasıl ölçülür: araç süreci her araç çağrısının başında ve sonunda (ve hatırlatma kurallarına bakmadan
hemen önce) sunucuya tahtanın durumunu sorar ve ornek(etkin) çağırır. etkin = tahta sayfası bağlı VE mola verilmemiş.
Art arda iki örneğin İKİSİ DE etkinse aradaki süre etkin süreye eklenir; biri etkin değilse o aralık sayılmaz. Tek bir
aralıktan en çok ARALIK_SINIRI_SN sayılır (öğrenci mola düğmesine basmadan kalkıp gittiyse ve uzun süre araç
çağrılmadıysa süre şişmesin). Araç süreci yeniden başlarsa toplam diskten sürer; kapalı kaldığı süre sayılmaz.

Burada KURAL yoktur: nesne yalnız durumu tutar. Hangi durumda ne yapılacağına araçlar ve kural tablosu
(tools/kurallar.py; satırları tools/tahta-mcp.py'de) karar verir.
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
ARALIK_SINIRI_SN = 300  # iki örnek arasından etkin süreye en çok bu kadar eklenir
YAZMA_ARALIGI_SN = 15   # etkin süre diske en az bu kadar arttıkça yazılır (her araç çağrısında dosya yazılmasın)
SESSIZ_KIP_SN = 3600    # sınav / ölçme testi bitişi görülmese de sessiz kip en çok bu kadar sürer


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
        self.saat = time.time     # etkin süre ve hatırlatmalar için saat (testler değiştirir)
        self._bellek = {}         # (kimlik, ders) -> bu oturumun bellekteki durumu (bkz. _durum)
        self._bekleyen_gorsel = {}    # komut no -> (ders, [görsel]): gönderilmiş, gösterimi henüz bitmemiş görseller
        self._bekletilen_gorsel = {}  # bekletme jetonu -> (ders, [görsel])
        self._sessiz_t = None     # sınav ya da ölçme testi başladı (an); hatırlatmalar susar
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
            depo_json.yaz(yol, d, ozel=True)  # oturum durumu kişiseldir: yalnız sahibi okur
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
            self._bekleyen_gorsel.clear()
            self._bekletilen_gorsel.clear()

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

    # ---- oturumun bellekteki durumu (4.1.3) ----
    def _durum(self, kimlik, ders):
        """(kimlik, ders) oturumunun bellekteki durumu. Diskteki oturum yenilenmişse (süresi dolup yeniden açıldıysa)
        bellek de sıfırlanır. Öğrenci belirsizse (kimlik None) durum yalnız bellekte tutulur."""
        disk = self._oku(kimlik, ders) if kimlik and ders else None
        bas = disk.get("baslangic_t") if disk else None
        d = self._bellek.get((kimlik, ders))
        if d is None or d["bas"] != bas:
            disk = disk or {}
            try:
                sn = float(disk.get("etkin_sn") or 0)
            except (TypeError, ValueError):
                sn = 0.0
            d = {"bas": bas, "sn": sn, "yazilan": sn, "t": None, "etkin": False,
                 "bitis_t": disk.get("bitis_onerisi_t"),
                 "gosterilen": [str(x) for x in disk.get("gosterilen") or []],
                 "hatirlatilan": [str(x) for x in disk.get("hatirlatilan") or []],
                 "sayilan": set(), "kayitsiz": 0}
            self._bellek[(kimlik, ders)] = d
        return d

    def _sakla(self, kimlik, ders, **alanlar):
        if kimlik and ders:
            self._yaz(kimlik, ders, **alanlar)
            d = self._bellek.get((kimlik, ders))
            if d is not None:  # ilk yazış oturumu diskte açtıysa bellek onunla eşlensin (sıfırlanmasın)
                d["bas"] = (self._oku(kimlik, ders) or {}).get("baslangic_t")

    # ---- etkin süre ----
    def ornek(self, etkin, t=None):
        """Tahtanın şu anki durumu: etkin = sayfa bağlı ve mola yok. Önceki örnek de etkinse aradaki süre (en çok
        ARALIK_SINIRI_SN) etkin süreye eklenir. Oturum açık değilse (ders bilinmiyorsa) bir şey yapmaz."""
        with self._kilit:
            if not self.ders:
                return
            d = self._durum(self.kimlik, self.ders)
            t = self.saat() if t is None else t
            if d["t"] is not None and d["etkin"] and etkin:
                d["sn"] += min(max(0.0, t - d["t"]), ARALIK_SINIRI_SN)
            d["t"], d["etkin"] = t, bool(etkin)
            if d["sn"] - d["yazilan"] >= YAZMA_ARALIGI_SN:
                d["yazilan"] = d["sn"]
                self._sakla(self.kimlik, self.ders, etkin_sn=int(d["sn"]))

    def etkin_sure(self, kimlik=None, ders=None):
        """Oturumun etkin süresi (saniye). kimlik/ders verilmezse açık oturum."""
        with self._kilit:
            ders = ders or self.ders
            if not ders:
                return 0.0
            return self._durum(kimlik if kimlik is not None else self.kimlik, ders)["sn"]

    def su_an_etkin(self):
        """Son örnekte tahta bağlı ve mola yok muydu?"""
        with self._kilit:
            return bool(self.ders) and self._durum(self.kimlik, self.ders)["etkin"]

    # ---- bitiş önerisi (oturumda bir kez) ----
    def bitis_onerildi(self, kimlik, ders):
        with self._kilit:
            return bool(self._durum(kimlik, ders)["bitis_t"])

    def bitis_onerisi_isle(self, kimlik, ders):
        with self._kilit:
            d = self._durum(kimlik, ders)
            d["bitis_t"] = self.saat()
            d["yazilan"] = d["sn"]
            self._sakla(kimlik, ders, bitis_onerisi_t=d["bitis_t"], etkin_sn=int(d["sn"]))

    def bitis_onerisi_saati(self, kimlik, ders):
        """Bitiş önerisinin yapıldığı an (time.time() değeri) ya da None."""
        with self._kilit:
            return self._durum(kimlik, ders)["bitis_t"]

    # ---- gösterilen görseller ve yapılan şekil hatırlatmaları ----
    def _ekle(self, alan, kimlik, ders, ogeler):
        with self._kilit:
            d = self._durum(kimlik, ders)
            yeni = [str(x) for x in ogeler or [] if str(x) not in d[alan]]
            if yeni:
                d[alan] += list(dict.fromkeys(yeni))
                self._sakla(kimlik, ders, **{alan: list(d[alan])})

    def gosterildi(self, kimlik, ders, gorseller):
        self._ekle("gosterilen", kimlik, ders, gorseller)

    def gosterilenler(self, kimlik, ders):
        """Bu oturumda tahtada gösterimi biten görseller (ilk gösterim sırasıyla)."""
        with self._kilit:
            return list(self._durum(kimlik, ders)["gosterilen"])

    def hatirlatildi(self, kimlik, ders, gorseller):
        self._ekle("hatirlatilan", kimlik, ders, gorseller)

    def hatirlatilanlar(self, kimlik, ders):
        with self._kilit:
            return list(self._durum(kimlik, ders)["hatirlatilan"])

    def gorsel_bekliyor(self, no, ders, gorseller):
        """no'lu komut gönderildi ve şu görselleri gösteriyor; bitince gösterilmiş sayılırlar."""
        with self._kilit:
            self._bekleyen_gorsel.pop(no, None)
            if gorseller:
                self._bekleyen_gorsel[no] = (ders, list(gorseller))
                for eski in sorted(self._bekleyen_gorsel)[:-EN_COK_BEKLEYEN]:
                    del self._bekleyen_gorsel[eski]

    def gorsel_al(self, no):
        with self._kilit:
            return self._bekleyen_gorsel.pop(no, None)

    def bekleyen_gorsel_nolari(self):
        with self._kilit:
            return sorted(self._bekleyen_gorsel)

    def gorsel_bekletildi(self, jeton, ders, gorseller):
        with self._kilit:
            if gorseller:
                self._bekletilen_gorsel[jeton] = (ders, list(gorseller))
                for eski in sorted(self._bekletilen_gorsel)[:-EN_COK_BEKLEYEN]:
                    del self._bekletilen_gorsel[eski]

    def bekletilen_gorsel_al(self, jeton):
        with self._kilit:
            return self._bekletilen_gorsel.pop(jeton, None)

    # ---- kayda işlenmeyen cevaplar ----
    def cevap_sayildi(self, kimlik, ders, no, say=True):
        """no'lu soru cevaplandı. Aynı numara bir kez sayılır; say=False ise yalnız görüldü diye işaretlenir (sayaca
        girmeyen sorular: ölçme testi, sınav). Döner: kayda işlenmemiş cevap sayısı."""
        with self._kilit:
            d = self._durum(kimlik, ders)
            if no not in d["sayilan"]:
                d["sayilan"].add(no)
                if say:
                    d["kayitsiz"] += 1
            return d["kayitsiz"]

    def kayitsiz_cevap(self, kimlik, ders):
        with self._kilit:
            return self._durum(kimlik, ders)["kayitsiz"]

    def kayit_islendi(self, kimlik, ders):
        """Cevaplar kayda işlendi (ya da hatırlatma yapıldı): sayaç sıfırlanır."""
        with self._kilit:
            self._durum(kimlik, ders)["kayitsiz"] = 0

    # ---- sessiz kip: sınav ya da ölçme testi sürerken hatırlatma yapılmaz ----
    def sessize_al(self, acik=True):
        with self._kilit:
            self._sessiz_t = self.saat() if acik else None

    def sessiz_mi(self):
        with self._kilit:
            return self._sessiz_t is not None and self.saat() - self._sessiz_t < SESSIZ_KIP_SN

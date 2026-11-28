"""JSON dosyaları için tek okuyucu ve tek yazar.

  oku(yol, varsayilan)   dosya yoksa ya da bozuksa varsayılanı verir (hata vermez)
  oku_kati(yol)          dosya yoksa ya da bozuksa hata verir (OSError / ValueError)
  yaz(yol, veri)         atomik: önce aynı klasörde geçici dosyaya yazılır, diske işlenir, sonra yerine konur;
                         yarıda kesilen yazma eski dosyayı bozmaz
  guncelle(yol, islev)   oku–değiştir–yaz, kilit altında: iki süreç (yerel sunucu ve Claude'un araç süreci) aynı
                         dosyayı aynı anda değiştirirse birinin yazdığı kaybolmaz
  kilit(yol)             aynı korumayı birden çok adımlı işlemler için verir (with depo_json.kilit(yol): ...)

Kilit, dosyanın yanındaki <ad>.kilit dosyasıdır (Windows ve Mac'te aynı çalışır). Bekleme sınırlıdır: kilit
alınamazsa (ör. çöken bir süreçten kalmışsa) işlem yine yapılır; kilit yüzünden hiçbir araç çağrısı başarısız olmaz.
Yalnız Python'un kendi kitaplığını kullanır ve projenin başka hiçbir modülüne bağlı değildir.
"""
import json
import os
import tempfile
import threading
import time

KILIT_EKI = ".kilit"
KILIT_BEKLEME_SN = 5.0   # kilit için en çok bu kadar beklenir; sonra kilit devralınır
KILIT_BAYAT_SN = 30.0    # bundan eski kilit dosyası çökmüş bir süreçten kalmıştır


def oku(yol, varsayilan=None):
    try:
        with open(yol, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return varsayilan


def oku_kati(yol):
    with open(yol, encoding="utf-8") as f:
        return json.load(f)


def yerine_koy(kaynak, hedef):
    for deneme in range(10):  # Windows'ta virüs tarayıcı dosyayı kısa süre tutabilir
        try:
            os.replace(kaynak, hedef)
            return
        except PermissionError:
            if deneme == 9:
                raise
            time.sleep(0.1 * (deneme + 1))


def yaz(yol, veri, girinti=1):
    klasor = os.path.dirname(yol) or "."
    os.makedirs(klasor, exist_ok=True)
    fd, gecici = tempfile.mkstemp(prefix="." + os.path.basename(yol) + ".", suffix=".tmp", dir=klasor)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(veri, f, ensure_ascii=False, indent=girinti)
            f.flush()
            os.fsync(f.fileno())
        yerine_koy(gecici, yol)
    except BaseException:
        try:
            os.remove(gecici)
        except OSError:
            pass
        raise
    return yol


_TUTULAN = threading.local()  # bu iş parçacığının tuttuğu kilitler: iç içe kullanım kendini beklemesin


class kilit:
    """with depo_json.kilit(yol): ...  Dosya başına tek yazar. İç içe (aynı iş parçacığında) kullanılabilir."""

    def __init__(self, yol, bekleme_sn=KILIT_BEKLEME_SN, bayat_sn=KILIT_BAYAT_SN):
        self.yol = os.path.abspath(yol) + KILIT_EKI
        self.bekleme_sn = bekleme_sn
        self.bayat_sn = bayat_sn
        self.benim = False

    def _al(self):
        try:
            os.close(os.open(self.yol, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return True
        except FileExistsError:
            return False
        except PermissionError:
            # Windows: az önce silinen kilit dosyası bir an "silinmeyi bekliyor" durumunda kalır ve yeniden
            # oluşturulamaz. Bu "kilit dolu" demektir; kilitsiz sürmek iki yazarı aynı anda çalıştırırdı.
            if os.path.isdir(os.path.dirname(self.yol)):
                return False
            raise

    def __enter__(self):
        tutulan = _TUTULAN.__dict__.setdefault("sayac", {})
        if tutulan.get(self.yol):
            tutulan[self.yol] += 1
            return self
        bitis = time.time() + self.bekleme_sn
        devraldi = False
        try:
            while True:
                if self._al():
                    self.benim = True
                    tutulan[self.yol] = 1
                    break
                try:
                    yas = time.time() - os.path.getmtime(self.yol)
                except OSError:
                    yas = 0  # kilit o arada bırakıldı: yeniden dene
                if yas > self.bayat_sn or time.time() >= bitis:
                    if devraldi:
                        break  # devralınan kilit de alınamadı: kilitsiz sürer
                    devraldi = True
                    try:
                        os.remove(self.yol)  # çökmüş ya da çok uzun süren işlemin kilidi devralınır
                    except FileNotFoundError:
                        pass
                    bitis = time.time() + self.bekleme_sn
                    continue
                time.sleep(0.03)
        except OSError:
            pass  # klasör yok ya da yazılamıyor: kilitsiz sürer (asıl işlem kendi hatasını verir)
        return self

    def __exit__(self, *_):
        tutulan = _TUTULAN.__dict__.setdefault("sayac", {})
        if tutulan.get(self.yol, 0) > 1:
            tutulan[self.yol] -= 1
            return False
        if self.benim:
            tutulan.pop(self.yol, None)
            try:
                os.remove(self.yol)
            except OSError:
                pass
        return False


def _oku_guncellemek_icin(yol, varsayilan):
    """Dosya yoksa ya da bozuksa varsayılan. Var ama o an açılamıyorsa (Windows'ta virüs tarayıcı ya da yedekleme
    dosyayı kısa süre tutabilir) birkaç kez dener, olmazsa hata verir: varsayılanı yazıp dosyanın içeriğini
    silmektense işlemin başarısız olması yeğdir."""
    for deneme in range(10):
        try:
            return oku_kati(yol)
        except FileNotFoundError:
            return varsayilan
        except ValueError:
            return varsayilan
        except PermissionError:
            if deneme == 9:
                raise
            time.sleep(0.1 * (deneme + 1))


def guncelle(yol, islev, varsayilan=None, girinti=1):
    """Dosyayı kilit altında okur, islev(veri) ile değiştirir ve yazar. islev yeni veriyi döndürür (None dönerse
    verdiğimiz nesnenin yerinde değiştirildiği kabul edilir). Yazılan veriyi döndürür."""
    with kilit(yol):
        veri = _oku_guncellemek_icin(yol, varsayilan)
        yeni = islev(veri)
        if yeni is None:
            yeni = veri
        yaz(yol, yeni, girinti)
        return yeni

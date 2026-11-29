"""JSON dosyaları için tek okuyucu ve tek yazar.

  oku(yol, varsayilan)   dosya yoksa ya da bozuksa varsayılanı verir (hata vermez)
  oku_kati(yol)          dosya yoksa ya da bozuksa hata verir (OSError / ValueError)
  yaz(yol, veri)         atomik: önce aynı klasörde geçici dosyaya yazılır, diske işlenir, sonra yerine konur;
                         yarıda kesilen yazma eski dosyayı bozmaz. ozel=True: yalnız sahibi okur (kişisel veri)
  guncelle(yol, islev)   oku–değiştir–yaz, kilit altında: iki süreç (yerel sunucu ve Claude'un araç süreci) aynı
                         dosyayı aynı anda değiştirirse birinin yazdığı kaybolmaz
  kilit(yol)             aynı korumayı birden çok adımlı işlemler için verir (with depo_json.kilit(yol): ...)

Kilit, dosyanın yanındaki <ad>.kilit dosyasıdır (Windows ve Mac'te aynı çalışır). Canlı bir yazarın kilidi
devralınmaz; yalnız bayat kilit (çöken bir süreçten kalmış) devralınır. Bekleme sınırlıdır ve kilit yüzünden hiçbir
araç çağrısı başarısız olmaz. Kilit altında yalnız kısa iş yapılır; uzun süren kopyalama ve dönüştürme dışarıda kalır.
Yalnız Python'un kendi kitaplığını kullanır ve projenin başka hiçbir modülüne bağlı değildir.
"""
import json
import os
import tempfile
import threading
import time
import uuid

KILIT_EKI = ".kilit"
KILIT_BAYAT_SN = 60.0    # bundan eski kilit dosyası çökmüş bir süreçten kalmıştır: yalnız böyle kilit devralınır
KILIT_BEKLEME_SN = 5.0   # kilit dosyası hiç oluşturulamıyorsa (ör. yazılamayan klasör) en çok bu kadar beklenir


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


# Yeni dosyanın olağan izni (sürecin umask'ına göre; çoğu bilgisayarda 0644). İçe aktarmada bir kez okunur.
_UMASK = os.umask(0)
os.umask(_UMASK)


def yaz(yol, veri, girinti=1, ozel=False):
    """ozel=True: dosyayı yalnız sahibi okuyabilir (Mac ve Linux'ta 0600). Yalnız kişisel veride kullanılır: öğrenci
    kayıtları, oturum durumu, tekrar kartları, değerlendirme taslağı. Öteki dosyalar (ders ve taslak dosyaları,
    ayarlar, makale durumu) olağan izinle yazılır: elle yazılmış bir dosyanın izniyle aynı, böylece dersi kopyalayan,
    yedekleyen ya da ortak kullanan başka bir kullanıcı ya da araç dosyayı okuyabilir."""
    klasor = os.path.dirname(yol) or "."
    os.makedirs(klasor, exist_ok=True)
    fd, gecici = tempfile.mkstemp(prefix="." + os.path.basename(yol) + ".", suffix=".tmp", dir=klasor)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(veri, f, ensure_ascii=False, indent=girinti)
            f.flush()
            os.fsync(f.fileno())
        if not ozel and os.name != "nt":  # mkstemp dosyayı 0600 açar; Windows'ta izin biti yoktur
            os.chmod(gecici, 0o666 & ~_UMASK)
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
    """with depo_json.kilit(yol): ...  Dosya başına tek yazar. İç içe (aynı iş parçacığında) kullanılabilir.

    Kilit dosyasına sahibinin jetonu yazılır. Kurallar:
      - Canlı bir yazarın kilidi devralınmaz: bekleyen, kilit bırakılana kadar bekler. Yalnız BAYAT kilit (dosyası
        bayat_sn saniyedir değişmemiş: sahibi çökmüş) devralınır. Bu yüzden kilit altında yalnız kısa iş yapılır
        (oku, değiştir, yaz); dosya kopyalama, dönüştürme gibi uzun işler kilidin dışında yapılmalıdır.
      - Çıkarken yalnız kendi kilidimizi sileriz (jeton bizimse): bayat sayılıp devralınmış bir kilidin eski sahibi,
        yeni sahibin kilidini kaldırmaz.
      - Kilit dosyası hiç oluşturulamıyorsa (klasör yazılamıyor) bekleme_sn sonra kilitsiz sürülür; asıl işlem kendi
        hatasını verir. Kilit yüzünden hiçbir işlem başarısız olmaz."""

    def __init__(self, yol, bekleme_sn=None, bayat_sn=None):
        self.yol = os.path.abspath(yol) + KILIT_EKI
        self.bekleme_sn = KILIT_BEKLEME_SN if bekleme_sn is None else bekleme_sn
        self.bayat_sn = KILIT_BAYAT_SN if bayat_sn is None else bayat_sn
        self.jeton = "%d-%s" % (os.getpid(), uuid.uuid4().hex)
        self.benim = False

    def _al(self):
        try:
            fd = os.open(self.yol, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        except PermissionError:
            # Windows: az önce silinen kilit dosyası bir an "silinmeyi bekliyor" durumunda kalır ve yeniden
            # oluşturulamaz. Bu "kilit dolu" demektir; kilitsiz sürmek iki yazarı aynı anda çalıştırırdı.
            if os.path.isdir(os.path.dirname(self.yol)):
                return False
            raise
        try:
            os.write(fd, self.jeton.encode("ascii"))
        finally:
            os.close(fd)
        return True

    def _sahibi(self):
        """Kilit dosyasındaki jeton; dosya yoksa ya da okunamıyorsa None."""
        try:
            with open(self.yol, encoding="ascii", errors="replace") as f:
                return f.read(200)
        except OSError:
            return None

    def _bayat_mi(self):
        """(kilit dosyası görülebiliyor mu, bayat mı)."""
        try:
            return True, time.time() - os.path.getmtime(self.yol) > self.bayat_sn
        except OSError:
            return False, False

    def __enter__(self):
        tutulan = _TUTULAN.__dict__.setdefault("sayac", {})
        if tutulan.get(self.yol):
            tutulan[self.yol] += 1
            return self
        bas = time.time()
        gorunmuyor = None  # kilit dosyası ne oluşturulabiliyor ne görülebiliyor: ne zamandan beri
        try:
            while True:
                if self._al():
                    self.benim = True
                    tutulan[self.yol] = 1
                    break
                simdi = time.time()
                var, bayat = self._bayat_mi()
                if not var:
                    # Kilit o arada bırakıldı (yeniden denenir) ya da klasöre yazılamıyor (süre dolunca kilitsiz sürer).
                    gorunmuyor = gorunmuyor or simdi
                    if simdi - gorunmuyor >= self.bekleme_sn:
                        break
                else:
                    gorunmuyor = None
                    if bayat:
                        eski = self._sahibi()
                        # Yeniden bak: o arada başka bir bekleyen devralıp taze bir kilit koymuş olabilir.
                        if self._bayat_mi()[1] and eski == self._sahibi():
                            try:
                                os.remove(self.yol)  # çökmüş sürecin kilidi devralınır
                                continue
                            except OSError:
                                pass
                    elif simdi - bas > self.bayat_sn + self.bekleme_sn:
                        # Bayatlamayan ama bırakılmayan kilit (ör. ağ sürücüsünde saati ileri dosya): sonsuza dek
                        # beklenmez; kilide dokunmadan, kilitsiz sürülür.
                        break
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
            self.benim = False
            self._birak()
        return False

    def _birak(self):
        """Kendi kilidimizi siler. Kilit bayat sayılıp devralındıysa yeni sahibinin kilidine dokunulmaz. Windows'ta
        virüs tarayıcı dosyayı kısa süre tutabilir: okunamayan ya da silinemeyen kilit birkaç kez yeniden denenir
        (bırakılamayan kilit, bayatlayana kadar öteki yazarları bekletirdi)."""
        for deneme in range(10):
            sahip = self._sahibi()
            if sahip == self.jeton:
                try:
                    os.remove(self.yol)
                    return
                except FileNotFoundError:
                    return
                except OSError:
                    pass
            elif sahip is not None or not os.path.lexists(self.yol):
                return  # başkasının kilidi ya da kilit yok
            time.sleep(0.05 * (deneme + 1))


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


def guncelle(yol, islev, varsayilan=None, girinti=1, ozel=False):
    """Dosyayı kilit altında okur, islev(veri) ile değiştirir ve yazar. islev yeni veriyi döndürür (None dönerse
    verdiğimiz nesnenin yerinde değiştirildiği kabul edilir). Yazılan veriyi döndürür."""
    with kilit(yol):
        veri = _oku_guncellemek_icin(yol, varsayilan)
        yeni = islev(veri)
        if yeni is None:
            yeni = veri
        yaz(yol, yeni, girinti, ozel)
        return yeni

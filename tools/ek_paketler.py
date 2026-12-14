"""Programın ek Python paketleri için kalıcı klasör: PDF okuyucu, Piper sesi, anlam araması.

Neden ayrı klasör (Kemal'in 1 Aralık 2026 raporu): KUR bilgisayarda uygun Python bulamazsa KlinikKoç'un kendi
Python'unu (uv) indirir. uv'nin Python'unda "EXTERNALLY-MANAGED" işareti vardır (PEP 668); pip oraya paket kurmayı
"externally-managed-environment" diye reddeder. Mac'te Homebrew Python'u da böyledir. KUR bu hatayı görmeden
bitiyor; PDF'ler "PDF okuyucu kurulu değil" diye eklenemiyor, Piper ve anlam araması da kurulmuyordu.

pip --target bu denetime takılmaz (Duyu da böyle kurulur, bkz. sunucu.py kur_duyu). Paketler kalıcı veri klasörüne
gider: program güncellemesinde silinmez, kullanıcının Python'una dokunulmaz. Klasör Python sürümüne göre ayrıdır
(derlenmiş paketler sürüme bağlıdır). Bilgisayardaki Python'da paket zaten kuruluysa (eski kurulumlar) o kullanılır,
hiçbir şey indirilmez.

var() her çağrıda klasörü yola ekler ve bulamazsa önbelleği yeniler: açık sunucu ya da tahta aracı, paket kendisi
açıldıktan sonra kurulduysa yeniden başlatılmadan görür.

Açık süreçler bozulmasın diye: klasör yolun SONUNA eklenir (bilgisayarda ya da Duyu klasöründe olan paket bugünkü
gibi oradan gelir; buradaki yalnız eksiği tamamlar). pip --upgrade'siz çağrılır: klasörde zaten olan paket (ör. başka
bir sürecin yüklediği numpy; Windows'ta yüklü dosya değiştirilemez) yerinde kalır, yalnız eksikler eklenir. Aynı
anda iki süreç kurmaya kalkarsa klasördeki kilit dosyası (.kuruluyor) onları sıraya koyar.

Kendiliğinden kurulum (bozuk kalmış ya da tek tuşla güncellenmiş kurulumlar KUR'u yeniden çalıştırmadan iyileşsin):
sunucu açılışta eksikleri arka planda kurar (arka_planda), PDF eklenirken okuyucu yoksa önce kurmayı dener
(gerekirse_kur). Başarısız deneme bir süre yinelenmez (internet yokken her istekte beklemesin). Testlerde
KLINIK_KOC_PAKET_KURMA ortam değişkeni kendiliğinden kurulumu kapatır.
Yalnız Python'un kendi kitaplığını kullanır.
"""
import contextlib
import importlib
import importlib.util
import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import veri_yeri  # noqa: E402

# (pip adı, içe aktarma adı)
PDF_PAKETLERI = (("pypdf", "pypdf"), ("pypdfium2", "pypdfium2"))
PIPER_PAKETLERI = (("piper-tts", "piper"), ("soundfile", "soundfile"), ("numpy", "numpy"))
ANLAM_PAKETLERI = (("onnxruntime", "onnxruntime"), ("tokenizers", "tokenizers"), ("numpy", "numpy"))
YENIDEN_DENEME_SN = 600
KILIT_BEKLE_SN = 900   # başka süreç kuruyorsa en çok bu kadar beklenir
KILIT_BAYAT_SN = 3600  # bundan eski kilit dosyası (çökmüş süreç) yok sayılır

_KILIT = threading.Lock()
_BASARISIZ = {}  # pip adı → son başarısız deneme zamanı


def _ascii_mi(yol):
    try:
        yol.encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


def taban():
    """Paket klasörünün tabanı: kalıcı veri klasörü. Windows'ta o yol Türkçe harfliyse (kullanıcı adı "Gülşen" gibi)
    C:\\ProgramData\\KlinikKoc: Piper'ın konuşma motoru (espeak-ng) ve bazı derlenmiş paketler Türkçe harfli yoldan
    kendi dosyalarını açamıyor (2 Aralık 2026, CI'da görüldü)."""
    k = veri_yeri.veri_kok()
    if os.name == "nt" and not _ascii_mi(k):
        pd = os.environ.get("PROGRAMDATA") or "C:\\ProgramData"
        if _ascii_mi(pd):
            return os.path.join(pd, "KlinikKoc")
    return k


def klasor():
    return os.path.join(taban(), "python-paketleri", "py%d%d" % sys.version_info[:2])


def yolu_ekle():
    k = klasor()
    if os.path.isdir(k) and k not in sys.path:
        sys.path.append(k)


def var(ad):
    """Modül bu Python'dan içe aktarılabilir mi (bilgisayardaki Python'da ya da programın kendi klasöründe)?"""
    yolu_ekle()
    try:
        if importlib.util.find_spec(ad) is not None:
            return True
    except (ImportError, ValueError):
        pass
    importlib.invalidate_caches()  # paket bu süreç açıldıktan sonra kurulmuş olabilir
    yolu_ekle()
    try:
        return importlib.util.find_spec(ad) is not None
    except (ImportError, ValueError):
        return False


def eksikler(paketler):
    return [p for p, modul in paketler if not var(modul)]


def gunluk_yolu():
    return os.path.join(veri_yeri.veri_kok(), "paket-kurulumu.log")


@contextlib.contextmanager
def _surec_kilidi():
    """Süreçler arası kilit: klasörün yanındaki .kuruluyor dosyası. Beklemede süre dolarsa kilitsiz sürer."""
    yol = os.path.join(os.path.dirname(klasor()), ".kuruluyor")
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    bas, aldik = time.time(), False
    while True:
        try:
            fd = os.open(yol, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode("ascii"))
            os.close(fd)
            aldik = True
            break
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(yol) > KILIT_BAYAT_SN:
                    os.remove(yol)
                    continue
            except OSError:
                pass
            if time.time() - bas > KILIT_BEKLE_SN:
                break
            time.sleep(1)
        except OSError:
            break
    try:
        yield
    finally:
        if aldik:
            try:
                os.remove(yol)
            except OSError:
                pass


def _pip(adlar, k, gunluk=None):
    komut = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--target", k] + list(adlar)
    if not gunluk:
        return subprocess.call(komut, stdin=subprocess.DEVNULL)
    with open(gunluk, "a", encoding="utf-8") as f:
        return subprocess.call(komut, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT)


def kur(paketler, yaz=print, gunluk=None):
    """Eksik paketleri programın klasörüne kurar. Önce hepsi birlikte; olmazsa tek tek (biri kurulamazsa öteki
    yine kurulsun). Döner: kurulamayanların pip adları (boşsa hepsi hazır)."""
    with _KILIT, _surec_kilidi():
        adlar = {p: m for p, m in paketler}
        istek = [p for p, m in paketler if not var(m)]  # kilidi beklerken başka süreç kurmuş olabilir
        if not istek:
            return []
        k = klasor()
        os.makedirs(k, exist_ok=True)
        yaz("Kuruluyor: %s\nYer (güncellemede silinmez): %s" % (", ".join(istek), k))
        if _pip(istek, k, gunluk) != 0 and len(istek) > 1:
            for p in istek:
                _pip([p], k, gunluk)
        kalan = [p for p in istek if not var(adlar[p])]
        simdi = time.time()
        for p in istek:
            if p in kalan:
                _BASARISIZ[p] = simdi
            else:
                _BASARISIZ.pop(p, None)
        return kalan


def _kendiliginden_kapali():
    return bool(os.environ.get("KLINIK_KOC_PAKET_KURMA"))


def gerekirse_kur(paketler, yaz=None):
    """Eksik varsa kurmayı dener (az önce başarısız olduysa denemez). Döner: hepsi hazır mı."""
    eksik = eksikler(paketler)
    if not eksik:
        return True
    if _kendiliginden_kapali():
        return False
    if any(time.time() - _BASARISIZ.get(p, 0) < YENIDEN_DENEME_SN for p in eksik):
        return False
    return not kur(paketler, yaz=yaz or _gunluge_yaz, gunluk=gunluk_yolu())


def _gunluge_yaz(metin):
    try:
        yol = gunluk_yolu()
        os.makedirs(os.path.dirname(yol), exist_ok=True)
        with open(yol, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), metin))
    except OSError:
        pass


def arka_planda(*gruplar):
    """Eksik varsa arka planda, sırayla kurar: gruplar (paketler, sonra) çiftleridir; bir grup kurulunca sonra()
    çağrılır (None olabilir). Sunucu açılışında kullanılır; önce gelen grup (PDF okuyucu) önce hazır olur."""
    gruplar = [g for g in gruplar if eksikler(g[0])]
    if _kendiliginden_kapali() or not gruplar:
        return None

    def is_():
        for paketler, sonra in gruplar:
            try:
                if gerekirse_kur(paketler) and sonra:
                    sonra()
            except Exception as e:  # arka plan işi sunucuyu düşürmesin
                _gunluge_yaz("hata: %s" % e)

    t = threading.Thread(target=is_, daemon=True, name="paket-kurulumu")
    t.start()
    return t

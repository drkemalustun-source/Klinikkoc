"""Test yalıtımı: her test modülü İLK iş olarak bunu içe aktarır (import yalitim).

Testler geliştiricinin gerçek verisine, internete ve depo klasörüne iz bırakmasın diye:
  - Veri klasörü (KLINIK_KOC_VERI), makale klasörü ve İndirilenler geçici bir klasöre alınır; KLINIK_KOC_KAYIT
    kaldırılır, ortak klasör kapatılır. Dışarıdan gelen öteki KLINIK_KOC_* değişkenleri de temizlenir.
  - Bu süreçte yerel olmayan adrese bağlantı açılamaz. Alt süreçler (tahta-mcp.py vb.) için vekil sunucu
    değişkenleri kapalı bir yerel kapıya çevrilir; internete çıkmaya çalışan istek hemen "bağlanamadı" alır.
  - Çıkışta geçici klasör silinir; testlerin depo klasöründe oluşturduğu dosyalar (lessons/kendi-makalelerim,
    yarım kalmış ders kurulumları, guncelle*.json) testten önce yoksa kaldırılır.
Yalnız Python'un kendi kitaplığını kullanır.
"""
import atexit
import os
import shutil
import socket
import tempfile

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GECICI = tempfile.mkdtemp(prefix="klinikkoc-test-")
# Klasör adı "KlinikKoc": varsayılan veri klasörünün adını sınayan testler ortam değişkeniyle de geçsin.
VERI = os.path.join(GECICI, "KlinikKoc")
os.makedirs(VERI)

# ---------- Ortam ----------
for _ad in [a for a in os.environ if a.startswith("KLINIK_KOC_")]:
    del os.environ[_ad]
os.environ["KLINIK_KOC_VERI"] = VERI
os.environ["KLINIK_KOC_MAKALE"] = os.path.join(GECICI, "makaleler")
os.environ["KLINIK_KOC_INDIRILENLER"] = os.path.join(GECICI, "indirilenler")
os.environ["KLINIK_KOC_ORTAK"] = ""  # boş: ortak (bulut) klasör kullanılmaz
os.environ["KLINIK_KOC_ANLAM_KURMA"] = "1"  # anlam araması arka planda kurulmaya kalkmasın
os.environ["KLINIK_KOC_PAKET_KURMA"] = "1"  # eksik paketler (PDF okuyucu, Piper) kendiliğinden kurulmaya kalkmasın

# ---------- Ağ ----------
# Bağlı ama dinlemeyen bir yerel kapı: buraya bağlanan hemen reddedilir; kapı süreç boyunca başkasına verilmez.
_kapali = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
_kapali.bind(("127.0.0.1", 0))
KAPALI_KAPI = _kapali.getsockname()[1]
for _ad in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
    for _a in (_ad, _ad.lower()):
        os.environ[_a] = "http://127.0.0.1:%d" % KAPALI_KAPI
for _a in ("NO_PROXY", "no_proxy"):
    os.environ[_a] = "127.0.0.1,localhost,::1"

ENGELLENEN = []  # bu süreçte denenen yerel olmayan bağlantılar (hata ayıklamak için)


def _yerel_mi(adres):
    if not isinstance(adres, tuple) or not adres:
        return True  # AF_UNIX vb.
    ev = str(adres[0])
    return ev in ("", "localhost", "::1") or ev.startswith("127.")


_gercek_connect = socket.socket.connect
_gercek_connect_ex = socket.socket.connect_ex
_gercek_getaddrinfo = socket.getaddrinfo


def _connect(self, adres):
    if not _yerel_mi(adres):
        ENGELLENEN.append(adres)
        raise ConnectionRefusedError("Test yalıtımı: ağ kapalı (%r)" % (adres,))
    return _gercek_connect(self, adres)


def _connect_ex(self, adres):
    if not _yerel_mi(adres):
        ENGELLENEN.append(adres)
        raise ConnectionRefusedError("Test yalıtımı: ağ kapalı (%r)" % (adres,))
    return _gercek_connect_ex(self, adres)


def _getaddrinfo(ev, *a, **k):
    if ev is not None and not _yerel_mi((ev.decode() if isinstance(ev, bytes) else ev,)):
        ENGELLENEN.append((ev,))
        raise socket.gaierror("Test yalıtımı: ağ kapalı (%r)" % (ev,))
    return _gercek_getaddrinfo(ev, *a, **k)


socket.socket.connect = _connect
socket.socket.connect_ex = _connect_ex
socket.getaddrinfo = _getaddrinfo

# ---------- Depo klasöründe iz bırakmama ----------
_LESSONS = os.path.join(KOK, "lessons")


def _depo_izleri():
    """Testlerin depo klasöründe oluşturabildiği, depoya girmeyen dosya ve klasörler."""
    out = [os.path.join(KOK, ad) for ad in ("guncelle.json", "guncelleme.json")]
    out.append(os.path.join(_LESSONS, "kendi-makalelerim"))
    try:
        out += [os.path.join(_LESSONS, ad) for ad in os.listdir(_LESSONS)
                if ad.startswith(".kur-") or ad.endswith(".eski")]
    except OSError:
        pass
    return out


_ONCEDEN_VAR = {y for y in _depo_izleri() if os.path.lexists(y)}


def _temizle():
    for yol in _depo_izleri():
        if yol in _ONCEDEN_VAR or not os.path.lexists(yol):
            continue
        if os.path.isdir(yol) and not os.path.islink(yol):
            shutil.rmtree(yol, ignore_errors=True)
        else:
            try:
                os.remove(yol)
            except OSError:
                pass
    shutil.rmtree(GECICI, ignore_errors=True)
    _kapali.close()


atexit.register(_temizle)

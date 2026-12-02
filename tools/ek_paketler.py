"""Programın ek Python paketleri için kalıcı klasör: PDF okuyucu (pypdf) ve şekil çizici (pypdfium2).

Neden ayrı klasör (Kemal'in 1 Aralık 2026 raporu): KUR bilgisayarda uygun Python bulamazsa KlinikKoç'un kendi
Python'unu (uv) indirir. uv'nin Python'unda "EXTERNALLY-MANAGED" işareti vardır (PEP 668); pip oraya paket kurmayı
"externally-managed-environment" diye reddeder. Mac'te Homebrew Python'u da böyledir. KUR bu hatayı görmeden
bitiyor, PDF'ler sonra "PDF okuyucu kurulu değil" diye eklenemiyordu.

pip --target bu denetime takılmaz (Duyu da böyle kurulur, bkz. sunucu.py kur_duyu). Paketler kalıcı veri klasörüne
gider: program güncellemesinde silinmez, kullanıcının Python'una dokunulmaz. Klasör Python sürümüne göre ayrıdır
(pypdfium2 derlenmiş kitaplık taşır). Bilgisayardaki Python'da paket zaten kuruluysa (eski kurulumlar) o kullanılır,
hiçbir şey indirilmez.

var() her çağrıda klasörü yola ekler ve bulamazsa önbelleği yeniler: açık sunucu ya da tahta aracı, paket kendisi
açıldıktan sonra kurulduysa yeniden başlatılmadan görür.
Yalnız Python'un kendi kitaplığını kullanır.
"""
import importlib
import importlib.util
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import veri_yeri  # noqa: E402

PDF_PAKETLERI = ("pypdf", "pypdfium2")


def klasor():
    return os.path.join(veri_yeri.veri_kok(), "python-paketleri", "py%d%d" % sys.version_info[:2])


def yolu_ekle():
    k = klasor()
    if os.path.isdir(k) and k not in sys.path:
        sys.path.insert(0, k)


def var(ad):
    """Paket bu Python'dan içe aktarılabilir mi (bilgisayardaki Python'da ya da programın kendi klasöründe)?"""
    yolu_ekle()
    if importlib.util.find_spec(ad) is not None:
        return True
    importlib.invalidate_caches()  # paket bu süreç açıldıktan sonra kurulmuş olabilir
    yolu_ekle()
    return importlib.util.find_spec(ad) is not None


def kur(paketler, yaz=print):
    """Eksik paketleri programın klasörüne kurar; her paket ayrı (biri kurulamazsa öteki yine kurulur).
    Döner: kurulamayanların listesi (boşsa hepsi hazır)."""
    eksik = [p for p in paketler if not var(p)]
    if not eksik:
        return []
    k = klasor()
    os.makedirs(k, exist_ok=True)
    yaz("Kuruluyor: %s\nYer (güncellemede silinmez): %s" % (", ".join(eksik), k))
    kalan = []
    for p in eksik:
        kod = subprocess.call([sys.executable, "-m", "pip", "install", "--upgrade", "--disable-pip-version-check",
                               "--target", k, p])
        if kod != 0 or not var(p):
            kalan.append(p)
    return kalan

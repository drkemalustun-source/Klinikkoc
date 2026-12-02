"""Tek dosya programında pip'in yerine uv: KlinikKoç'un sonradan kurduğu paketler (ses, anlam araması, Duyu, PDF).

KlinikKoç'un kodu paketleri "[sys.executable, -m, pip, install, …]" ile kurar; donmuş programda pip yoktur. Program
Python yerine geçerken (kurulum/klinikkoc.py) bu istekleri buraya yönlendirir:

  -m pip install [--upgrade] [--target DİZİN] paket…
      → uv pip install --python <uv'nin Python 3.12'si> --target <DİZİN ya da KlinikKoç\\.paketler> paket…
      Program da aynı CPython 3.12 olduğundan paketler onda çalışır; .paketler programın arama yoluna eklenir.
  -m venv … / -m ensurepip …  (Pocket doğal sesinin ayrı ortamı)
      → uv'nin Python 3.12'si ile çalıştırılır (gerçek Python).

uv ve Python ilk gerektiğinde, bir kez, KlinikKoç klasörüne iner (KUR betikleriyle aynı yerler):
  KlinikKoc\\.uv\\uv(.exe)  (~20 MB)     KlinikKoc\\.python\\cpython-3.12…\\  (~70 MB)
Paketlerin yeri: KlinikKoc\\.paketler\\ (Duyu kendi yerine: %APPDATA%\\KlinikKoc\\duyu\\paketler\\).
Modeller yine KlinikKoç'un kendi yerlerine iner (tools\\.sesler, .modeller, .ses-ortami).

paketleri_kur(): KUR betiğinin ses ve dil adımlarını sırayla çalıştırır (pencere menüsünden ve ilk kurulumda).
Yalnız Python'un kendi kitaplığını kullanır.
"""
import glob
import io
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile

WIN = os.name == "nt"
MAC = sys.platform == "darwin"
UV_SURUM = "0.9.0"  # KUR-Windows.bat ile aynı
PY_SURUM = "3.12"
IMZA = os.path.join("tools", "tahta-mcp.py")


def kok_bul():
    """Çalışan programın KlinikKoç klasörü (programın yanı; değilse None)."""
    env = os.environ.get("KLINIK_KOC_KOK")
    if env and os.path.isfile(os.path.join(env, IMZA)):
        return env
    yer = os.path.dirname(os.path.abspath(sys.executable))
    for _ in range(4):  # Mac: KlinikKoc/KlinikKoc.app/Contents/MacOS/KlinikKoc
        if os.path.isfile(os.path.join(yer, IMZA)):
            return yer
        yer = os.path.dirname(yer)
    return None


def paket_klasoru(kok):
    return os.path.join(kok, ".paketler")


def yola_ekle():
    """KlinikKoc\\.paketler'i arama yoluna ekler (klasörü de açar: sonradan kurulan paket aynı süreçte görünür)."""
    kok = kok_bul()
    if not kok:
        return
    d = paket_klasoru(kok)
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        return
    if d not in sys.path:
        sys.path.append(d)


def _uv_adresi():
    makine = platform.machine().lower()
    kol = "aarch64" if makine in ("arm64", "aarch64") else "x86_64"
    if WIN:
        return "https://github.com/astral-sh/uv/releases/download/%s/uv-%s-pc-windows-msvc.zip" % (UV_SURUM, kol)
    if MAC:
        return "https://github.com/astral-sh/uv/releases/download/%s/uv-%s-apple-darwin.tar.gz" % (UV_SURUM, kol)
    return "https://github.com/astral-sh/uv/releases/download/%s/uv-%s-unknown-linux-gnu.tar.gz" % (UV_SURUM, kol)


def uv_hazirla(kok):
    """KlinikKoc\\.uv\\uv(.exe); yoksa indirir. Bilgisayarda uv kuruluysa onu kullanır."""
    ad = "uv.exe" if WIN else "uv"
    yol = os.path.join(kok, ".uv", ad)
    if os.path.isfile(yol):
        return yol
    var = shutil.which("uv")
    if var:
        return var
    print("uv indiriliyor (~20 MB, bir kez)...", flush=True)
    istek = urllib.request.Request(_uv_adresi(), headers={"User-Agent": "KlinikKoc"})
    with urllib.request.urlopen(istek, timeout=120) as y:  # noqa: S310 (sabit https adresi)
        veri = y.read()
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    if WIN:
        with zipfile.ZipFile(io.BytesIO(veri)) as z:
            uye = next(n for n in z.namelist() if n.endswith("/" + ad) or n == ad)
            with z.open(uye) as k, open(yol, "wb") as h:
                shutil.copyfileobj(k, h)
    else:
        with tarfile.open(fileobj=io.BytesIO(veri), mode="r:gz") as t:
            uye = next(m for m in t.getmembers() if m.name.endswith("/" + ad) or m.name == ad)
            with t.extractfile(uye) as k, open(yol, "wb") as h:
                shutil.copyfileobj(k, h)
        os.chmod(yol, 0o755)
    return yol


def python_hazirla(kok, uv=None):
    """uv'nin Python 3.12'si (KlinikKoc\\.python\\cpython-3.12…); yoksa indirir. Döner: python yolu."""
    def bul():
        for d in sorted(glob.glob(os.path.join(kok, ".python", "cpython-%s*" % PY_SURUM)), reverse=True):
            p = os.path.join(d, "python.exe") if WIN else os.path.join(d, "bin", "python3")
            if os.path.isfile(p):
                return p
        return None
    p = bul()
    if p:
        return p
    uv = uv or uv_hazirla(kok)
    print("Python %s indiriliyor (~70 MB, bir kez; yalnız KlinikKoç klasörüne)..." % PY_SURUM, flush=True)
    subprocess.check_call([uv, "python", "install", PY_SURUM, "--install-dir", os.path.join(kok, ".python"),
                           "--no-bin", "--no-registry"] if WIN else
                          [uv, "python", "install", PY_SURUM, "--install-dir", os.path.join(kok, ".python"), "--no-bin"])
    p = bul()
    if not p:
        raise RuntimeError("Python %s kurulamadı." % PY_SURUM)
    return p


def pip(argv):
    """'-m pip' isteği (argv: pip'ten sonraki argümanlar). Döner: çıkış kodu."""
    kok = kok_bul()
    if not kok:
        print("KlinikKoç klasörü bulunamadı; paket kurulamıyor.")
        return 1
    if not argv or argv[0] != "install":
        print("KlinikKoç'un programında yalnız 'pip install' var (istenen: %s)." % " ".join(argv[:1]))
        return 1
    hedef, yukselt, paketler, ek = None, False, [], []
    i, a = 0, argv[1:]
    while i < len(a):
        x = a[i]
        if x in ("--target", "-t") and i + 1 < len(a):
            hedef = a[i + 1]
            i += 2
            continue
        if x.startswith("--target="):
            hedef = x.split("=", 1)[1]
        elif x in ("--upgrade", "-U"):
            yukselt = True
        elif x in ("--index-url", "-i", "--extra-index-url") and i + 1 < len(a):
            ek += ["--index-url" if x != "--extra-index-url" else "--extra-index-url", a[i + 1]]
            i += 2
            continue
        elif not x.startswith("-"):
            paketler.append(x)
        i += 1
    if not paketler:
        return 0
    hedef = os.path.abspath(hedef or paket_klasoru(kok))
    try:
        uv = uv_hazirla(kok)
        py = python_hazirla(kok, uv)
    except Exception as e:
        print("uv ya da Python indirilemedi (%s). İnternet bağlantısını denetleyip yeniden deneyin." % e)
        return 1
    komut = [uv, "pip", "install", "--python", py, "--target", hedef] + (["--upgrade"] if yukselt else []) + ek + paketler
    print("Kuruluyor: %s → %s" % (", ".join(paketler), hedef), flush=True)
    return subprocess.call(komut)


def gercek_python(modul, argv):
    """'-m venv' / '-m ensurepip': uv'nin gerçek Python'u ile çalıştırılır."""
    kok = kok_bul()
    if not kok:
        print("KlinikKoç klasörü bulunamadı.")
        return 1
    try:
        py = python_hazirla(kok)
    except Exception as e:
        print("Python indirilemedi (%s)." % e)
        return 1
    return subprocess.call([py, "-m", modul] + list(argv))


# ---------- KUR'un ses ve dil adımları ----------

# (anahtar, kullanıcıya görünen ad, KlinikKoç'un kendi kurulum komutu). Anahtarlar kurulum sihirbazında da kullanılır.
ADIMLAR = [
    ("piper", "Türkçe ses (Piper, ~90 MB)", ["ses-uret.py", "--kur"]),
    ("pdf", "PDF okuma (pypdf)", ["makale_bulucu.py", "--kur"]),
    ("anlam", "Anlam araması (~250 MB)", ["bilgi_bankasi.py", "--kur-anlam"]),
    ("duyu", "Sesle yazma: Duyu (~100 MB)", ["sunucu.py", "--kur-duyu"]),
    ("pocket", "Doğal Türkçe ses: Pocket (~1,5 GB)", ["ses-uret.py", "--kur-pocket"]),
]
TEMEL = ("piper", "pdf", "anlam", "duyu")


def paketleri_kur(kok, exe, pocket=False, gunluk=None, secilen=None, ilerle=None, ciktiya=False):
    """Seçilen adımları sırayla çalıştırır; çıktı gunluk dosyasına yazılır. Döner: [(ad, başarılı mı)].
    secilen: anahtarlar (vars. TEMEL, pocket=True ise Pocket da). ilerle(sıra, "suruyor"|"tamam"|"hata") çağrılır."""
    secilen = list(secilen) if secilen is not None else list(TEMEL) + (["pocket"] if pocket else [])
    adimlar = [a for a in ADIMLAR if a[0] in secilen]
    gunluk = gunluk or os.path.join(kok, ".pencere", "paket-kurulumu.log")
    os.makedirs(os.path.dirname(gunluk), exist_ok=True)
    sonuc = []
    with open(gunluk, "a", encoding="utf-8") as g:
        for i, (_, ad, (betik, *arg)) in enumerate(adimlar):
            if ilerle:
                ilerle(i, "suruyor")
            g.write("\n===== %s =====\n" % ad)
            g.flush()
            if ciktiya:  # kurulum sihirbazı okuyor: adım başlığı ve adımın kendi çıktısı doğrudan çıktıya
                print("### %d/%d %s" % (i + 1, len(adimlar), ad), flush=True)
            kod = subprocess.call([exe, os.path.join(kok, "tools", betik)] + arg, cwd=kok, stdin=subprocess.DEVNULL,
                                  stdout=None if ciktiya else g, stderr=subprocess.STDOUT,
                                  creationflags=0x08000000 if WIN else 0, env=dict(os.environ, PYTHONUNBUFFERED="1"))
            sonuc.append((ad, kod == 0))
            if ilerle:
                ilerle(i, "tamam" if kod == 0 else "hata")
            g.write("----- çıkış kodu %s -----\n" % kod)
            g.flush()
    return sonuc


def adim_adlari(secilen):
    return [ad for k, ad, _ in ADIMLAR if k in secilen]


def durum(kok):
    """Hangi parçalar kurulu (pencere menüsü ve ilk açılış için)."""
    d = paket_klasoru(kok)

    def var(*adlar):
        return all(glob.glob(os.path.join(d, a)) for a in adlar)
    return {"piper": var("piper"), "pdf": var("pypdf"), "anlam": var("onnxruntime", "tokenizers"),
            "pocket": os.path.isdir(os.path.join(kok, ".ses-ortami"))}

"""KlinikKoç tek dosya kurulumunu derler: öğretmen ve öğrenci sürümü, Windows'ta .exe, Mac'te .app (zip).

Gereken: Python 3.12, PyInstaller ve pywebview (pip install pyinstaller pywebview pillow). Derleme, çalıştırıldığı
işletim sisteminin programını üretir (Windows'ta .exe, Mac'te .app); öteki sistemin programı GitHub Actions ile
derlenir (.github/workflows/kurulum-derle.yml).

  python kurulum/derle.py [--tur ogretmen|ogrenci] [çıktı klasörü]
  python kurulum/derle.py --kurulum [çıktı klasörü]   → KlinikKoc-Kurulum.exe (Windows sihirbazı, Inno Setup)
    Windows → kurulum/derleme/dist/KlinikKoc-Ogretmen.exe ve KlinikKoc-Ogrenci.exe
    Mac     → kurulum/derleme/dist/KlinikKoc-Ogretmen-mac.zip ve KlinikKoc-Ogrenci-mac.zip (içlerinde KlinikKoc.app)
  --tur verilmezse ikisi de derlenir.

Program, depodaki dosyaların (git ls-files) bir kopyasını içine gömer; kurulumda bu kopya C:\\KlinikKoc'a
(Mac: ~/KlinikKoc) açılır. KlinikKoç'un kodu derlenmez, olduğu gibi kopyalanır: program yalnız Python'u taşır.
Öğrenci sürümünün kopyası, öğrenci ZIP'iyle aynı yoldan geçer (tools/surum.py ogrenci_surumu_yap: öğretmen
dosyaları çıkarılır, SURUM-TURU'ya "ogrenci" yazılır). Kurulan program her iki sürümde de KlinikKoc.exe adını alır.
"""
import ast
import glob
import os
import shutil
import subprocess
import sys

BURASI = os.path.dirname(os.path.abspath(__file__))
KOK = os.path.dirname(BURASI)
DERLEME = os.path.join(BURASI, "derleme")
TURLER = {"ogretmen": "Ogretmen", "ogrenci": "Ogrenci"}
MAC = sys.platform == "darwin"
# Gömülmeyenler: programın çalışmasına gerekmez.
GOMULMEZ = (".github/", "kurulum/", "qa-testi/", "tools/testler/")
# KlinikKoç'un betiklerinin kullanabileceği, ama analizde görünmeyen standart kitaplık paketleri.
EK_MODULLER = ("encodings", "json", "http", "urllib", "email", "xml", "html", "concurrent", "asyncio",
               "importlib", "logging", "sqlite3", "zipfile", "ctypes", "wsgiref", "unittest")
DISLA = {"tkinter", "turtle", "turtledemo", "idlelib", "test", "lib2to3", "pydoc_data", "ensurepip", "venv"}


def dosyalari_kopyala(tur):
    """Depodaki (git'in izlediği) dosyaları derleme/uygulama-<tür> klasörüne kopyalar. Döner: klasör."""
    UYGULAMA = os.path.join(DERLEME, "uygulama-" + tur)
    if os.path.isdir(UYGULAMA):
        shutil.rmtree(UYGULAMA)
    cikti = subprocess.check_output(["git", "ls-files", "-z"], cwd=KOK)
    dosyalar = [d for d in cikti.decode("utf-8").split("\0") if d]
    sayi = 0
    for d in dosyalar:
        if d.startswith(GOMULMEZ) or d.startswith("."):
            continue
        kaynak = os.path.join(KOK, d)
        if not os.path.isfile(kaynak):
            continue
        hedef = os.path.join(UYGULAMA, d)
        os.makedirs(os.path.dirname(hedef), exist_ok=True)
        shutil.copy2(kaynak, hedef)
        sayi += 1
    if tur == "ogrenci":
        sys.path.insert(0, os.path.join(KOK, "tools"))
        import surum  # noqa: E402  (KlinikKoç'un kendi öğrenci sürümü kuralı)
        surum.ogrenci_surumu_yap(UYGULAMA)
        sayi = sum(len(f) for _, _, f in os.walk(UYGULAMA))
    print("%s sürümü, gömülecek dosya: %d" % (TURLER[tur], sayi))
    return UYGULAMA


def standart_moduller():
    """tools/ altındaki betiklerin içe aktardığı standart kitaplık modülleri (gizli içe aktarma olarak eklenir)."""
    adlar = set(EK_MODULLER)
    for yol in glob.glob(os.path.join(KOK, "tools", "**", "*.py"), recursive=True):
        try:
            with open(yol, encoding="utf-8") as f:
                agac = ast.parse(f.read())
        except (SyntaxError, UnicodeDecodeError):
            continue
        for n in ast.walk(agac):
            if isinstance(n, ast.Import):
                adlar.update(a.name.split(".")[0] for a in n.names)
            elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
                adlar.add(n.module.split(".")[0])
    # Sonradan kurulan dış paketler (numpy, onnxruntime, piper, pypdf…) de programın Python'unda çalışır
    # (kurulum/paketler.py); onların içe aktarabileceği her standart modül de bulunsun diye kitaplığın tamamı eklenir.
    adlar |= set(sys.stdlib_module_names)
    import importlib.util
    out = []
    for ad in sorted(adlar - DISLA):
        if ad.startswith("_") or ad not in sys.stdlib_module_names:
            continue
        try:
            if importlib.util.find_spec(ad) is not None:
                out.append(ad)
        except (ImportError, ValueError):
            pass
    return out


def paket_mi(ad):
    import importlib.util
    s = importlib.util.find_spec(ad)
    return bool(s and s.submodule_search_locations)


def derle(tur, dist=os.path.join(DERLEME, "dist")):
    import PyInstaller.__main__  # noqa: E402  (yalnız derlerken gerekir)

    UYGULAMA = dosyalari_kopyala(tur)
    gecici = os.path.join(DERLEME, "is-" + tur)
    arg = [os.path.join(BURASI, "klinikkoc.py"),
           "--name", "KlinikKoc", "--noconfirm", "--clean",
           "--distpath", gecici + "-dist",
           "--workpath", gecici,
           "--specpath", gecici,
           "--add-data", "%s:uygulama" % UYGULAMA,
           "--paths", BURASI,
           "--hidden-import", "pencere", "--hidden-import", "guncelleme", "--hidden-import", "paketler", "--hidden-import", "baslik",
           "--python-option", "X utf8"]
    if not MAC:
        # Kararlı ABI (abi3) ile derlenmiş dış paketler (tokenizers, hf_xet…) python3.dll'e bağlanır; PyInstaller onu
        # kendiliğinden koymaz. Yoksa "DLL load failed" olur (kurulum/paketler.py ile sonradan kurulanlar için).
        py3 = os.path.join(sys.base_prefix, "python3.dll")
        if os.path.isfile(py3):
            arg += ["--add-binary", "%s:." % py3]
    try:
        import PIL  # noqa: F401  (simgeyi .png'den .ico/.icns'e çevirmek için)
        arg += ["--icon", os.path.join(KOK, "icons", "icon-512.png")]
    except ImportError:
        print("Not: Pillow yok; program simgesiz derleniyor (pip install pillow).")
    if MAC:
        arg += ["--windowed", "--osx-bundle-identifier", "org.klinikkoc.kurulum"]
    else:
        # Konsolsuz (GUI) program: hiçbir zaman terminal penceresi açılmaz. ("--hide-console" yetmiyor: Windows 11'de
        # varsayılan Windows Terminal'in penceresini gizleyemiyor.) Claude MCP sunucusunu boru (pipe) ile başlattığı
        # için stdin/stdout yine çalışır (kurulum/dene.py bunu dener). Bedeli: komut satırından çalıştırınca
        # çıktı terminalde görünmez.
        arg += ["--onefile", "--windowed"]
    for ad in standart_moduller():
        arg += ["--collect-submodules", ad] if paket_mi(ad) else ["--hidden-import", ad]
    for ad in DISLA:
        arg += ["--exclude-module", ad]
    PyInstaller.__main__.run(arg)

    # Program içeride hep "KlinikKoc" adını taşır (kurulum kendini KlinikKoc.exe / KlinikKoc.app olarak kopyalar);
    # indirilen dosyanın adı sürümü söyler.
    os.makedirs(dist, exist_ok=True)
    ad = "KlinikKoc-" + TURLER[tur]
    if MAC:
        zipyol = os.path.join(dist, ad + "-mac.zip")
        if os.path.exists(zipyol):
            os.remove(zipyol)
        subprocess.check_call(["ditto", "-c", "-k", "--keepParent", os.path.join(gecici + "-dist", "KlinikKoc.app"), zipyol])
        print("Hazır: %s" % zipyol)
    else:
        exe = os.path.join(dist, ad + ".exe")
        if os.path.exists(exe):
            os.remove(exe)
        shutil.move(os.path.join(gecici + "-dist", "KlinikKoc.exe"), exe)
        print("Hazır: %s" % exe)


def iscc_bul():
    adaylar = [os.environ.get("ISCC"),
               os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Inno Setup 6", "ISCC.exe"),
               os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Inno Setup 6", "ISCC.exe"),
               os.path.join(os.environ.get("ProgramFiles", ""), "Inno Setup 6", "ISCC.exe")]
    return next((a for a in adaylar if a and os.path.isfile(a)), None) or shutil.which("iscc")


def kurulum_derle(dist):
    """Windows kurulum sihirbazı (Inno Setup): öğretmen programını (iki sürümü de taşır; öğrenci seçilirse ilk
    açılışta öğrenci kuralı uygulanır) Program Files'a kuran KlinikKoc-Kurulum.exe."""
    iscc = iscc_bul()
    if not iscc:
        sys.exit("Inno Setup (ISCC.exe) bulunamadı: https://jrsoftware.org/isdl.php ya da ISCC ortam değişkeni.")
    exe = os.path.join(dist, "KlinikKoc-Ogretmen.exe")
    if not os.path.isfile(exe):
        derle("ogretmen", dist)
    tanim = ["/DSurum=" + open(os.path.join(KOK, "SURUM"), encoding="utf-8").read().strip(),
             "/DExe=" + exe, "/DCikis=" + dist, "/DLisans=" + os.path.join(KOK, "LICENSE")]
    try:
        from PIL import Image
        ico = os.path.join(DERLEME, "klinikkoc.ico")
        Image.open(os.path.join(KOK, "icons", "icon-512.png")).save(ico, sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
        tanim.append("/DSimge=" + ico)
    except ImportError:
        pass
    subprocess.check_call([iscc, "/Q"] + tanim + [os.path.join(BURASI, "klinikkoc.iss")])
    print("Hazır: %s" % os.path.join(dist, "KlinikKoc-Kurulum.exe"))


if __name__ == "__main__":
    argv = sys.argv[1:]
    turler = list(TURLER)
    kurulum = "--kurulum" in argv
    if kurulum:
        argv.remove("--kurulum")
    if "--tur" in argv:
        i = argv.index("--tur")
        turler = [argv[i + 1]]
        del argv[i:i + 2]
    if any(t not in TURLER for t in turler):
        sys.exit("--tur ogretmen ya da ogrenci olmalı.")
    dist = os.path.abspath(argv[0]) if argv else os.path.join(DERLEME, "dist")
    if kurulum:
        kurulum_derle(dist)  # Windows kurulum sihirbazı (öğretmen programı yoksa önce onu derler)
    else:
        for t in turler:
            derle(t, dist)

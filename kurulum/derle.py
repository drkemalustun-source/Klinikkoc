"""KlinikKoç tek dosya kurulumunu derler: Windows'ta KlinikKoc.exe, Mac'te KlinikKoc.app (+ .zip).

Gereken: Python 3.12, PyInstaller ve pywebview (pip install pyinstaller pywebview pillow). Derleme, çalıştırıldığı işletim sisteminin
programını üretir (Windows'ta .exe, Mac'te .app); öteki sistemin programı GitHub Actions ile derlenir
(.github/workflows/kurulum-derle.yml).

  python kurulum/derle.py [çıktı klasörü]   → kurulum/derleme/dist/KlinikKoc.exe  (Mac: KlinikKoc.app ve KlinikKoc-mac.zip)

Program, depodaki dosyaların (git ls-files) bir kopyasını içine gömer; kurulumda bu kopya C:\\KlinikKoc'a
(Mac: ~/KlinikKoc) açılır. KlinikKoç'un kodu derlenmez, olduğu gibi kopyalanır: program yalnız Python'u taşır.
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
UYGULAMA = os.path.join(DERLEME, "uygulama")
MAC = sys.platform == "darwin"
# Gömülmeyenler: programın çalışmasına gerekmez.
GOMULMEZ = (".github/", "kurulum/", "qa-testi/", "tools/testler/")
# KlinikKoç'un betiklerinin kullanabileceği, ama analizde görünmeyen standart kitaplık paketleri.
EK_MODULLER = ("encodings", "json", "http", "urllib", "email", "xml", "html", "concurrent", "asyncio",
               "importlib", "logging", "sqlite3", "zipfile", "ctypes", "wsgiref", "unittest")
DISLA = {"tkinter", "turtle", "turtledemo", "idlelib", "test", "lib2to3", "pydoc_data", "ensurepip", "venv"}


def dosyalari_kopyala():
    """Depodaki (git'in izlediği) dosyaları derleme/uygulama klasörüne kopyalar."""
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
    print("Gömülecek dosya: %d" % sayi)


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
    return sorted((adlar & set(sys.stdlib_module_names)) - DISLA)


def derle(dist=os.path.join(DERLEME, "dist")):
    import PyInstaller.__main__  # noqa: E402  (yalnız derlerken gerekir)

    dosyalari_kopyala()
    arg = [os.path.join(BURASI, "klinikkoc.py"),
           "--name", "KlinikKoc", "--noconfirm", "--clean",
           "--distpath", dist,
           "--workpath", os.path.join(DERLEME, "is"),
           "--specpath", DERLEME,
           "--add-data", "%s:uygulama" % UYGULAMA,
           "--paths", BURASI,
           "--hidden-import", "pencere",
           "--python-option", "X utf8"]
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
        arg += ["--collect-submodules", ad] if ad in EK_MODULLER else ["--hidden-import", ad]
    for ad in DISLA:
        arg += ["--exclude-module", ad]
    PyInstaller.__main__.run(arg)

    if MAC:
        app = os.path.join(dist, "KlinikKoc.app")
        zipyol = os.path.join(dist, "KlinikKoc-mac.zip")
        subprocess.check_call(["ditto", "-c", "-k", "--keepParent", app, zipyol])
        print("Hazır: %s\n       %s" % (app, zipyol))
    else:
        print("Hazır: %s" % os.path.join(dist, "KlinikKoc.exe"))


if __name__ == "__main__":
    derle(*[os.path.abspath(a) for a in sys.argv[1:2]])

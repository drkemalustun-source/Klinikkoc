"""KlinikKoç tek dosya kurulumu: Python gömülü başlatıcı (PyInstaller ile .exe / .app yapılır).

Öğrenci Python kurmaz. Bu dosyadan derlenen KlinikKoc.exe (Mac'te KlinikKoc.app) iki iş görür:

1. Çift tıklanınca (argümansız):
   - İçine gömülü KlinikKoç klasörünü sabit yerine kopyalar (Windows: C:\\KlinikKoc, Mac: ~/KlinikKoc).
     Orada zaten KlinikKoç varsa üstüne yazmaz, onu kullanır (dersler, kayıtlar yerinde kalır).
   - Kendini de oraya kopyalar (KlinikKoc.exe / KlinikKoc.app): indirilen dosya sonra silinebilir.
   - Claude masaüstü uygulamasına "klinik-koc" MCP sunucusunu kaydeder (tools/tahta-mcp.py --kur).
   - Yerel sunucuyu başlatır ve ana sayfayı KlinikKoç'un kendi penceresinde açar (kurulum/pencere.py;
     pencere açılamazsa tarayıcıda). Pencere kapanınca sunucu da kapanır.

2. Python yerine geçer: "KlinikKoc.exe betik.py ...", "-c ...", "-m modül ..." Python gibi çalışır.
   KlinikKoç'un kodu alt süreçleri [sys.executable, betik, ...] ile başlatır; donmuş programda sys.executable
   bu dosyadır. Böylece mevcut Python koduna hiç dokunmadan her şey (MCP sunucusu, sunucunun yeniden
   başlatılması, BASLAT-Windows.bat) aynen çalışır.

Sınır (deneme sürümü): "-m pip" yoktur. Sonradan pip ile kurulan isteğe bağlı paketler (Piper ve Pocket sesi,
anlam araması, Duyu dikte, PDF okuma) bu kurulumla gelmez; bkz. kurulum/README.md.
Yalnız Python'un kendi kitaplığını kullanır.
"""
import os
import runpy
import shutil
import subprocess
import sys
import traceback

try:
    import pencere  # kurulum/pencere.py: tarayıcı yerine KlinikKoç'un kendi penceresi
except ImportError:  # pragma: no cover
    pencere = None
import guncelleme  # noqa: E402  (kurulum/guncelleme.py: programın kendi güncellemesi)

AD = "KlinikKoc"
DONMUS = getattr(sys, "frozen", False)
MAC = sys.platform == "darwin"
WIN = os.name == "nt"
IMZA = os.path.join("tools", "tahta-mcp.py")

# Python'un kabul edip burada yok sayılan seçenekleri (KUR betikleri ör. "-X utf8" ile çağırır; donmuş program
# zaten UTF-8 kipinde derlenir).
_TEK = {"-u", "-I", "-E", "-s", "-S", "-B", "-O", "-OO", "-q", "-b", "-bb", "-d", "-v"}
_IKILI = {"-X", "-W"}


# ---------- 2. Python yerine geçme ----------

def python_gibi(argv):
    """argv: sys.argv[1:]. Python yorumlayıcısı gibi davranır. Döner: çıkış kodu (ya da SystemExit yükselir)."""
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in _IKILI:
            i += 2
        elif a in _TEK or (a[:2] in _IKILI and len(a) > 2):
            i += 1
        else:
            break
    kalan = argv[i:]
    if not kalan:
        print("KlinikKoç: etkileşimli Python yok. Kullanım: %s betik.py [argümanlar]" % os.path.basename(sys.executable))
        return 2
    if kalan[0] == "-c":
        if len(kalan) < 2:
            print("-c'den sonra kod yazın.")
            return 2
        sys.argv = ["-c"] + kalan[2:]
        sys.path.insert(0, "")
        exec(compile(kalan[1], "<string>", "exec"), {"__name__": "__main__", "__builtins__": __builtins__})
        return 0
    if kalan[0] == "-m":
        if len(kalan) < 2:
            print("-m'den sonra modül adı yazın.")
            return 2
        modul = kalan[1]
        if modul.split(".")[0] in ("pip", "venv", "ensurepip"):
            print("KlinikKoç'un tek dosya kurulumunda '%s' yok: bu isteğe bağlı özellik için bilgisayara Python 3.12 "
                  "kurup KUR betiğini çalıştırın (bkz. kurulum/README.md)." % modul)
            return 1
        sys.argv = [modul] + kalan[2:]
        sys.path.insert(0, os.getcwd())
        runpy.run_module(modul, run_name="__main__", alter_sys=True)
        return 0
    betik = os.path.abspath(kalan[0])
    if pencere:
        pencere.tarayiciyi_yonlendir()
    if not os.path.isfile(betik):
        print("Dosya yok: %s" % kalan[0])
        return 2
    sys.argv = [betik] + kalan[1:]
    sys.path.insert(0, os.path.dirname(betik))
    runpy.run_path(betik, run_name="__main__")
    return 0


# ---------- 1. Kurulum ve açılış ----------

def _gomulu_klasor():
    """İçine gömülü KlinikKoç klasörü (derlemede 'uygulama' adıyla eklenir)."""
    taban = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(taban, "uygulama")


TUR_ADI = {"ogretmen": "Öğretmen", "ogrenci": "Öğrenci"}


def _tur(klasor):
    """'ogrenci' ya da 'ogretmen' (tools/surum.py ile aynı kural: SURUM-TURU, yoksa sihirbaz.html var mı)."""
    try:
        with open(os.path.join(klasor, "SURUM-TURU"), encoding="utf-8") as f:
            t = f.read().strip().lower()
        if t in TUR_ADI:
            return t
    except OSError:
        pass
    return "ogretmen" if os.path.isfile(os.path.join(klasor, "sihirbaz.html")) else "ogrenci"


def _taban():
    if os.environ.get("KLINIK_KOC_TABAN"):  # deneme için
        return os.environ["KLINIK_KOC_TABAN"]
    return r"C:\KlinikKoc" if WIN else os.path.join(os.path.expanduser("~"), "KlinikKoc")


def _hedef():
    """Kurulum yeri: C:\\KlinikKoc (Mac: ~/KlinikKoc). Orada ÖTEKİ sürüm (öğretmen/öğrenci) kuruluysa ona dokunulmaz,
    bu sürüm yanına kurulur: C:\\KlinikKoc-Ogrenci ya da C:\\KlinikKoc-Ogretmen. Aynı sürüm kuruluysa o kullanılır."""
    if os.environ.get("KLINIK_KOC_KURULUM_YERI"):
        return os.environ["KLINIK_KOC_KURULUM_YERI"]
    taban = _taban()
    tur = _tur(_gomulu_klasor())
    if os.path.isfile(os.path.join(taban, IMZA)) and _tur(taban) != tur:
        return taban + "-" + {"ogretmen": "Ogretmen", "ogrenci": "Ogrenci"}[tur]
    return taban


def _surum(klasor):
    try:
        with open(os.path.join(klasor, "SURUM"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def _kendi_yeri():
    """Kopyalanacak program: Windows'ta .exe dosyası, Mac'te .app paketi."""
    exe = os.path.abspath(sys.executable)
    if MAC:
        paket = os.path.dirname(os.path.dirname(os.path.dirname(exe)))  # .../KlinikKoc.app/Contents/MacOS/KlinikKoc
        if paket.endswith(".app"):
            return paket
    return exe


def _ayni(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def klasoru_hazirla():
    """KlinikKoç klasörünü döndürür; gerekirse gömülü kopyayı sabit yerine açar."""
    # Program bir KlinikKoç klasörünün içine konmuşsa (ör. ZIP'in yanında) o klasör kullanılır.
    yan = os.path.dirname(_kendi_yeri())
    if os.path.isfile(os.path.join(yan, IMZA)):
        return yan
    hedef = _hedef()
    gomulu = _gomulu_klasor()
    if os.path.isfile(os.path.join(hedef, IMZA)):
        if _surum(gomulu) and _surum(hedef) and _surum(gomulu) != _surum(hedef):
            print("Not: %s klasöründe KlinikKoç %s kurulu; bu kurulum dosyası %s. Kurulu olan kullanılıyor; yeni sürümü "
                  "programın kendi güncellemesiyle alın." % (hedef, _surum(hedef), _surum(gomulu)))
        return hedef
    if os.path.isdir(hedef) and os.listdir(hedef):
        raise SystemExit("%s klasörü dolu ve içinde KlinikKoç yok; üstüne yazılmadı. Klasörü boşaltın ya da "
                         "KLINIK_KOC_KURULUM_YERI ile başka bir yer verin." % hedef)
    if not os.path.isfile(os.path.join(gomulu, IMZA)):
        raise SystemExit("Bu programın içinde KlinikKoç dosyaları yok (yanlış derleme?).")
    print("KlinikKoç %s klasörüne kuruluyor..." % hedef)
    try:
        shutil.copytree(gomulu, hedef, dirs_exist_ok=True)
    except BaseException:
        shutil.rmtree(hedef, ignore_errors=True)
        raise
    return hedef


def programi_kopyala(kok):
    """Programı KlinikKoç klasörüne kopyalar; Claude ve kısayol bu kopyayı kullanır. Döner: çalıştırılacak dosya."""
    kaynak = _kendi_yeri()
    hedef = os.path.join(kok, AD + (".app" if MAC and kaynak.endswith(".app") else (".exe" if WIN else "")))
    if not DONMUS:
        return sys.executable  # geliştirirken: düz Python
    if _ayni(kaynak, hedef):
        return sys.executable
    bu, kurulu = _surum(_gomulu_klasor()), guncelleme.program_surumu(kok)
    if os.path.exists(hedef) and bu and kurulu and guncelleme._sayilar(kurulu) > guncelleme._sayilar(bu):
        # Kurulu program daha yeni (ör. kendi güncellemesiyle): eski indirme dosyası onun üstüne yazmaz.
        return os.path.join(hedef, "Contents", "MacOS", AD) if hedef.endswith(".app") else hedef
    try:
        if MAC and kaynak.endswith(".app"):
            if os.path.isdir(hedef):
                shutil.rmtree(hedef)
            shutil.copytree(kaynak, hedef, symlinks=True)
        else:
            shutil.copy2(kaynak, hedef)
    except OSError as e:
        # Ör. KlinikKoc.exe şu an Claude tarafından çalıştırılıyor (MCP sunucusu açık): eski kopya kalır.
        if os.path.exists(hedef):
            print("Not: %s güncellenemedi (%s); var olan kopya kullanılıyor." % (hedef, e))
        else:
            print("Not: program %s klasörüne kopyalanamadı (%s); bu dosya kullanılıyor." % (kok, e))
            return sys.executable
    else:
        guncelleme.program_surumu_yaz(kok, bu)
    if MAC and hedef.endswith(".app"):
        return os.path.join(hedef, "Contents", "MacOS", AD)
    return hedef


def python_isaretle(kok, exe):
    """.python/secilen.txt: BASLAT-Windows.bat bu "Python"u kullanır (ve klasör kurulmuş sayılır)."""
    try:
        os.makedirs(os.path.join(kok, ".python"), exist_ok=True)
        with open(os.path.join(kok, ".python", "secilen.txt"), "w", encoding="utf-8") as f:
            f.write(exe + "\n")
    except OSError:
        pass


def kisayol_adi(kok):
    """'KlinikKoç'; ikinci sürüm yan klasöre kurulduysa 'KlinikKoç (Öğrenci)' / 'KlinikKoç (Öğretmen)'."""
    if _ayni(kok, _taban()) or not os.path.basename(os.path.normpath(kok)).startswith("KlinikKoc-"):
        return "KlinikKoç"
    return "KlinikKoç (%s)" % TUR_ADI[_tur(kok)]


def kisayol_olustur(exe, kok):
    """Windows masaüstüne kısayol (bir kez; hata olursa geçilir)."""
    if not WIN:
        return
    masaustu = os.path.join(os.path.expanduser("~"), "Desktop")
    lnk = os.path.join(masaustu, kisayol_adi(kok) + ".lnk")
    if os.path.exists(lnk) or not os.path.isdir(masaustu):
        return
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:KK_LNK);$s.TargetPath=$env:KK_EXE;"
          "$s.WorkingDirectory=(Split-Path $env:KK_EXE);$s.Save()")
    ortam = dict(os.environ, KK_LNK=lnk, KK_EXE=exe)
    subprocess.call(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], env=ortam,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def uyar(metin, baslik="KlinikKoç"):
    """Program konsolsuz olduğundan Windows'ta iletiler kutu olarak gösterilir; öteki durumlarda yazılır."""
    print(metin)
    if WIN and DONMUS and not os.environ.get("KLINIK_KOC_SESSIZ"):  # dene.py ve CI: kutu açılmaz
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, metin, baslik, 0x40)
        except Exception:
            pass
    elif MAC and DONMUS and not os.environ.get("KLINIK_KOC_SESSIZ"):
        betik = 'display dialog (system attribute "KK_METIN") with title "%s" buttons {"Tamam"}' % baslik
        subprocess.call(["osascript", "-e", betik], env=dict(os.environ, KK_METIN=metin),
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def calistir(exe, kok, *arg):
    return subprocess.call([exe, os.path.join(kok, "tools", arg[0])] + list(arg[1:]), cwd=kok)


def menu_islevleri(kok):
    """Pencerenin "KlinikKoç" menüsü: elle güncelleme denetimi ve sürüm bilgisi."""
    def program_surumu():
        return guncelleme.program_surumu(kok) or _surum(_gomulu_klasor())

    def denetle(w):
        guncelleme.elle_denetle(kok, program_surumu(), _tur(kok),
                                ana_sayfaya_git=lambda: w.load_url("http://localhost:8810/ana.html"))

    def hakkinda(w):
        uyar("KlinikKoç %s sürümü\n\nKlinikKoç dosyaları: %s\nProgram: %s\nKlasör: %s" % (
            TUR_ADI[_tur(kok)].lower(), _surum(kok) or "?", program_surumu() or "?", kok))

    return [("Güncellemeleri denetle", denetle), ("Hakkında", hakkinda)]


def ac():
    yeni = not os.path.isfile(os.path.join(_hedef(), IMZA))
    kok = klasoru_hazirla()
    exe = programi_kopyala(kok)
    python_isaretle(kok, exe)
    print("KlinikKoç klasörü: %s" % kok)
    print("Claude masaüstü uygulamasına KlinikKoç araçları ekleniyor...")
    eklendi = calistir(exe, kok, "tahta-mcp.py", "--kur") == 0
    kisayol_olustur(exe, kok)
    if not eklendi:
        uyar("KlinikKoç Claude'a eklenemedi (Claude masaüstü uygulaması kurulu mu?). KlinikKoç yine açılıyor; "
             "Claude'u kurduktan sonra bu programı yeniden çalıştırın.")
    elif yeni:
        ek = ""
        if not _ayni(kok, _taban()) and os.path.isfile(os.path.join(_taban(), IMZA)):
            ek = ("\n\nBu bilgisayarda KlinikKoç'un %s sürümü de var (%s). İkisi aynı anda açılamaz. Claude en son "
                  "açtığınız sürümü kullanır (Claude yeniden başlatılınca)." % (TUR_ADI[_tur(_taban())].lower(), _taban()))
        uyar("KlinikKoç (%s sürümü) %s klasörüne kuruldu ve Claude'a eklendi.\n\nClaude açıksa TAMAMEN kapatıp yeniden "
             "açın: saatin yanındaki ^ işareti › Claude simgesi › sağ tık › Çık (Mac'te Cmd+Q).\n\nKlinikKoç bundan "
             "sonra masaüstündeki \"%s\" kısayolundan açılır.%s" % (TUR_ADI[_tur(kok)].lower(), kok, kisayol_adi(kok), ek))
    print()
    print("KlinikKoç açılıyor. Bu pencere açık kaldıkça KlinikKoç çalışır; işiniz bitince pencereyi kapatın.")
    os.chdir(kok)
    if DONMUS:
        guncelleme.eskileri_temizle(kok)
        # Programın yeni sürümüne arka planda bakılır (en çok birkaç saniye; internet yoksa sessiz).
        guncelleme.arka_planda(kok, guncelleme.program_surumu(kok) or _surum(_gomulu_klasor()), _tur(kok))
    if pencere and pencere.kullanilabilir():
        try:
            return pencere.ac("http://localhost:8810/ana.html", kok, exe, menu=menu_islevleri(kok))
        except pencere.OtekiSurumAcik as e:
            raise SystemExit("KlinikKoç'un öteki sürümü açık (%s). İkisi aynı anda açılamaz: önce o pencereyi kapatın, "
                             "sonra bunu yeniden açın." % e)
        except Exception as e:
            traceback.print_exc()
            uyar("KlinikKoç penceresi açılamadı (%s); tarayıcıda açılıyor." % e)
    if _ayni(exe, sys.executable) or not DONMUS:
        return python_gibi([os.path.join(kok, "tools", "sunucu.py"), "--sayfa", "ana.html"])
    return calistir(exe, kok, "sunucu.py", "--sayfa", "ana.html")


def _mac_gunluk():
    """Mac'te .app çift tıklanınca terminal yoktur: çıktı ~/KlinikKoc-kurulum.log dosyasına yazılır."""
    if sys.stdout is None or (MAC and DONMUS and not sys.stdout.isatty()):
        f = open(os.path.join(os.path.expanduser("~"), "KlinikKoc-kurulum.log"), "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = f


def main():
    argv = sys.argv[1:]
    if MAC:
        # Finder bazen "-psn_0_12345" ekler.
        argv = [a for a in argv if not a.startswith("-psn_")]
    if argv[:1] == ["--pencere"]:
        _mac_gunluk()
        yan = os.path.dirname(_kendi_yeri())
        kok = yan if os.path.isfile(os.path.join(yan, IMZA)) else _hedef()
        adres = argv[1] if len(argv) > 1 else "http://localhost:8810/ana.html"
        return pencere.ac(adres, kok, sys.executable, menu=menu_islevleri(kok))
    if argv:
        return python_gibi(argv)
    _mac_gunluk()
    try:
        return ac()
    except SystemExit as e:
        if not isinstance(e.code, str):
            raise
        uyar(e.code)
        return 1
    except BaseException as e:
        traceback.print_exc()
        uyar("KlinikKoç açılamadı:\n\n%s: %s" % (type(e).__name__, e))
        return 1


if __name__ == "__main__":
    sys.exit(main())

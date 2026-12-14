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

"-m pip install" uv'ye devredilir, "-m venv" uv'nin Python 3.12'si ile çalışır (kurulum/paketler.py): sonradan
kurulan ses ve dil paketleri (Piper ve Pocket sesi, anlam araması, Duyu dikte, PDF okuma) böylece çalışır.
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
import paketler  # noqa: E402  (kurulum/paketler.py: pip yerine uv; ses ve dil paketleri)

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

# Programın KlinikKoç klasörüne koyduğu, KlinikKoç'un kendi güncellemesinin (tools/surum.py) bilmediği şeyler.
# Güncelleme "program dosyası" saydığı her şeyi yedekler, yeni sürümde olmayanı siler: bunlar korunmazsa açık
# pencerenin kilitli önbelleği (.pencere/EBWebView) yedeklenemez ve güncelleme durur (PermissionError), ses
# paketleri (.paketler), uv ve programın kendisi silinirdi.
EK_KORUNAN = (".pencere/", ".paketler/", ".uv/", ".python/", "KlinikKoc.exe", "KlinikKoc.exe.eski",
              "KlinikKoc.app/", "KlinikKoc.app.eski/")


def guncelleme_korumasi():
    """tools/surum.py'nin korunan listesine programın klasörlerini ekler (yalnız bu süreçte; KlinikKoç'un koduna
    dokunulmaz). surum'u sonra içe aktaran sunucu ve araçlar aynı (değiştirilmiş) modülü kullanır."""
    kok = paketler.kok_bul()
    if not kok:
        return
    araclar = os.path.join(kok, "tools")
    if araclar not in sys.path:
        sys.path.insert(0, araclar)
    try:
        import surum
    except Exception:
        return
    surum.KORUNAN = tuple(surum.KORUNAN) + tuple(k for k in EK_KORUNAN if k not in surum.KORUNAN)


def konsolsuz_alt_surecler():
    """Program konsolsuz (GUI) olduğundan, başlattığı konsol programları (uv, pip, Pocket'in Python'u…) kendi
    terminal pencerelerini açardı. KlinikKoç'un kodunu değiştirmeden: bu süreçte açılan her alt sürece "pencere
    açma" (CREATE_NO_WINDOW) eklenir; çıktıları yine istenen yere (günlük, sihirbaz) gider. Kendi konsolunu
    açmak isteyen (CREATE_NEW_CONSOLE) ya da ayrılan (DETACHED_PROCESS) süreçlere dokunulmaz."""
    if not (WIN and DONMUS):
        return
    try:
        import ctypes
        if ctypes.windll.kernel32.GetConsoleWindow():
            return  # komut satırından çalıştırılmış: alt süreçler bu konsolu kullanır
    except Exception:
        return
    asil = subprocess.Popen.__init__
    if getattr(asil, "_klinikkoc", False):
        return

    ciktiya = os.environ.get("KLINIK_KOC_CIKTIYA") == "1"

    def init(self, *a, **k):
        bayrak = k.get("creationflags", 0) or 0
        if not bayrak & (0x00000010 | 0x00000008):  # CREATE_NEW_CONSOLE | DETACHED_PROCESS
            k["creationflags"] = bayrak | 0x08000000  # CREATE_NO_WINDOW
            if ciktiya:
                # Kurulum sihirbazı çıktıyı okuyor: konsolsuz alt süreçler çıktıyı kendiliğinden devralmaz, açıkça verilir.
                for ad, akis in (("stdout", sys.stdout), ("stderr", sys.stdout)):
                    if k.get(ad) is None and akis is not None:
                        try:
                            akis.flush()
                            k[ad] = akis.fileno()
                        except Exception:
                            pass
        return asil(self, *a, **k)
    init._klinikkoc = True
    subprocess.Popen.__init__ = init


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
    if kalan and not kalan[0].startswith("-"):
        # Betik bir KlinikKoç klasöründeyse (…/tools/x.py) o klasör alt süreçlere de bildirilir: program Program
        # Files'tayken (sihirbazla kurulum) "-m pip" gibi istekler KlinikKoç klasörünü buradan bulur.
        k = os.path.dirname(os.path.dirname(os.path.abspath(kalan[0])))
        if os.path.isfile(os.path.join(k, IMZA)):
            os.environ["KLINIK_KOC_KOK"] = k
    konsolsuz_alt_surecler()
    paketler.yola_ekle()  # sonradan kurulan paketler (KlinikKoc\.paketler)
    guncelleme_korumasi()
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
        if modul == "pip":
            return paketler.pip(kalan[2:])  # uv ile (kurulum/paketler.py)
        if modul in ("venv", "ensurepip"):
            return paketler.gercek_python(modul, kalan[2:])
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


def kurulum_ayari():
    """Kurulum sihirbazıyla (Inno Setup, kurulum/klinikkoc.iss) kurulduysa programın yanındaki kurulum.json:
    {"tur": "ogretmen"|"ogrenci"}. Bu "kurulu program" kipidir: program Program Files'ta durur, KlinikKoç'un
    dosyaları (dersler, paketler, modeller) kullanıcının %LOCALAPPDATA%\\KlinikKoc klasöründe. Değilse None."""
    yol = os.path.join(os.path.dirname(_kendi_yeri()), "kurulum.json")
    try:
        import json
        with open(yol, encoding="utf-8-sig") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return None


def _istenen_tur():
    a = kurulum_ayari()
    if a and a.get("tur") in TUR_ADI:
        return a["tur"]
    return _tur(_gomulu_klasor())


def _taban():
    if os.environ.get("KLINIK_KOC_TABAN"):  # deneme için
        return os.environ["KLINIK_KOC_TABAN"]
    eski = os.environ.get("KLINIK_KOC_ESKI_YER") or (  # deneme: gerçek C:\KlinikKoc'a dokunulmasın
        r"C:\KlinikKoc" if WIN else os.path.join(os.path.expanduser("~"), "KlinikKoc"))
    if kurulum_ayari() is not None and WIN:
        # Kurulu program: kullanıcının yazabildiği yer. Daha önce C:\KlinikKoc'a aynı sürüm kurulduysa o kullanılır.
        if os.path.isfile(os.path.join(eski, IMZA)) and _tur(eski) == _istenen_tur():
            return eski
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "KlinikKoc")
    return eski


def _hedef():
    """Kurulum yeri: C:\\KlinikKoc (Mac: ~/KlinikKoc; sihirbazla kurulduysa %LOCALAPPDATA%\\KlinikKoc). Orada ÖTEKİ
    sürüm (öğretmen/öğrenci) kuruluysa ona dokunulmaz, bu sürüm yanına kurulur: …-Ogrenci ya da …-Ogretmen."""
    if os.environ.get("KLINIK_KOC_KURULUM_YERI"):
        return os.environ["KLINIK_KOC_KURULUM_YERI"]
    taban = _taban()
    tur = _istenen_tur()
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
        if _istenen_tur() == "ogrenci" and _tur(hedef) != "ogrenci":
            # Sihirbazda "öğrenci" seçildi, program öğretmen kopyasını taşıyor: öğrenci ZIP'iyle aynı kural.
            sys.path.insert(0, os.path.join(hedef, "tools"))
            import surum
            surum.ogrenci_surumu_yap(hedef)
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
    if kurulum_ayari() is not None:
        # Sihirbazla kuruldu: program Program Files'ta kalır (Claude ve kısayollar onu kullanır), kopyalanmaz.
        guncelleme.program_surumu_yaz(kok, _surum(_gomulu_klasor()))
        return sys.executable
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
            try:
                shutil.copy2(kaynak, hedef)
            except PermissionError:
                # Kurulu program çalışıyor (ör. Claude'un MCP sunucusu): üstüne yazılamaz ama adı değiştirilebilir.
                # Eskisi .eski olur (sonraki açılışta silinir), yenisi yerine konur; Claude yeniden başlayınca yeniyi kullanır.
                eski = hedef + ".eski"
                guncelleme.eskileri_temizle(kok)
                os.replace(hedef, eski)
                try:
                    shutil.copy2(kaynak, hedef)
                except BaseException:
                    os.replace(eski, hedef)
                    raise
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
    """Windows masaüstüne kısayol (bir kez; hata olursa geçilir). Sihirbazla kurulduysa kısayolları sihirbaz yapar."""
    if not WIN or kurulum_ayari() is not None:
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

    def paketleri(w):
        _PAKET_IS.append(__import__("threading").Thread(target=paket_kurulumu, args=(kok, _kurulu_exe(kok)),
                                                         daemon=True))
        _PAKET_IS[-1].start()

    return [("Güncellemeleri denetle", denetle), ("Ses ve dil paketlerini kur", paketleri), (None, None),
            ("KlinikKoç hakkında", hakkinda)]


def _kurulu_exe(kok):
    yol = (os.path.join(kok, AD + ".app", "Contents", "MacOS", AD) if MAC else os.path.join(kok, AD + ".exe"))
    return yol if (DONMUS and os.path.isfile(yol)) else sys.executable


def _sor(metin):
    """Evet/Hayır sorusu (Windows kutusu, Mac iletişim kutusu)."""
    if WIN and DONMUS:
        import ctypes
        return ctypes.windll.user32.MessageBoxW(None, metin, "KlinikKoç", 0x4 | 0x20 | 0x40000) == 6
    if MAC and DONMUS:
        betik = ('button returned of (display dialog (system attribute "KK_METIN") with title "KlinikKoç" '
                 'buttons {"Hayır", "Evet"} default button "Evet")')
        r = subprocess.run(["osascript", "-e", betik], env=dict(os.environ, KK_METIN=metin), capture_output=True, text=True)
        return r.stdout.strip() == "Evet"
    return False


_PAKET_KILIT = __import__("threading").Lock()
_PAKET_IS = []  # ilk kurulumdaki paket kurulumu: pencere kapansa da bitmesi beklenir


def _paket_ayar_yolu(kok):
    return os.path.join(kok, ".pencere", "paketler.json")


def paket_sorulmali(kok):
    """Ses paketleri kurulu değilse ve açılışta sorulduğunda "Hayır" denmediyse True (var olan kurulumlar da sorulur)."""
    try:
        if paketler.durum(kok)["piper"]:
            return False
        import json
        with open(_paket_ayar_yolu(kok), encoding="utf-8") as f:
            return not json.load(f).get("reddedildi")
    except (OSError, ValueError):
        return True


def paket_kurulumu(kok, exe, sorarak=True, otomatik=False):
    """KUR'un ses ve dil adımları (kurulum/paketler.py). İlk kurulumda ve menüden; arka planda çalışır."""
    if not _PAKET_KILIT.acquire(blocking=False):
        uyar("Ses ve dil paketleri zaten kuruluyor; bitince haber verilecek.")
        return None
    try:
        yanit = os.environ.get("KLINIK_KOC_PAKET_YANIT")  # deneme: hayir | temel | hepsi
        if yanit is not None:
            temel, pocket = yanit in ("temel", "hepsi"), yanit == "hepsi"
        else:
            temel = _sor("Türkçe ses ve dil paketleri kurulsun mu?\n\nPiper Türkçe sesi, PDF okuma, anlam araması ve "
                         "sesle yazma (Duyu). Bir kez iner (~500 MB); KlinikKoç bu sırada kullanılabilir.\n\nSonra da "
                         "kurabilirsiniz: KlinikKoç menüsü › Ses ve dil paketlerini kur.")
            pocket = temel and _sor("Doğal Türkçe ses (Pocket) de kurulsun mu?\n\nDaha doğal kadın ve erkek sesleri. "
                                    "~1,5 GB daha iner. Kurulmazsa tahta Piper sesiyle konuşur.")
        if not temel:
            if otomatik:  # açılışta bir daha sorulmaz; menüden kurulabilir
                import json
                os.makedirs(os.path.dirname(_paket_ayar_yolu(kok)), exist_ok=True)
                with open(_paket_ayar_yolu(kok), "w", encoding="utf-8") as f:
                    json.dump({"reddedildi": True}, f)
            return None
        if yanit is None:
            uyar("Ses ve dil paketleri arka planda kuruluyor. Bitince haber verilecek.\n\nAyrıntılar: %s"
                 % os.path.join(kok, ".pencere", "paket-kurulumu.log"))
        sonuc = paketler.paketleri_kur(kok, exe, pocket=pocket)
        satirlar = ["%s %s" % ("✓" if ok else "✗", ad) for ad, ok in sonuc]
        uyar("Ses ve dil paketleri:\n\n%s\n\nYeni sesler KlinikKoç'u kapatıp açınca kullanılır.%s" % (
            "\n".join(satirlar), "" if all(ok for _, ok in sonuc) else
            "\n\nKurulamayanlar için internet bağlantısını denetleyip menüden yeniden deneyin. Ayrıntılar: "
            + os.path.join(kok, ".pencere", "paket-kurulumu.log")))
        return sonuc
    finally:
        _PAKET_KILIT.release()


def ac():
    yeni = not os.path.isfile(os.path.join(_hedef(), IMZA))
    kok = klasoru_hazirla()
    os.environ["KLINIK_KOC_KOK"] = kok
    exe = programi_kopyala(kok)
    python_isaretle(kok, exe)
    print("KlinikKoç klasörü: %s" % kok)
    print("Claude masaüstü uygulamasına KlinikKoç araçları ekleniyor...")
    eklendi = calistir(exe, kok, "tahta-mcp.py", "--kur") == 0
    kisayol_olustur(exe, kok)
    if not eklendi:
        uyar("KlinikKoç Claude'a eklenemedi (Claude masaüstü uygulaması kurulu mu?). KlinikKoç yine açılıyor; "
             "Claude'u kurduktan sonra bu programı yeniden çalıştırın.")
    elif yeni and kurulum_ayari() is None:  # sihirbazla kurulduysa bunu sihirbazın son sayfası söyler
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
        if yeni or os.environ.get("KLINIK_KOC_PAKET_YANIT") or paket_sorulmali(kok):
            # İlk kurulumda ses ve dil paketlerini sorar ve arka planda kurar (KUR betiğinin yaptığı gibi).
            _PAKET_IS.append(__import__("threading").Thread(target=paket_kurulumu, args=(kok, exe),
                                                             kwargs={"otomatik": True}, daemon=True))
            _PAKET_IS[-1].start()
    if pencere and pencere.kullanilabilir():
        try:
            kod = pencere.ac("http://localhost:8810/ana.html", kok, exe, menu=menu_islevleri(kok))
            for t in _PAKET_IS:  # pencere kapandı ama paket kurulumu sürüyor: bitmesi beklenir (sonda kutu çıkar)
                t.join()
            return kod
        except pencere.OtekiSurumAcik as e:
            raise SystemExit("KlinikKoç'un öteki sürümü açık (%s). İkisi aynı anda açılamaz: önce o pencereyi kapatın, "
                             "sonra bunu yeniden açın." % e)
        except Exception as e:
            traceback.print_exc()
            uyar("KlinikKoç penceresi açılamadı (%s); tarayıcıda açılıyor." % e)
    if _ayni(exe, sys.executable) or not DONMUS:
        return python_gibi([os.path.join(kok, "tools", "sunucu.py"), "--sayfa", "ana.html"])
    return calistir(exe, kok, "sunucu.py", "--sayfa", "ana.html")


def kurulum_hazirla(secilen, ciktiya=False):
    """Kurulum sihirbazının son adımı (kurulumu yapan kullanıcı olarak çalışır): KlinikKoç klasörünü hazırlar,
    Claude'a ekler, seçilen ses ve dil paketlerini ilerleme penceresinde kurar. Kurulumu hiçbir zaman düşürmez."""
    import json
    kok = klasoru_hazirla()
    os.environ["KLINIK_KOC_KOK"] = kok
    exe = sys.executable
    python_isaretle(kok, exe)
    guncelleme.program_surumu_yaz(kok, _surum(_gomulu_klasor()))
    calistir(exe, kok, "tahta-mcp.py", "--kur")
    if secilen == ["atla"]:  # sessiz güncelleme: paketlere dokunulmaz (kuruluysa yerinde kalır)
        return 0
    secilen = [x for x in secilen if x in {k for k, _, _ in paketler.ADIMLAR}]
    if not secilen:
        os.makedirs(os.path.dirname(_paket_ayar_yolu(kok)), exist_ok=True)
        with open(_paket_ayar_yolu(kok), "w", encoding="utf-8") as f:
            json.dump({"reddedildi": True}, f)  # açılışta sorulmaz; Yardım menüsünden kurulabilir
        return 0
    adlar = paketler.adim_adlari(secilen)
    if ciktiya:
        print("### klasor %s" % kok, flush=True)
        # Kurulum sihirbazı çıktıyı okuyup kendi sayfasında gösterir ("### i/n ad" satırları ilerleme çubuğunu sürer).
        sonuc = paketler.paketleri_kur(kok, exe, secilen=secilen, ciktiya=True)
        print("### bitti %d/%d" % (sum(ok for _, ok in sonuc), len(sonuc)), flush=True)
        for ad, ok in sonuc:
            print("%s %s" % ("✓" if ok else "✗", ad), flush=True)
        return 0

    def is_(ilerle):
        sonuc = paketler.paketleri_kur(kok, exe, secilen=secilen, ilerle=ilerle)
        if all(ok for _, ok in sonuc):
            return sonuc, "Hepsi kuruldu. Bu pencereyi kapatıp kurulumu bitirin."
        return sonuc, ("Bazıları kurulamadı (internet bağlantısını denetleyin). KlinikKoç yine çalışır; eksikleri "
                       "sonra Yardım › Ses ve dil paketlerini kur ile kurabilirsiniz.")
    try:
        pencere.ilerleme_penceresi("KlinikKoç: ses ve dil paketleri",
                                   "İndiriliyor ve kuruluyor. İnternet hızına göre birkaç dakika sürebilir.", adlar, is_)
    except Exception:
        traceback.print_exc()
        paketler.paketleri_kur(kok, exe, secilen=secilen)  # pencere açılamazsa sessizce
    return 0


PAKET_KLASORLERI = (".paketler", ".uv", ".python", ".ses-ortami", ".modeller", os.path.join("tools", ".sesler"), ".pencere")


def _surecleri_kapat(exe):
    """Bu programla çalışan öteki süreçleri (KlinikKoç penceresi, sunucu, Claude'un MCP sunucusu) kapatır; yoksa
    kaldırma, kullanılan dosyaları silemez. Kendisi ve kendi üst süreci (tek dosya başlatıcısı) hariç."""
    if not WIN:
        return
    haric = "%d,%d" % (os.getpid(), os.getppid())
    ps = ("$h=@(%s); Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and "
          "($_.ExecutablePath -ieq $env:KK_EXE) -and ($h -notcontains $_.ProcessId) } | "
          "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; $_.ProcessId }" % haric)
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], env=dict(os.environ, KK_EXE=exe),
                       capture_output=True, text=True, creationflags=0x08000000)
    kapanan = r.stdout.split()
    print("Kapatılan KlinikKoç süreçleri: %s" % (", ".join(kapanan) or "yok"))
    if kapanan:
        import time
        time.sleep(1.5)


def _claude_kaydini_kaldir(exe):
    """Claude ayarındaki klinik-koc girdisini, yalnız BU programı gösteriyorsa kaldırır (başka bir KlinikKoç
    kurulumunun kaydına dokunmaz). Programın içindeki kopya kullanılır: KlinikKoç klasörü silinmiş olsa da çalışır."""
    import json
    sys.path.insert(0, os.path.join(_gomulu_klasor(), "tools"))
    try:
        import claude_ayari
    except Exception as e:
        print("Claude ayarı okunamadı: %s" % e)
        return
    for yol in claude_ayari.ayar_dosyalari():
        try:
            with open(yol, encoding="utf-8-sig") as f:
                g = (json.load(f).get("mcpServers") or {}).get(claude_ayari.AD) or {}
        except (OSError, ValueError):
            continue
        if g and _ayni(str(g.get("command") or ""), exe):
            claude_ayari.ayara_yaz(yol, kaldir=True)
            print("Claude kaydı kaldırıldı: %s" % yol)
        elif g:
            print("Claude kaydı başka bir KlinikKoç'u gösteriyor, dokunulmadı: %s" % g.get("command"))


def kaldirma_hazirla(sil=""):
    r"""Kaldırma sihirbazı çağırır (program dosyaları silinmeden önce): çalışan KlinikKoç süreçlerini kapatır,
    Claude'daki klinik-koc kaydını (bu programı gösteriyorsa) kaldırır; sil="paketler" indirilen ses ve dil
    paketlerini, sil="veri" KlinikKoç klasörünü (dersler dahil) ve kayıtları da siler. Yalnız sihirbazın kullandığı
    yerlere dokunur (%LOCALAPPDATA%\KlinikKoc…, %APPDATA%\KlinikKoc); elle kurulmuş C:\KlinikKoc'a hiç dokunmaz.
    Her adım çıktıya yazılır (kaldırıcı günlüğe alır); hiçbir hata kaldırmayı durdurmaz."""
    exe = os.path.abspath(sys.executable)
    print("Kaldırma: program %s, sil=%r" % (exe, sil))
    for ad, f in (("süreçler", lambda: _surecleri_kapat(exe)), ("Claude kaydı", lambda: _claude_kaydini_kaldir(exe))):
        try:
            f()
        except Exception as e:
            print("%s: %s" % (ad, e))
    if not sil:
        return 0
    yerel = os.environ.get("LOCALAPPDATA") or ""
    koklar = [os.path.join(yerel, ad) for ad in ("KlinikKoc", "KlinikKoc-Ogrenci", "KlinikKoc-Ogretmen")] if yerel else []
    koklar = [k for k in koklar if os.path.isdir(k)]
    sys.path.insert(0, os.path.join(_gomulu_klasor(), "tools"))
    try:
        import veri_yeri
        veri = veri_yeri.veri_kok()
    except Exception:
        veri = None
    for k in koklar:
        hedefler = [k] if sil == "veri" else [os.path.join(k, d) for d in PAKET_KLASORLERI]
        for h in hedefler:
            if os.path.exists(h):
                shutil.rmtree(h, ignore_errors=True)
                print("%s: %s" % ("Silinemedi" if os.path.exists(h) else "Silindi", h))
    if veri:
        h = veri if sil == "veri" else os.path.join(veri, "duyu")
        if os.path.exists(h):
            shutil.rmtree(h, ignore_errors=True)
            print("%s: %s" % ("Silinemedi" if os.path.exists(h) else "Silindi", h))
    return 0
    veri = None
    if koklar:
        sys.path.insert(0, os.path.join(koklar[0], "tools"))
        try:
            import veri_yeri
            veri = veri_yeri.veri_kok()
        except Exception:
            veri = None
    for k in koklar:
        if sil == "veri":
            shutil.rmtree(k, ignore_errors=True)
        else:
            for d in PAKET_KLASORLERI:
                shutil.rmtree(os.path.join(k, d), ignore_errors=True)
    if veri and os.path.isdir(veri):
        shutil.rmtree(veri if sil == "veri" else os.path.join(veri, "duyu"), ignore_errors=True)
    return 0


def _mac_gunluk():
    """Mac'te .app çift tıklanınca terminal yoktur: çıktı ~/KlinikKoc-kurulum.log dosyasına yazılır."""
    if sys.stdout is None or (MAC and DONMUS and not sys.stdout.isatty()):
        f = open(os.path.join(os.path.expanduser("~"), "KlinikKoc-kurulum.log"), "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = f


def main():
    argv = sys.argv[1:]
    if kurulum_ayari() is not None:
        os.environ["KLINIK_KOC_KURULU"] = "1"  # alt süreçler ve güncelleme de bilsin
    if MAC:
        # Finder bazen "-psn_0_12345" ekler.
        argv = [a for a in argv if not a.startswith("-psn_")]
    if argv[:1] == ["--kurulum-hazirla"]:
        ciktiya = "--ciktiya" in argv
        if not ciktiya:
            _mac_gunluk()
        else:
            try:
                sys.stdout.reconfigure(line_buffering=True)
            except Exception:
                pass
        if ciktiya:
            os.environ["KLINIK_KOC_CIKTIYA"] = "1"
        konsolsuz_alt_surecler()
        return kurulum_hazirla([x for x in (argv[1] if len(argv) > 1 else "").split(",") if x], ciktiya=ciktiya)
    if argv[:1] == ["--kaldirma-hazirla"]:
        try:
            sys.stdout.reconfigure(line_buffering=True)
        except Exception:
            pass
        return kaldirma_hazirla(argv[1] if len(argv) > 1 else "")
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

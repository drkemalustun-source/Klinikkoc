"""KlinikKoç'un kendi masaüstü penceresi (tarayıcı yerine): pywebview ile yerel sunucuyu gömülü pencerede gösterir.

Windows'ta Microsoft Edge WebView2'yi (Windows 10/11'de hazır gelir), Mac'te sistemin WebKit'ini kullanır.
- Sunucu açık değilse pencere onu kendisi başlatır ve pencere kapanınca kapatır. Sunucuyu başka biri (ör. Claude)
  başlattıysa ona dokunmaz.
- Program açıkken KlinikKoç'un kodu bir sayfa açmak isterse (webbrowser.open, ör. Claude "tahtayı aç" dediğinde)
  sayfa tarayıcı yerine bu pencerede açılır: kurulum/klinikkoc.py, Python yerine geçerken webbrowser.open'ı
  buraya yönlendirir. Pencere açık değilse yeni pencere açılır. Başka sitelerin adresleri tarayıcıda açılır.
- Pencereler arası iletişim: açık pencere 127.0.0.1:8811'de yalnız "/ac?adres=..." isteğini dinler (yalnız
  KlinikKoç'un kendi adreslerini kabul eder).
pywebview yoksa (ya da pencere açılamazsa) çağıran tarayıcıya döner.
"""
import http.server
import importlib.util
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

PORT = 8810
KONTROL = 8811
WIN = os.name == "nt"
_ASIL_AC = webbrowser.open


def _yanit(adres, zaman=1.0):
    try:
        with urllib.request.urlopen(adres, timeout=zaman) as y:
            return y.status == 200
    except Exception:
        return False


def sunucu_acik():
    return _yanit("http://127.0.0.1:%d/ana.html" % PORT)


def yerel_mi(adres):
    try:
        p = urllib.parse.urlsplit(adres)
        return p.scheme == "http" and p.hostname in ("localhost", "127.0.0.1") and (p.port or 80) == PORT
    except ValueError:
        return False


class OtekiSurumAcik(Exception):
    """Açık pencere başka bir KlinikKoç klasörüne (ör. öteki sürüme: öğretmen/öğrenci) ait."""


def _ayni_klasor(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def pencereye_gonder(adres, kok=None):
    """Açık bir KlinikKoç penceresi varsa adresi orada açar. Döner: açıldı mı.
    kok verilirse ve açık pencere başka bir KlinikKoç klasörününse OtekiSurumAcik yükselir (adres açılmaz)."""
    q = {"adres": adres}
    if kok:
        q["kok"] = kok
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/ac?%s" % (KONTROL, urllib.parse.urlencode(q)), timeout=3) as y:
            return y.status == 200
    except urllib.error.HTTPError as e:
        if e.code == 409:
            raise OtekiSurumAcik(e.read().decode("utf-8", "replace"))
        return False
    except Exception:
        return False


def kullanilabilir():
    try:
        return importlib.util.find_spec("webview") is not None
    except (ImportError, ValueError):
        return False


def _ayri_baslat(arg, cwd=None):
    """Çağıranla birlikte kapanmayan bağımsız süreç (Claude kapansa da pencere açık kalır)."""
    bos = subprocess.DEVNULL
    if not WIN:
        return subprocess.Popen(arg, cwd=cwd, start_new_session=True, stdin=bos, stdout=bos, stderr=bos)
    bayrak = 0x00000008 | 0x00000200 | 0x01000000  # DETACHED_PROCESS | NEW_PROCESS_GROUP | BREAKAWAY_FROM_JOB
    try:
        return subprocess.Popen(arg, cwd=cwd, creationflags=bayrak, stdin=bos, stdout=bos, stderr=bos)
    except OSError:
        pass
    # Tek dosya programı (PyInstaller) çocuklarını bir "iş nesnesine" koyar ve ayrılmaya izin vermez: çağıran
    # (ör. tahta-mcp.py'yi çalıştıran program) kapanınca pencere de kapanırdı. Süreci Windows'un kendisine (WMI)
    # başlattırırız; böylece hiçbir iş nesnesine bağlı olmaz.
    komut = subprocess.list2cmdline(arg)
    ps = ("$r=Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine=$env:KK_KOMUT};"
          "exit $r.ReturnValue")
    kod = subprocess.call(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                          env=dict(os.environ, KK_KOMUT=komut), stdin=bos, stdout=bos, stderr=bos,
                          creationflags=0x08000000)
    return kod == 0


def tarayiciyi_yonlendir():
    """webbrowser.open'ı KlinikKoç penceresine yönlendirir (yalnız localhost:8810 adresleri)."""
    if not getattr(sys, "frozen", False) or not kullanilabilir():
        return

    def ac(adres, new=0, autoraise=True):
        if yerel_mi(adres):
            if pencereye_gonder(adres):
                return True
            if _ayri_baslat([sys.executable, "--pencere", adres]):
                return True
        return _ASIL_AC(adres, new, autoraise)

    webbrowser.open = ac
    webbrowser.open_new = lambda adres: ac(adres, 1)
    webbrowser.open_new_tab = lambda adres: ac(adres, 2)


class _Kontrol(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        adres = (q.get("adres") or [""])[0]
        if not self.path.startswith("/ac?") or not yerel_mi(adres):
            self.send_response(400)
            self.end_headers()
            return
        kok = (q.get("kok") or [""])[0]
        if kok and self.server.kok and not _ayni_klasor(kok, self.server.kok):
            govde = self.server.kok.encode("utf-8")
            self.send_response(409)
            self.send_header("Content-Length", str(len(govde)))
            self.end_headers()
            self.wfile.write(govde)
            return
        w = self.server.pencere
        try:
            w.load_url(adres)
            w.restore()  # simge durumundaysa geri getir (on_top burada GUI'yi kilitliyor; kullanılmaz)
            w.show()
        except Exception:
            pass
        self.send_response(200)
        self.end_headers()

    def log_message(self, *a):
        pass


def _kontrol_baslat(w, kok=None):
    try:
        k = http.server.ThreadingHTTPServer(("127.0.0.1", KONTROL), _Kontrol)
    except OSError:
        return None
    k.pencere = w
    k.kok = kok
    threading.Thread(target=k.serve_forever, daemon=True).start()
    return k


def _sunucu_baslat(exe, kok):
    arg = [exe, os.path.join(kok, "tools", "sunucu.py"), "--acma"]
    bos = subprocess.DEVNULL
    if WIN:
        s = subprocess.Popen(arg, cwd=kok, creationflags=0x08000000, stdin=bos, stdout=bos, stderr=bos)  # CREATE_NO_WINDOW
    else:
        s = subprocess.Popen(arg, cwd=kok, start_new_session=True, stdin=bos, stdout=bos, stderr=bos)
    son = time.time() + 90
    while not sunucu_acik():
        if s.poll() is not None:
            raise RuntimeError("KlinikKoç sunucusu açılamadı (çıkış kodu %s)." % s.returncode)
        if time.time() > son:
            _kapat(s)
            raise RuntimeError("KlinikKoç sunucusu 90 saniyede açılmadı.")
        time.sleep(0.3)
    return s


def _kapat(s):
    if s.poll() is not None:
        return
    if WIN:
        subprocess.call(["taskkill", "/T", "/F", "/PID", str(s.pid)], stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, creationflags=0x08000000)
    else:
        try:
            os.killpg(s.pid, signal.SIGTERM)
        except OSError:
            pass
    try:
        s.wait(10)
    except Exception:
        pass


def _menu(w, islevler):
    """islevler: [(başlık, işlev(pencere))]. pywebview menü işlevlerini kendi iş parçacığında çağırır."""
    from webview.menu import Menu, MenuAction

    return [Menu("KlinikKoç", [MenuAction(ad, (lambda f=f: f(w))) for ad, f in islevler])]


def ac(adres, kok, exe, menu=None):
    """Adresi KlinikKoç penceresinde açar; pencere kapanana kadar bekler. Döner: 0.
    menu: [(başlık, işlev(pencere))]: pencerenin üstündeki "KlinikKoç" menüsü (ör. Güncellemeleri denetle)."""
    if pencereye_gonder(adres, kok):
        return 0
    import webview

    sunucu = None if sunucu_acik() else _sunucu_baslat(exe, kok)
    try:
        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    except Exception:
        pass
    w = webview.create_window("KlinikKoç", adres, width=1280, height=860, min_size=(900, 600))
    if menu:
        w.menu = _menu(w, menu)  # pencere webview.start'ta oluşurken okunur
    kontrol = _kontrol_baslat(w, kok)
    try:
        # private_mode=False: sayfaların yerel verisi (localStorage) açılışlar arasında korunur.
        webview.start(private_mode=False, storage_path=os.path.join(kok, ".pencere"))
    finally:
        if kontrol:
            kontrol.shutdown()
        if sunucu:
            _kapat(sunucu)
    return 0

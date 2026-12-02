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
    from webview.menu import Menu, MenuAction, MenuSeparator

    ogeler = []
    for ad, f in islevler:
        if ad is None:
            ogeler.append(MenuSeparator())
        else:
            ogeler.append(MenuAction(ad, (lambda f=f: f(w))))
    return [Menu("Yardım", ogeler)]


def _yerel_menu(w, islevler):
    """Windows: başlık çubuğunun hemen altında standart (Win32) menü çubuğu: "Yardım". pywebview'in kendi menüsü
    (WinForms ToolStrip) yüksek DPI'da açılır listeyi kırpıyor; standart menüyü Windows kendisi çizer."""
    try:
        w.events.shown.wait(30)
        import clr  # noqa: F401  (pywebview zaten yükler)
        from System import Action, EventHandler
        from System.Windows.Forms import MainMenu, MenuItem
        form = w.native

        def kur():
            ana = MainMenu()
            yardim = MenuItem("Yardım")
            for ad, f in islevler:
                mi = MenuItem("-" if ad is None else ad)
                if ad is not None:
                    mi.Click += EventHandler(lambda s, e, f=f: threading.Thread(target=f, args=(w,), daemon=True).start())
                yardim.MenuItems.Add(mi)
            ana.MenuItems.Add(yardim)
            form.Menu = ana
        form.Invoke(Action(kur))
    except Exception as e:  # menü olmasa da pencere çalışır
        print("Menü kurulamadı: %s" % e)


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
    if menu and not WIN:
        w.menu = _menu(w, menu)  # Mac: uygulama menüsü (pencere webview.start'ta oluşurken okunur)
    kontrol = _kontrol_baslat(w, kok)
    try:
        # private_mode=False: sayfaların yerel verisi (localStorage) açılışlar arasında korunur.
        webview.start(_yerel_menu if (menu and WIN) else None, (w, menu) if (menu and WIN) else None,
                      private_mode=False, storage_path=os.path.join(kok, ".pencere"))
    finally:
        if kontrol:
            kontrol.shutdown()
        if sunucu:
            _kapat(sunucu)
    return 0


_ILERLEME_HTML = """<!doctype html><html lang="tr"><head><meta charset="utf-8"><style>
body{font:15px 'Segoe UI',system-ui,sans-serif;background:#f4efe6;color:#1d2a44;margin:0;padding:22px 26px}
h1{font-size:19px;margin:0 0 6px}p{margin:0 0 16px;color:#556}
ul{list-style:none;padding:0;margin:0 0 18px}li{display:flex;gap:10px;align-items:center;padding:7px 0;border-bottom:1px solid #e2dacb}
.i{width:20px;text-align:center;font-weight:700}.suruyor .i{color:#e06826}.tamam .i{color:#2e7d4f}.hata .i{color:#b3261e}
.alt{font-size:13px;color:#667;min-height:18px}
button{font:inherit;padding:8px 22px;border:0;border-radius:8px;background:#2a3f8f;color:#fff;cursor:pointer}
button:disabled{background:#aab;cursor:default}
</style></head><body><h1>__BASLIK__</h1><p>__ACIKLAMA__</p><ul id="l"></ul><div class="alt" id="alt"></div>
<div style="text-align:right;margin-top:12px"><button id="k" disabled onclick="pywebview.api.kapat()">Kapat</button></div>
<script>
const adlar = __ADLAR__;
const l = document.getElementById('l');
adlar.forEach((a,i)=>{const li=document.createElement('li');li.id='a'+i;li.innerHTML='<span class="i">○</span><span></span>';li.lastChild.textContent=a;l.appendChild(li);});
function g(i,d){const li=document.getElementById('a'+i);li.className=d;li.firstChild.textContent={suruyor:'⏳',tamam:'✓',hata:'✗'}[d]||'○';}
function bitti(m){document.getElementById('alt').textContent=m;document.getElementById('k').disabled=false;}
</script></body></html>"""


def ilerleme_penceresi(baslik, aciklama, adlar, is_):
    """Küçük bir KlinikKoç penceresinde adımların ilerlemesini gösterir (kurulum sihirbazının indirme adımı).
    is_(ilerle) çalıştırılır; ilerle(sıra, "suruyor"|"tamam"|"hata"). Döner: is_'in sonucu ve kapanış iletisi."""
    import html
    import json
    import webview

    sayfa = (_ILERLEME_HTML.replace("__BASLIK__", html.escape(baslik)).replace("__ACIKLAMA__", html.escape(aciklama))
             .replace("__ADLAR__", json.dumps(adlar, ensure_ascii=False)))
    sonuc = {}

    class Api:
        def kapat(self):
            pencere.destroy()

    pencere = webview.create_window(baslik, html=sayfa, width=600, height=150 + 42 * len(adlar), resizable=False,
                                    js_api=Api())

    def calis():
        pencere.events.loaded.wait(30)

        def ilerle(i, durum):
            try:
                pencere.evaluate_js("g(%d, %s)" % (i, json.dumps(durum)))
            except Exception:
                pass
        try:
            sonuc["r"] = is_(ilerle)
            ileti = sonuc["r"][1] if isinstance(sonuc["r"], tuple) else "Bitti."
        except Exception as e:
            sonuc["r"], ileti = None, "Hata: %s" % e
        try:
            pencere.evaluate_js("bitti(%s)" % json.dumps(ileti, ensure_ascii=False))
        except Exception:
            pass
        if os.environ.get("KLINIK_KOC_SESSIZ"):  # deneme: kendiliğinden kapan
            pencere.destroy()

    webview.start(calis, private_mode=True)
    return sonuc.get("r")

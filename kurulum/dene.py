"""Derlenen kurulum dosyasını yalıtılmış bir ortamda dener (CI'da ve elle).

  python kurulum/dene.py kurulum/derleme/dist/KlinikKoc.exe        (Windows)
  python kurulum/dene.py kurulum/derleme/dist/KlinikKoc-mac.zip    (Mac)

Gerçek Claude ayarına, C:\\KlinikKoc'a ya da ev klasörüne dokunmaz: hepsi geçici bir klasöre yönlendirilir.
Denenen: 1) program Python yerine geçiyor mu, 2) çift tıklama kurulumu klasörü açıp Claude ayarına "klinik-koc"u
yazıyor ve sunucuyu (8810) başlatıyor mu, 3) kurulan program MCP sunucusu olarak Claude'a yanıt veriyor mu,
4) KlinikKoç penceresi açılıyor ve Claude'un açtığı sayfalar oraya gidiyor mu, 5) pencere kapanınca sunucu kapanıyor mu.
8810 kapısı boş olmalı (açık bir KlinikKoç varsa önce kapatın).
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

WIN = os.name == "nt"
MAC = sys.platform == "darwin"


def program(yol, gecici):
    if yol.endswith(".zip"):
        subprocess.check_call(["ditto", "-x", "-k", yol, gecici])
        return os.path.join(gecici, "KlinikKoc.app", "Contents", "MacOS", "KlinikKoc")
    hedef = os.path.join(gecici, os.path.basename(yol))
    shutil.copy2(yol, hedef)
    return hedef


def ortam(gecici):
    ev = os.path.join(gecici, "ev")
    o = dict(os.environ, HOME=ev, USERPROFILE=ev, KLINIK_KOC_KURULUM_YERI=os.path.join(gecici, "KlinikKoc"),
             BROWSER="true" if not WIN else "", KLINIK_KOC_SESSIZ="1",
             KLINIK_KOC_PAKET_YANIT="hayir",  # "ses paketleri kurulsun mu?" kutusu açılmasın (pencerenin yerine o kapanıyordu)
             KLINIK_KOC_ESKI_YER=os.path.join(gecici, "eski-yer"))  # gerçek C:\KlinikKoc'a dokunulmasın
    if WIN:
        o["APPDATA"] = os.path.join(gecici, "appdata")
        o["LOCALAPPDATA"] = os.path.join(gecici, "local")
        claude = os.path.join(o["APPDATA"], "Claude")
        os.makedirs(o["LOCALAPPDATA"], exist_ok=True)
    elif MAC:
        claude = os.path.join(ev, "Library", "Application Support", "Claude")
    else:
        o["XDG_CONFIG_HOME"] = os.path.join(ev, ".config")
        claude = os.path.join(o["XDG_CONFIG_HOME"], "Claude")
    os.makedirs(claude, exist_ok=True)
    os.makedirs(os.path.join(ev, "Desktop"), exist_ok=True)
    return o, os.path.join(claude, "claude_desktop_config.json")


def sunucu_bekle(sure=90):
    son = time.time() + sure
    while time.time() < son:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8810/ana.html", timeout=2) as y:
                if y.status == 200:
                    return True
        except Exception:
            time.sleep(1)
    return False


def durdur(p):
    if WIN:
        subprocess.call(["taskkill", "/T", "/F", "/PID", str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except OSError:
            pass
    try:
        p.wait(10)
    except Exception:
        pass


def mcp_dene(exe, betik, o):
    p = subprocess.Popen([exe, betik], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=o)

    def gonder(m):
        p.stdin.write((json.dumps(m) + "\n").encode())
        p.stdin.flush()

    def oku():
        while True:
            s = p.stdout.readline()
            if not s:
                raise SystemExit("MCP sunucusu kapandı:\n" + p.stderr.read().decode("utf-8", "replace")[-3000:])
            m = json.loads(s)
            if "id" in m:
                return m

    gonder({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "dene", "version": "1"}}})
    bilgi = oku()["result"]["serverInfo"]
    gonder({"jsonrpc": "2.0", "method": "notifications/initialized"})
    gonder({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    araclar = oku()["result"]["tools"]
    gonder({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "dersler", "arguments": {}}})
    sonuc = oku()
    p.stdin.close()
    p.wait(20)
    if "error" in sonuc:
        raise SystemExit("dersler aracı hata verdi: %s" % sonuc["error"])
    return bilgi, [a["name"] for a in araclar]


def _kontrol(adres):
    q = urllib.parse.urlencode({"adres": adres})
    try:
        with urllib.request.urlopen("http://127.0.0.1:8811/ac?" + q, timeout=5) as y:
            return y.status == 200
    except Exception:
        return False


def pencere_dene(exe, o, gecici, kur):
    """4) KlinikKoç penceresi açık mı, Claude'un açtığı sayfa pencereye gidiyor mu, pencere kapanınca sunucu kapanıyor mu.
    Pencere açılamayan ortamda (ör. ekransız CI) program tarayıcıya döner: bu adım uyarı verip geçer."""
    son = time.time() + 30
    while not _kontrol("http://localhost:8810/ana.html") and time.time() < son:
        time.sleep(1)
    if not _kontrol("http://localhost:8810/ana.html"):
        print("4) UYARI: KlinikKoç penceresi açılmadı (ekransız ortam?); program tarayıcıya döndü.")
        return
    betik = os.path.join(gecici, "ac.py")
    with open(betik, "w", encoding="utf-8") as f:
        f.write("import sys, webbrowser\nsys.exit(0 if webbrowser.open('http://localhost:8810/canli.html') else 1)\n")
    kod = subprocess.call([exe, betik], env=o, timeout=60)
    assert kod == 0, "webbrowser.open yönlendirilemedi"
    print("4) Pencere açık; KlinikKoç kodunun açtığı sayfa (webbrowser.open) pencereye gitti.")
    # Pencereyi kapat (zorlamadan: WM_CLOSE / SIGTERM) ve sunucunun da kapandığını gör.
    if WIN:
        # Kullanıcının kapat düğmesine basması gibi: pencereye WM_CLOSE (tek dosya programında pencere çocuk süreçtedir).
        ps = ("Get-Process KlinikKoc* | Where-Object { $_.MainWindowTitle -like 'KlinikKo*' } | "
              "ForEach-Object { $null = $_.CloseMainWindow() }")
        subprocess.call(["powershell", "-NoProfile", "-Command", ps], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        os.killpg(kur.pid, signal.SIGTERM)
    son = time.time() + 30
    while time.time() < son and _sunucu_yanitliyor():
        time.sleep(1)
    assert not _sunucu_yanitliyor(), "Pencere kapandı ama sunucu açık kaldı."
    print("5) Pencere kapanınca sunucu da kapandı.")


def _sunucu_yanitliyor():
    try:
        with urllib.request.urlopen("http://127.0.0.1:8810/ana.html", timeout=2):
            return True
    except Exception:
        return False


def main(yol):
    gecici = tempfile.mkdtemp(prefix="klinikkoc-dene-")
    exe = program(os.path.abspath(yol), gecici)
    o, ayar = ortam(gecici)

    cikti = subprocess.run([exe, "-X", "utf8", "-c", "import sys, json, sqlite3, http.server; print(sys.version)"],
                           env=o, capture_output=True, text=True, timeout=120)
    assert cikti.returncode == 0, cikti.stderr
    print("1) Python yerine geçiyor:", cikti.stdout.strip())

    kur = subprocess.Popen([exe], env=o, stdin=subprocess.DEVNULL, start_new_session=not WIN,
                           cwd=gecici, stdout=open(os.path.join(gecici, "kurulum.txt"), "w"), stderr=subprocess.STDOUT)
    try:
        if not sunucu_bekle():
            print(open(os.path.join(gecici, "kurulum.txt"), encoding="utf-8", errors="replace").read())
            raise SystemExit("Sunucu 8810'da açılmadı.")
        with open(ayar, encoding="utf-8") as f:
            girdi = json.load(f)["mcpServers"]["klinik-koc"]
        print("2) Kurulum: sunucu açık; Claude ayarı:", girdi["command"], girdi["args"])
        assert os.path.exists(girdi["command"]), girdi["command"]
        assert os.path.exists(girdi["args"][0]), girdi["args"][0]
        bilgi, adlar = mcp_dene(girdi["command"], girdi["args"][0], dict(o, **girdi.get("env", {})))
        print("3) MCP:", bilgi, "araç sayısı:", len(adlar))
        # Sürüm türü: dosya adında "Ogrenci" varsa öğrenci sürümü beklenir.
        kok = os.path.dirname(girdi["args"][0].rstrip("\\/")).rsplit(os.sep, 1)[0]
        ogrenci = "ogrenci" in os.path.basename(yol).lower()
        try:
            with open(os.path.join(kok, "SURUM-TURU"), encoding="utf-8") as f:
                tur = f.read().strip()
        except OSError:
            tur = "ogretmen"
        sihirbaz = os.path.exists(os.path.join(kok, "sihirbaz.html"))
        assert tur == ("ogrenci" if ogrenci else "ogretmen"), "Beklenmeyen sürüm türü: %s" % tur
        assert sihirbaz != ogrenci and ("sihirbaz_oku" in adlar) != ogrenci, "Öğretmen dosyaları/araçları yanlış"
        print("   Sürüm türü: %s (sihirbaz %s, öğretmen araçları %s)" % (
            tur, "var" if sihirbaz else "yok", "görünüyor" if "sihirbaz_oku" in adlar else "gizli"))
        pencere_dene(girdi["command"], o, gecici, kur)
    finally:
        durdur(kur)
    shutil.rmtree(gecici, ignore_errors=True)
    print("Tamam.")


if __name__ == "__main__":
    main(sys.argv[1])

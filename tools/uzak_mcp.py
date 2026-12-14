#!/usr/bin/env python3
"""KlinikKoç uzak MCP sunucusu (deneme: poc/hibrit-uygulama).

tools/tahta-mcp.py'yi DEĞİŞTİRMEDEN, stdio yerine HTTP üzerinden (MCP "Streamable HTTP", tek JSON yanıt) sunar.
Böylece claude.ai'de "özel bağlayıcı" (custom connector) olarak eklenebilir ve KlinikKoç artifact'ı (hibrit/)
aynı araçları `mcp` yeteneğiyle çağırabilir. Python tarafı (kayıt, arama, makale, ses, tahta kuyruğu) olduğu
gibi bu bilgisayarda/sunucuda çalışır.

Eklenen iki araç (yalnız artifact sayfası kullanır, Claude'a verilmez):
  kopru     tahta sayfasının /api/canli/... ve /api/duyu/... isteklerini yerel tools/sunucu.py'ye iletir
            (sayfanın kendi ağ erişimi olmadığı için). İkili yanıt (ör. ses wav) base64 döner.
  talimat   tahta-mcp.py'nin MCP 'instructions' metni (sample çağrısının ilk turu için).

Kullanım:
  python3 tools/uzak_mcp.py --anahtar GIZLI [--port 8820]
  → bağlayıcı adresi:  https://<tünel adresi>/mcp/GIZLI
Anahtar adresin içindedir: tek kullanıcılı deneme içindir. Gerçek kullanımda OAuth gerekir.
"""
import argparse
import base64
import http.server
import importlib.util
import itertools
import json
import os
import re
import secrets
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

BURASI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BURASI)


def _tahta_mcp_yukle():
    spec = importlib.util.spec_from_file_location("tahta_mcp", os.path.join(BURASI, "tahta-mcp.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


TM = _tahta_mcp_yukle()
# Uzak kipte tahta öğrencinin Claude uygulamasındaki artifact'tadır: sunucuda tarayıcı açılmaz.
TM.webbrowser.open = lambda *a, **k: False
# Bir araç çağrısı en çok bu kadar açık kalır (artifact'ta sayfa aracı 150 sn'de kesilir; bağlayıcı yanıtı da
# sınırlıdır). Uzun anlatım 'sürüyor' döner, Claude bekle(no) ile sürdürür.
BEKLEME_SN = int(os.environ.get("KLINIKKOC_BEKLEME_SN", "45"))
TM.bekleme_butcesi = lambda ilerleme_var: BEKLEME_SN

KOPRU_ARACI = {
    "name": "kopru",
    "description": "Yalnız KlinikKoç artifact sayfası içindir: tahtanın ve ana ekranın /api/... isteklerini ve "
                   "ders dosyalarını (dosya/lessons/...) yerel sunucuya iletir. Claude bu aracı kullanmaz.",
    "inputSchema": {"type": "object", "properties": {
        "yol": {"type": "string", "description": "ör. 'canli/al?son=3' ya da 'duyu/durum'"},
        "govde": {"description": "POST gövdesi (JSON); yoksa GET"},
        "govde_base64": {"type": "string", "description": "ikili POST gövdesi (ör. ses kaydı)"},
        "tur": {"type": "string", "description": "ikili gövdenin Content-Type'ı"},
        "parca": {"type": "object", "description": "büyük yükleme: {kimlik, sira, son}; son parçada istek gönderilir"}},
        "required": ["yol"]},
}
TALIMAT_ARACI = {
    "name": "talimat",
    "description": "KlinikKoç eğitmen talimatını (MCP instructions) döndürür. Artifact sayfası ilk turda kullanır.",
    "inputSchema": {"type": "object", "properties": {}},
}
EK_ARACLAR = {"kopru", "talimat"}


# Artifact sayfasının iletebileceği istekler. Merkezi sunucuda tehlikeli ya da anlamsız olanlar kapalı:
# program güncelleme/geri alma, ortak klasör ayarı, sunucuda klasör açma.
IZINLI_ONEKLER = ("canli/", "duyu/", "ana/", "makale/")
YASAK = {"ana/guncelle", "ana/geri_al", "ana/guncelleme_denetle", "ana/ortak_ayarla", "ana/ortak_kapat"}
# Statik dosyalar: yalnız ders klasörleri (görseller, ders.json, egitmen.json, katalog).
DOSYA_ONEKLERI = ("lessons/",)
PARCA_KLASORU = os.path.join(tempfile.gettempdir(), "klinikkoc-parcalar")
PARCA_SINIRI = 600 * 1024 * 1024


def _yol_denetle(yol):
    ad = yol.split("?")[0]
    if ".." in ad or "\\" in ad:
        raise ValueError("Geçersiz yol")
    if ad.startswith("dosya/"):
        if not ad[len("dosya/"):].startswith(DOSYA_ONEKLERI):
            raise ValueError("Yalnız ders dosyaları okunur")
        return TM.ADRES + "/" + yol[len("dosya/"):]
    if not ad.startswith(IZINLI_ONEKLER) or ad in YASAK or "klasor" in ad:
        raise ValueError("Bu istek uzak kipte kapalı: " + ad)
    return TM.ADRES + "/api/" + yol


def _parca_ekle(parca, veri):
    """Büyük yükleme (ders paketi, PDF) bağlayıcının girdi sınırını aşmasın diye parça parça gelir.
    Son parçada bütün gövde döner; öncekilerde None."""
    kimlik = re.sub(r"[^A-Za-z0-9_-]", "", str(parca.get("kimlik") or ""))[:64]
    if not kimlik:
        raise ValueError("parça kimliği yok")
    os.makedirs(PARCA_KLASORU, exist_ok=True)
    yol = os.path.join(PARCA_KLASORU, kimlik)
    sira = int(parca.get("sira") or 0)
    if sira == 0 and os.path.exists(yol):
        os.remove(yol)
    elif sira > 0 and not os.path.exists(yol):
        raise ValueError("önceki parçalar yok; yüklemeyi yeniden başlatın")
    with open(yol, "ab") as f:
        f.write(veri or b"")
    if os.path.getsize(yol) > PARCA_SINIRI:
        os.remove(yol)
        raise ValueError("Dosya çok büyük")
    if not parca.get("son"):
        return None
    with open(yol, "rb") as f:
        tum = f.read()
    os.remove(yol)
    return tum


def kopru(arg):
    yol = str(arg.get("yol") or "").lstrip("/")
    adres = _yol_denetle(yol)
    if not TM.sunucu_acik():
        TM.sunucuyu_baslat()
        for _ in range(30):
            time.sleep(0.5)
            if TM.sunucu_acik():
                break
    basliklar = {}
    veri = None
    if arg.get("govde_base64") is not None:
        veri = base64.b64decode(arg["govde_base64"])
        basliklar["Content-Type"] = arg.get("tur") or "application/octet-stream"
    elif "govde" in arg and arg["govde"] is not None:
        veri = json.dumps(arg["govde"], ensure_ascii=False).encode("utf-8")
        basliklar["Content-Type"] = "application/json"
    if arg.get("parca"):
        veri = _parca_ekle(arg["parca"], veri)
        if veri is None:
            icerik = {"durum": 202, "tur": "application/json", "json": {"parca": "alındı"}}
            return {"content": [{"type": "text", "text": json.dumps(icerik, ensure_ascii=False)}], "structuredContent": icerik}
    r = urllib.request.Request(adres, data=veri, headers=basliklar)
    try:
        with urllib.request.urlopen(r, timeout=120) as y:
            durum, tur, govde = y.status, y.headers.get("Content-Type", ""), y.read()
    except urllib.error.HTTPError as e:
        durum, tur, govde = e.code, e.headers.get("Content-Type", ""), e.read()
    if "json" in tur:
        try:
            icerik = {"durum": durum, "tur": tur, "json": json.loads(govde.decode("utf-8") or "null")}
        except ValueError:
            icerik = {"durum": durum, "tur": tur, "base64": base64.b64encode(govde).decode("ascii")}
    else:
        icerik = {"durum": durum, "tur": tur, "base64": base64.b64encode(govde).decode("ascii")}
    return {"content": [{"type": "text", "text": json.dumps({k: v for k, v in icerik.items() if k != "base64"},
                                                            ensure_ascii=False)}],
            "structuredContent": icerik}


def arac_cagir(no, p):
    """tahta-mcp.py'deki arac_cagir'in yanıtı stdout'a değil, çağırana döndüren eşi (teslim onayı dahil)."""
    ad = p.get("name")
    if ad == "kopru":
        return kopru(p.get("arguments") or {})
    if ad == "talimat":
        return {"content": [{"type": "text", "text": TM.TALIMAT}]}
    bas = time.time()
    c = {"bekleme": "%x-u%s" % (os.getpid(), no), "teslimler": [], "iptal": False, "araci": ad,
         "bitis": bas + BEKLEME_SN}
    TM._BAGLAM.c = c
    TM._arka_planda("etkin", zaman=2)
    try:
        if ad in TM.BEKLEMELI:
            sonuc = TM.isle({"jsonrpc": "2.0", "id": no, "method": "tools/call", "params": p})
        else:
            with TM._SIRALI:
                sonuc = TM.isle({"jsonrpc": "2.0", "id": no, "method": "tools/call", "params": p})
        basarisiz = isinstance(sonuc, dict) and sonuc.get("isError")
    except Exception:
        for t in c["teslimler"]:
            TM._arka_planda("teslim?no=%d&onay=0" % int(t))
        raise
    finally:
        TM._BAGLAM.c = None
    for t in c["teslimler"]:
        TM._arka_planda("teslim?no=%d&onay=%d" % (int(t), 0 if basarisiz else 1))
    return sonuc


_sayac = itertools.count(1)


def yanitla(m):
    """Tek JSON-RPC mesajı → yanıt (bildirimse None)."""
    yontem, no, p = m.get("method"), m.get("id"), m.get("params") or {}
    if no is None:
        return None
    try:
        if yontem == "tools/call":
            sonuc = arac_cagir("%s-%d" % (no, next(_sayac)), p)
        elif yontem == "tools/list":
            sonuc = {"tools": TM.araclar() + [KOPRU_ARACI, TALIMAT_ARACI]}
        else:
            sonuc = TM.isle(m)
        return {"jsonrpc": "2.0", "id": no, "result": sonuc}
    except NotImplementedError as e:
        return {"jsonrpc": "2.0", "id": no, "error": {"code": -32601, "message": "Yöntem yok: %s" % e}}
    except Exception as e:
        return {"jsonrpc": "2.0", "id": no, "error": {"code": -32603, "message": str(e)}}


class Isleyici(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    anahtar = ""

    def log_message(self, bicim, *args):
        sys.stderr.write("[uzak-mcp] %s\n" % (bicim % args))

    def _yetkili(self):
        yol = self.path.split("?", 1)[0].rstrip("/")
        if yol == "/mcp/" + self.anahtar:
            return True
        return self.headers.get("Authorization", "") == "Bearer " + self.anahtar and yol == "/mcp"

    def _gonder(self, kod, govde=b"", tur="application/json", ek=None):
        self.send_response(kod)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(govde)))
        for k, v in (ek or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(govde)

    def do_GET(self):
        if self.path.rstrip("/") in ("", "/saglik"):
            return self._gonder(200, b'{"durum":"ok","ad":"KlinikKo\\u00e7 uzak MCP"}')
        # Sunucudan istemciye akış (SSE) yok: yalnız POST yanıtları.
        return self._gonder(405, b'{"hata":"GET desteklenmiyor"}', ek={"Allow": "POST"})

    def do_DELETE(self):
        return self._gonder(200 if self._yetkili() else 404, b"{}")

    def do_POST(self):
        if not self._yetkili():
            return self._gonder(404, b'{"hata":"yok"}')
        try:
            uzunluk = int(self.headers.get("Content-Length") or 0)
            m = json.loads(self.rfile.read(uzunluk).decode("utf-8"))
        except Exception:
            return self._gonder(400, json.dumps({"jsonrpc": "2.0", "id": None, "error": {
                "code": -32700, "message": "Geçersiz JSON"}}).encode())
        ek = {}
        if isinstance(m, dict) and m.get("method") == "initialize":
            ek["Mcp-Session-Id"] = secrets.token_hex(12)
        if isinstance(m, list):
            yanit = [y for y in (yanitla(x) for x in m) if y is not None]
        else:
            yanit = yanitla(m)
        if yanit is None or yanit == []:
            return self._gonder(202, b"", ek=ek)
        return self._gonder(200, json.dumps(yanit, ensure_ascii=False).encode("utf-8"), ek=ek)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--port", type=int, default=int(os.environ.get("KLINIKKOC_UZAK_PORT", "8820")))
    a.add_argument("--adres", default="127.0.0.1", help="dinlenecek adres (tünel aynı bilgisayardaysa 127.0.0.1)")
    a.add_argument("--anahtar", default=os.environ.get("KLINIKKOC_ANAHTAR"))
    g = a.parse_args()
    if not g.anahtar:
        g.anahtar = secrets.token_urlsafe(18)
        print("Anahtar verilmedi, üretildi (her açılışta değişir; --anahtar ile sabitleyin).")
    Isleyici.anahtar = g.anahtar
    s = http.server.ThreadingHTTPServer((g.adres, g.port), Isleyici)
    s.daemon_threads = True
    print("KlinikKoç uzak MCP: http://%s:%d/mcp/%s" % (g.adres, g.port, g.anahtar))
    print("Bağlayıcı adresi: https://<tünel adresi>/mcp/%s" % g.anahtar)
    threading.Thread(target=TM.sunucu_acik, daemon=True).start()
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

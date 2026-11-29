"""Tarayıcı gerektiren testler için yardımcı (isteğe bağlı): Playwright ve Chromium varsa tahtayı gerçek sayfa
iskeleti ve gerçek CSS ile açar; yoksa testler atlanır. Sunucu, ses ve ders gerekmez: yalnız js/anatomi*.js, js/kavram.js ve js/board.js çalışır.

  with tarayici.tahta_sayfasi("canli") as sayfa:      # ya da "oynatici"
      sayfa.evaluate("() => window.__tahta().run({type: 'draw', shapes: [...]}, true)")
"""
import contextlib
import functools
import http.server
import os
import re
import threading

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAYFALAR = {"canli": "canli.html", "oynatici": "index.html"}


@functools.lru_cache(maxsize=1)
def var():
    """Playwright kurulu ve Chromium açılabiliyor mu?"""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            p.chromium.launch().close()
        return True
    except Exception:
        return False


def _iskelet(sayfa_adi):
    """Gerçek sayfanın (canli.html / index.html) stil dosyaları, gövde sınıfı ve tahta iskeleti; betik olarak yalnız şablonlar (anatomi*.js, kavram.js) ve board.js."""
    with open(os.path.join(KOK, SAYFALAR[sayfa_adi]), encoding="utf-8") as f:
        html = f.read()
    assert re.search(r'<script[^>]+src="js/board\.js', html), "%s js/board.js yüklemiyor" % SAYFALAR[sayfa_adi]
    stiller = "".join(re.findall(r'<link[^>]+rel="stylesheet"[^>]*>', html))
    govde = re.search(r"<body([^>]*)>", html).group(1)
    return ("<!doctype html><html lang='tr'><head><meta charset='utf-8'>%s</head><body%s>"
            "<div class='board' id='board' data-layout='notes' style='width:1100px;height:620px'><div class='board-title'></div>"
            "<div class='board-body'><div class='board-visual'></div><div class='board-notes'></div></div></div>"
            + "".join("<script src='%s'></script>" % s for s in re.findall(r'<script[^>]+src="(js/(?:anatomi[^"]*|kavram|board)\.js)[^"]*"', html)) +
            "<script>window.__b = new AT.Board(document.getElementById('board'), {assets: {}}); window.__tahta = () => window.__b;</script>"
            "</body></html>") % (stiller, govde)


class _Sessiz(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@contextlib.contextmanager
def tahta_sayfasi(sayfa_adi="canli"):
    from playwright.sync_api import sync_playwright
    sunucu = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Sessiz, directory=KOK))
    threading.Thread(target=sunucu.serve_forever, daemon=True).start()
    kok = "http://127.0.0.1:%d/" % sunucu.server_address[1]
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            sayfa = b.new_page(viewport={"width": 1200, "height": 760})
            sayfa.route("**/__tahta-testi.html", lambda r: r.fulfill(content_type="text/html; charset=utf-8", body=_iskelet(sayfa_adi)))
            sayfa.goto(kok + "__tahta-testi.html")
            sayfa.wait_for_function("() => window.__b && document.fonts.status === 'loaded'")
            try:
                yield sayfa
            finally:
                b.close()
    finally:
        sunucu.shutdown()
        sunucu.server_close()

#!/usr/bin/env python3
"""KlinikKoç için MCP sunucusu: Claude masaüstü uygulaması tahtayı canlı yönetir.

API anahtarı gerekmez. Claude, sizin aboneliğinizle masaüstü uygulamasında çalışır;
bu dosya ona tahtayı yönetecek araçlar verir (tahtayı aç, ders oku, şekle bak,
tahtaya yaz ve anlat, soru sor, durdur). Komutlar bu bilgisayardaki
tools/sunucu.py'ye, oradan tarayıcıdaki canli.html sayfasına gider.

Kurulum (bir kez):
  python tools/tahta-mcp.py --kur
  Sonra Claude masaüstü uygulamasını tamamen kapatıp (sistem tepsisinden "Quit") yeniden açın.

Kaldırma:
  python tools/tahta-mcp.py --kaldir

Claude ayar dosyasını bulamazsa (Ayarlar › Geliştirici › "Yapılandırmayı düzenle" ile açılan dosya):
  python tools/tahta-mcp.py --kur --ayar "<dosyanın yolu>"

Yalnızca Python'un kendi kitaplığı gerekir. Doğal ses için ayrıca Piper:
  python tools/ses-uret.py --kur   (zaten kuruluysa gerekmez)
"""
import base64
import glob
import hashlib
import json
import os
import re
import random
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KOK, "tools"))
import bilgi_bankasi  # noqa: E402
import ders_modeli  # noqa: E402
import ders_paketi  # noqa: E402
import ders_sonu  # noqa: E402
import sinav as sinav_  # noqa: E402
import degerlendirme  # noqa: E402
import karne as karne_  # noqa: E402
import komut_denetle  # noqa: E402
import kurallar as kurallar_  # noqa: E402
import kayit_aktar  # noqa: E402
import kayit_deposu as kd  # noqa: E402
import makale_bulucu  # noqa: E402
import makale_sekil  # noqa: E402
import ortak  # noqa: E402
import oturum as oturum_  # noqa: E402
try:
    import sihirbaz  # noqa: E402  (yalnız öğretmen sürümünde vardır)
except ImportError:
    sihirbaz = None
try:
    import anlatim_kaydi  # noqa: E402  (yalnız öğretmen sürümünde vardır)
except ImportError:
    anlatim_kaydi = None
import ana_ekran  # noqa: E402
import surum as surum_  # noqa: E402
import veri_yeri  # noqa: E402


def _metin_oku(yol):
    """Dosyayı okuyup hemen kapatır (açık kalan dosya Windows'ta kilitlenmeye yol açar)."""
    with open(yol, encoding="utf-8") as f:
        return f.read()


from depo_json import oku_kati as _json_oku  # noqa: E402  (tek okuyucu: dosya yoksa ya da bozuksa hata)


def _ikili_oku(yol):
    with open(yol, "rb") as f:
        return f.read()
PORT = int(os.environ.get("KLINIK_KOC_PORT", "8810"))
ADRES = "http://127.0.0.1:%d" % PORT
def _surum_oku():
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "SURUM"), encoding="utf-8") as f:
            return f.read().strip() or "0"
    except OSError:
        return "0"


SURUM = _surum_oku()  # programın sürümü: kök klasördeki SURUM dosyası (config.js'teki ile aynı olmalı)
AD = "klinik-koc"
from mcp_araclar import ARACLAR, KOMUT_SEMASI, TALIMAT  # noqa: E402,F401  (araç tanımları ve talimat)

# ---------- Araç profili: öğrenci / öğretmen ----------
# Claude her sohbette bütün araç tanımlarını okur; öğrencinin kullanmadığı öğretmen araçları hem yer kaplar (abonelik
# sınırını daha çabuk doldurur) hem Claude'u yanlış araca yöneltebilir. Öğrenci kurulumunda gizlenirler.
# Öğretmen profili: KLINIK_KOC_PROFIL=ogretmen, ayarlar.json'da "profil": "ogretmen" ya da bu bilgisayarda ders
# sihirbazı kullanılmışsa (veri klasöründe sihirbaz/ taslakları) kendiliğinden.
OGRETMEN_ARACLARI = {"sihirbaz_oku", "sihirbaz_oner", "makale_sayfasi_bak", "makale_sekli_ekle", "degerlendirme_ozeti",
                     "sihirbaz_taslak_ac", "sihirbaz_not_ekle", "anlatimi_kaydet"}
GIZLI_ARACLAR = {"dinle"}  # eski ad: bekle'ye yönlenir; eski sohbetler çağırırsa çalışır ama listede görünmez


def profil():
    if sihirbaz is None or not surum_.ogretmen_mi():
        return "ogrenci"  # öğrenci sürümü: ders hazırlama dosyaları yok, öğretmen araçları da gösterilmez
    p = (os.environ.get("KLINIK_KOC_PROFIL") or _ayar("profil") or "").strip().lower()
    if p in ("ogretmen", "öğretmen", "ogrenci", "öğrenci"):
        return "ogretmen" if p.startswith(("ogr", "öğr")) and "etmen" in p else "ogrenci"
    return "ogretmen"  # öğretmen sürümü kuruluysa öğretmen araçları açıktır


def araclar():
    gizli = set(GIZLI_ARACLAR)
    if profil() != "ogretmen":
        gizli |= OGRETMEN_ARACLARI
    return [a for a in ARACLAR if a["name"] not in gizli]


# ---------- Yerel sunucuyla konuşma ----------
# Her araç çağrısının bir bağlamı vardır (iş parçacığına özel): bekleme kimliği (Claude çağrıyı iptal ederse sunucudaki
# bekleme hemen biter), teslim edilecek söz numaraları (söz ancak Claude'a yazıldıktan sonra sunucudan silinir),
# bitiş zamanı (bekleme bütçesi) ve iptal işareti.
_BAGLAM = threading.local()


def _baglam():
    return getattr(_BAGLAM, "c", None)


def _ham_istek(yol, govde=None, zaman=60):
    veri = None if govde is None else json.dumps(govde, ensure_ascii=False).encode("utf-8")
    r = urllib.request.Request(ADRES + "/api/canli/" + yol, data=veri,
                               headers={"Content-Type": "application/json", "X-KlinikKoc-Arac": "1"})
    with urllib.request.urlopen(r, timeout=zaman) as y:
        return json.loads(y.read().decode("utf-8"))


def istek(yol, govde=None, zaman=60):
    c = _baglam()
    if c is not None:
        yol += ("&" if "?" in yol else "?") + "bekleme=%s&teslim=1" % c["bekleme"]
    y = _ham_istek(yol, govde, zaman)
    if c is not None and isinstance(y, dict) and y.get("teslim"):
        c["teslimler"].append(y.pop("teslim"))
    return y


def _arka_planda(yol, zaman=3):
    """Sonucu beklenmeyen kısa bildirim (teslim onayı, iptal, etkinlik)."""
    def git():
        try:
            _ham_istek(yol, zaman=zaman)
        except Exception:
            pass
    threading.Thread(target=git, daemon=True).start()


# ---- Bekleme bütçesi: bir araç çağrısı en çok ne kadar açık kalabilir? ----
# Claude masaüstü bir araç çağrısını belli bir süre sonra (çoğu sürümde ~60 sn) zaman aşımıyla keser. Çağrı açıkken
# "ilerleme" bildirimi gönderilirse bazı sürümler süreyi uzatır. Bu yüzden: ilerleme jetonu varsa ilk denemede
# DENEME_SN beklenir; Claude zaman aşımıyla keserse kesildiği süre öğrenilir ve ayarlar.json'a yazılır
# (arac_bekleme_sn); sonraki çağrılar o sınırın biraz altında kalır. Söz bu arada kaybolmaz (teslim onayı).
VARSAYILAN_BEKLEME_SN = 50
DENEME_BEKLEME_SN = 170
NABIZ_SN = float(os.environ.get("KLINIK_KOC_NABIZ_SN") or 10)  # ilerleme bildirimi aralığı
PARCA_SN = 25  # sunucuya tek istekte en çok bu kadar beklenir; aralarda iptal ve bütçe denetlenir


def _ayar(anahtar, varsayilan=None):
    try:
        return ders_sonu.ayarlar().get(anahtar, varsayilan)
    except Exception:
        return varsayilan


def _ayar_yaz(anahtar, deger):
    try:
        ders_sonu.ayar_guncelle(lambda a: a.update({anahtar: deger}))
    except Exception:
        pass


def bekleme_butcesi(ilerleme_var):
    try:
        ogrenilen = int(_ayar("arac_bekleme_sn") or 0)
    except (TypeError, ValueError):
        ogrenilen = 0
    if ogrenilen >= 20:
        return min(ogrenilen, 600)
    return DENEME_BEKLEME_SN if ilerleme_var else VARSAYILAN_BEKLEME_SN


def _kalan():
    c = _baglam()
    return (c["bitis"] - time.time()) if c else float(VARSAYILAN_BEKLEME_SN)


def _iptal_edildi():
    c = _baglam()
    return bool(c and c["iptal"])


def uzun_bekle(no=None, ilk=None):
    """no verilirse o komutun (anlatım, soru) bitmesini, verilmezse kullanıcının sözünü bekler. Sunucuya kısa
    parçalarla sorar; bütçe dolana, Claude iptal edene ya da bir şey olana dek sürer. ilk: elde zaten bir ara sonuç
    varsa (ör. gonder 'sürüyor' döndüyse) o."""
    y = ilk
    bitis = time.time() + _kalan()
    while True:
        if y is not None:
            durum = y.get("durum") if isinstance(y, dict) else None
            if durum not in ("sürüyor", "sessiz", "duraklatildi") or _iptal_edildi():
                return y
        kalan = bitis - time.time()
        if kalan < 4 and y is not None:
            return y
        parca = int(max(3, min(PARCA_SN, kalan - 2)))
        yol = ("sonuc?no=%d&bekle=%d" % (int(no), parca)) if no is not None else ("dinle?bekle=%d" % parca)
        once = time.time()
        y = istek(yol, zaman=parca + 20)
        if time.time() - once < 1 and isinstance(y, dict) and y.get("durum") in ("sürüyor", "sessiz", "duraklatildi"):
            time.sleep(1)  # sunucu beklemeden döndüyse (eski sürüm vb.) boşuna dönüp durmayalım


def sunucu_acik():
    try:
        return istek("durum", zaman=3)
    except Exception:
        return None


def sunucuyu_baslat():
    betik = os.path.join(KOK, "tools", "sunucu.py")
    arg = [sys.executable, betik, "--acma", "--port", str(PORT)]
    if os.name == "nt":
        # Ayrı bir konsol penceresinde açılır; kapatmak için o pencereyi kapatmak yeter.
        subprocess.Popen(arg, cwd=KOK, creationflags=subprocess.CREATE_NEW_CONSOLE,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(arg, cwd=KOK, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)


def gonder(komut, bekle=True):
    # bekletir: bu araç süreci bekletmeyi biliyor (4.1.3). Öğrencinin cevaplanmamış sözü varken gelen anlatımı sunucu
    # reddetmek yerine bekletir ("bekletildi"); anlatima_devam ile oynar. Eski sunucu bu alanı yok sayar.
    try:
        if not bekle:
            return istek("gonder", {"komut": komut, "bekle": 0.5, "bekletir": True}, zaman=30)
        ilk = istek("gonder", {"komut": komut, "bekle": int(max(1, min(PARCA_SN, _kalan() - 2))), "bekletir": True},
                    zaman=PARCA_SN + 20)
        no = ilk.get("no") if isinstance(ilk, dict) else None
        if no is None:
            return ilk
        y = uzun_bekle(no, ilk)
        return _suruyor_notu(y)
    except urllib.error.URLError:
        return {"durum": "bağlı değil", "hata": "Yerel tahta sunucusu kapalı. Önce tahtayi_ac aracını çağır."}


def _suruyor_notu(y):
    if isinstance(y, dict) and y.get("durum") == "sürüyor" and y.get("no"):
        y["not"] = ("Anlatım hâlâ sürüyor (hata değil). Sohbete yazma; bekle(no=%d) çağırarak bitişini bekle. "
                    "Kullanıcı konuşursa hemen döner." % y["no"])
    return y


# ---------- Ders dosyaları ----------
def katalog():
    yol = os.path.join(KOK, "lessons", "katalog.json")
    girisler = []
    if os.path.exists(yol):
        girisler = _json_oku(yol).get("lessons", [])
    bilinen = {g["id"] for g in girisler}
    for d in sorted(glob.glob(os.path.join(KOK, "lessons", "*", "ders.json")) +
                    glob.glob(os.path.join(KOK, "lessons", "*", "egitmen.json"))):
        i = os.path.basename(os.path.dirname(d))
        if i not in bilinen:
            bilinen.add(i)
            girisler.append({"id": i, "path": "lessons/%s/" % i})
    return girisler


def ders_yolu(ders, *parca):
    if not ortak.yol_guvenli_mi(ders):
        raise ValueError("Geçersiz ders kimliği")
    return os.path.join(KOK, "lessons", ders, *parca)


def egitmen_json(ders):
    if ders == makale_bulucu.KENDI and os.path.abspath(makale_bulucu.KOK) == os.path.abspath(KOK):
        makale_bulucu.kendi_kitaplik_hazirla()  # kişisel kitaplık ilk istendiğinde kurulur
    return dersin_modeli(ders).egitmen_json


def dersin_modeli(ders):
    """Kurulu dersin modeli (tools/ders_modeli.py): egitmen.json, ders.json ve kaynaklar tek nesnede."""
    return ders_modeli.oku(ders_yolu(ders), kimlik=ders)


def ders_json(ders):
    """ders.json'u döndürür. Yalnız egitmen.json olan (canlı) derste ondan özet bir ders kurar."""
    m = dersin_modeli(ders)
    if m.ders_json is None:
        egitmen_json(ders)  # kişisel kitaplık ilk istendiğinde kurulur; model egitmen.json'u bundan sonra okur
    d = m.oynatici_gorunumu()
    if d is None:
        raise ValueError("Ders bulunamadı: %s. dersler aracıyla listeye bak." % ders)
    return d


def ar_dersler(_):
    out = []
    for g in katalog():
        try:
            d = ders_json(g["id"])
        except Exception:
            continue
        eg = egitmen_json(g["id"]) or {}
        out.append({
            "ders": g["id"], "baslik": d.get("title"), "duzey": d.get("level"),
            "egitmen": eg.get("egitmen"), "yalniz_canli": bool(d.get("_canli")),
            "bolumler": [{"bolum": s["id"], "baslik": s.get("title")} for s in d.get("sections", [])],
            "gorseller": {k: v.get("caption") or v.get("alt") for k, v in (d.get("assets") or {}).items()
                          if not k.startswith("sayfa-")},
        })
    if not out:
        return metin({"dersler": [], "not": "Bu bilgisayarda hiç ders yok: program derssiz gelir. Öğrenciye öğretmeninin verdiği "
                                            "ders paketini (.zip) sor; yolunu verirse ders_paketi_ekle ile kur, vermezse "
                                            "ders_paketi_ekle'yi yolsuz çağırıp paket sayfasını aç. Öğrenci derssiz, kendi "
                                            "makalesiyle çalışmak isterse makale_ekle(ders='kendi-makalelerim') kullan."})
    for x in out:
        if x["ders"] == makale_bulucu.KENDI:
            mo = makale_bulucu.ozet(x["ders"])
            x["kendi_kitaplik"] = True
            x["makaleler"] = [m["kisa"] for m in mo["makaleler"] if m["durum"] == "hazir"]
            x["not"] = ("Öğrencinin derse bağlı olmayan kendi makaleleri. Öğrenci 'kendi makalem', 'kendi PDF'im', "
                        "'eklediğim makale' derse bu dersi seç (egitmen_hazirla(ders='kendi-makalelerim')).")
    return metin(out)


def makale_metinleri(ders):
    """Dersin PDF'ten metne çevrilmiş makaleleri: [{id, kisa, sayfalar: [no..]}]."""
    out = []
    for mk in sorted(glob.glob(os.path.join(ders_yolu(ders), "makale-metin", "*"))):
        bilgi = {}
        try:
            with open(os.path.join(mk, "bilgi.json"), encoding="utf-8") as f:
                bilgi = json.load(f) or {}
        except (OSError, ValueError):
            pass
        # Sayfa numarası dosya adından bütünüyle okunur: sayfa-100.txt 100'dür (eskiden son iki hane okunur, 0 sayılırdı).
        sayfalar = sorted(int(e.group(1)) for e in (re.fullmatch(r"sayfa-(\d+)\.txt", os.path.basename(x))
                                                    for x in glob.glob(os.path.join(mk, "sayfa-*.txt"))) if e)
        out.append({"id": bilgi.get("id") or os.path.basename(mk), "kisa": bilgi.get("kisa") or os.path.basename(mk),
                    "klasor": os.path.basename(mk), "sayfalar": sayfalar})
    return out


def makale_metni_sec(ders, istenen=None):
    """istenen (kimlik ya da kısa adının bir parçası) verilirse o makale; verilmezse ders tek makaleliyse o."""
    liste = makale_metinleri(ders)
    if istenen:
        i = str(istenen).strip().lower()
        for m in liste:
            if m["id"].lower() == i:
                return m
        uyan = [m for m in liste if i in m["kisa"].lower() or i in m["id"].lower()]
        return uyan[0] if len(uyan) == 1 else None
    return liste[0] if len(liste) == 1 else None


def makale_sayfasi_oku(ders, makale, n, istenen=None):
    if not makale:
        return {"sayfa": n, "durum": "makale seçilmedi" if not istenen else "makale bulunamadı",
                "makaleler": [{"makale": m["id"], "kisa": m["kisa"], "sayfa_sayisi": len(m["sayfalar"])}
                              for m in makale_metinleri(ders)],
                "not": "ders_oku'yu makale (yukarıdaki kimliklerden biri) ve sayfa ile yeniden çağır."}
    yol = os.path.join(ders_yolu(ders), "makale-metin", makale["klasor"], "sayfa-%02d.txt" % n)
    if not os.path.exists(yol):
        return {"makale": makale["id"], "kisa": makale["kisa"], "sayfa": n, "durum": "okunamadı",
                "metinli_sayfalar": makale["sayfalar"],
                "not": "Bu sayfanın metni yok (sayfa aralık dışında, kaynakça sonrası ya da resim olabilir). "
                       "Görüntü olarak bakmak için makale_sayfasi_bak'ı kullan."}
    return {"makale": makale["id"], "kisa": makale["kisa"], "sayfa": n, "metin": _metin_oku(yol),
            "not": "Sayfa numarası PDF'in sayfa sırasıdır (derginin sayfa numarası değil)."}


def ar_ders_oku(a):
    ders = a.get("ders")
    d = ders_json(ders)
    if a.get("sayfa"):
        eg = egitmen_json(ders) or {}
        kay = eg.get("kaynak") or {}
        try:
            n = int(a["sayfa"])
        except (TypeError, ValueError):
            raise ValueError("sayfa bir sayı olmalı")
        makale = makale_metni_sec(ders, a.get("makale"))
        if a.get("makale") or (makale and not os.path.exists(ders_yolu(
                ders, *(kay.get("sayfaMetni") or "kaynak/sayfa-{nn}.txt").replace("{nn}", "%02d" % n).split("/")))):
            return metin(makale_sayfasi_oku(ders, makale, n, a.get("makale")))
        sablon = kay.get("sayfaMetni") or "kaynak/sayfa-{nn}.txt"
        yol = ders_yolu(ders, *sablon.replace("{nn}", "%02d" % n).split("/"))
        if not os.path.exists(yol):
            return metin({"sayfa": n, "durum": "okunamadı", "not": "Bu sayfanın metni pakette yok. "
                          "'Notta yok' deme; 'bu sayfayı okuyamadım' de."})
        out = {"sayfa": n, "kaynak": kay.get("baslik"), "metin": _metin_oku(yol),
               "okuma_notu": kay.get("okumaNotu")}
        if kay.get("sayfaGorseli"):
            out["sayfa_gorseli"] = "sayfa-%02d (gorsel_bak ile bakabilirsin)" % n
        notlar = [x for x in eg.get("ogretmenNotlari", []) if n in (x.get("sayfalar") or [])]
        if notlar:
            out["ogretmen_notlari"] = notlar
        return metin(out)
    bolum = a.get("bolum")
    if not bolum:
        return metin({
            "ders": d.get("id"), "baslik": d.get("title"), "duzey": d.get("level"), "kaynak": d.get("source"),
            "hedefler": d.get("goals"),
            "bolumler": [{"bolum": b["id"], "baslik": b["baslik"], "hedefler": b["hedefler"], "adim": b["adim"]}
                         for b in dersin_modeli(ders).hazir_bolumler()],
            "gorseller": {k: {"aciklama": v.get("alt"), "altyazi": v.get("caption")}
                          for k, v in (d.get("assets") or {}).items() if not k.startswith("sayfa-")},
            "not": "Kaynağın bir sayfasını okumak için ders_oku'yu sayfa ile çağır." if egitmen_json(ders) else None,
        })
    s = next((x for x in d.get("sections", []) if x["id"] == bolum), None)
    if not s:
        raise ValueError("Bölüm yok: %s" % bolum)
    adimlar = []
    for st in s.get("steps", []):
        x = {"adim": st["id"]}
        if st.get("say"):
            x["anlatim"] = st["say"]
        if st.get("board"):
            x["tahta"] = st["board"]
        if st.get("question"):
            q = st["question"]
            x["soru"] = {k: q.get(k) for k in ("type", "prompt", "options", "answer", "explanation", "goal") if q.get(k) is not None}
        if st.get("sourceRef"):
            x["kaynak"] = st["sourceRef"]
        adimlar.append(x)
    return metin({"bolum": s["id"], "baslik": s.get("title"), "hedefler": s.get("goals"), "adimlar": adimlar})


def ar_gorsel_bak(a):
    d = ders_json(a.get("ders"))
    g = (d.get("assets") or {}).get(a.get("gorsel"))
    if not g:
        raise ValueError("Görsel yok. Bu dersin görselleri: " + ", ".join(
            k for k in (d.get("assets") or {}) if not k.startswith("sayfa-")) + " (ve sayfa-01, sayfa-02 ... varsa)")
    yol = os.path.normpath(os.path.join(KOK, "lessons", a["ders"], g["src"]))
    uz = os.path.splitext(yol)[1].lower()
    tur = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
           ".gif": "image/gif"}.get(uz)
    alt = g.get("alt") or ""
    bilgi = "%s\n%s\nİşaretlerken bölge [sol, üst, genişlik, yükseklik] görselin 0–1 arası oranlarıdır." % (
        g.get("caption") or "", "" if alt and alt in (g.get("caption") or "") else alt)
    eg = egitmen_json(a["ders"]) or {}
    eg_g = (eg.get("gorseller") or {}).get(a.get("gorsel")) or {}
    for k in ("ogretmenNotu", "kaynakNotu"):
        if eg_g.get(k):
            bilgi += "\n%s: %s" % ("Öğretmen notu" if k == "ogretmenNotu" else "Kaynak notu", eg_g[k])
    if not tur:
        return {"content": [{"type": "text", "text": bilgi + "\n(Bu görsel türü gösterilemiyor: %s)" % uz}]}
    m = g.get("makaleden") or eg_g.get("makaleden")
    if m and not os.path.exists(yol):
        return {"content": [{"type": "text", "text": bilgi + (
            "\nBu şekil pakette yok; öğrencinin makale PDF'inden (%s, s. %s) çıkarılır ve makale henüz eklenmemiş. "
            "Tahtada yerine 'şekil makalede' notu çıkar. Öğrenciye makaleyi Makaleler sayfasından bu derse eklemesini "
            "söyle; ekleyince şekil kendiliğinden gelir. Şekli görmeden üzerinde işaretleme yapma." % (
                m.get("kaynak"), m.get("sayfa") or "?"))}]}
    veri = base64.b64encode(_ikili_oku(yol)).decode("ascii")
    return {"content": [{"type": "image", "data": veri, "mimeType": tur}, {"type": "text", "text": bilgi}]}


# ---------- Eğitmen, öğrenci kaydı, rapor ----------
EGITMENLER = {"inci": "İnci (lisans)", "mercan": "Mercan (uzmanlık)"}
BLOOM = list(ortak.BLOOM)
BLOOM_AD = dict(zip(BLOOM, ["hatırla", "anla", "uygula", "çözümle", "değerlendir", "oluştur"]))
DURUM_AD = ortak.DURUM_AD
TEKRAR_GUN = {1: 1, 2: 3, 3: 7, 4: 21}  # Leitner kutusu → sonraki geri çağırmaya kadar gün
# İpucu merdiveni: öğrencinin cevaba hangi basamakta ulaştığı. S0 yardımsız; S1 genel yönlendirme ("neye bakmalısın?");
# S2 odaklı ipucu; S3 kısmi çözüm ya da seçenek daraltma; S4 cevabı gösterip açıklama.
ISKELE = ("S0", "S1", "S2", "S3", "S4")


def yeni_kutu(kutu, dogru, yardimsiz, iskele=None):
    """Leitner kutusu. iskele verilmezse eski kural: yardımsız doğru bir üst kutu, gerisi 1. kutu.
    iskele verilirse: S0 doğru bir üst kutu; S1 doğru kutuyu korur (sıfırlamaz); S2–S4 ya da yanlış 1. kutu."""
    kutu = kutu or 0
    if not dogru:
        return 1
    if iskele in ISKELE:
        if iskele == "S0":
            return min(4, kutu + 1)
        if iskele == "S1":
            return max(1, kutu)
        return 1
    return min(4, kutu + 1) if yardimsiz else 1
KAYIT_KOK = None  # None: veri_yeri.kayit_kok() her seferinde sorulur (ortak klasör açılıp kapanabilir); testler sabitler
ESKI_KAYIT_KOK = os.path.join(KOK, "kayitlar")  # eski sürümlerin yeri: ilk açılışta bir kez kopyalanır
_DEPO = None


def depo():
    global _DEPO
    kok = KAYIT_KOK or veri_yeri.kayit_kok()
    if _DEPO is None or _DEPO.kok != os.path.abspath(kok):
        _DEPO = kd.Depo(kok, None if veri_yeri.kayit_ortamdan_mi() else ESKI_KAYIT_KOK)
    return _DEPO


def bugun():
    return time.strftime("%Y-%m-%d")


def gun_ekle(tarih, gun):
    t = time.mktime(time.strptime(tarih, "%Y-%m-%d")) + gun * 86400 + 3600
    return time.strftime("%Y-%m-%d", time.localtime(t))


def ogrenci_kimligi(ogrenci):
    """Araçların ogrenci alanı (kimlik ya da ad) → kalıcı kimlik. Eski ada göre kayıtlar aynen bulunur."""
    return depo().coz(ogrenci)


def ogrenci_klasoru(ogrenci):
    return depo().klasor(ogrenci_kimligi(ogrenci))


def kayit_yolu(ogrenci, ders):
    ders_yolu(ders)  # kimlik denetimi
    return depo().kayit_yolu(ogrenci_kimligi(ogrenci), ders)


def kayit_yukle(ogrenci, ders):
    ders_yolu(ders)  # kimlik denetimi
    d = depo()
    kimlik = d.coz(ogrenci)
    k, uyarilar = d.yukle(kimlik, ders)
    if k is None:
        bilgi = d.defter()["ogrenciler"].get(kimlik) or {}
        k = {"ogrenci": bilgi.get("ad") or (ogrenci or "").strip(), "ders": ders, "olusturma": bugun(),
             "mod": "once_anlat", "hedefler": {}, "yanilgilar": {}, "guven": [], "sorular": [], "testler": [],
             "oturumlar": [], "mola": None, "cevaplar": [], "vakalar": []}
        if bilgi.get("ayirt"):
            k["tohum"] = kimlik  # ölçme testinde seçenek sırası bu kimliğe bağlı kalır
    k["ogrenci_kimligi"] = kimlik
    if d.deneme_mi(kimlik) or kd.deneme_adi_mi(k.get("ogrenci")):
        k["deneme"] = True
    k["_kimlik"] = kimlik
    if uyarilar:
        k["_uyarilar"] = uyarilar
    return k


def kayit_kaydet(k):
    kimlik = k.get("_kimlik") or k.get("ogrenci_kimligi") or depo().coz(k["ogrenci"])
    return depo().yaz(kimlik, k["ders"], k)


def kayit_temiz(k):
    return {a: v for a, v in k.items() if not a.startswith("_")}


def uyari_ekle(out, k):
    if k.get("_uyarilar"):
        out.setdefault("uyarilar", [])
        out["uyarilar"] = k["_uyarilar"] + out["uyarilar"]
    return out


def tohum(k):
    return k.get("tohum") or (k.get("ogrenci") or "")


def tekrar_zamani_gelenler(k):
    b = bugun()
    return sorted([h for h, v in k["hedefler"].items()
                   if v.get("sonraki_tekrar") and v["sonraki_tekrar"] <= b],
                  key=lambda h: k["hedefler"][h]["sonraki_tekrar"])


# ---------- Sürüm damgası ----------
# Hangi oturumun hangi eğitmen metniyle yapıldığı kayıttan okunabilsin diye: programın sürümü, eğitmen ve eğitmen
# metninin parmak izi (ortak.md + kişilik dosyası). Metin değişince iz kendiliğinden değişir; elle sürüm tutulmaz.
# Değişikliklerin ne olduğu egitmenler/DEGISIKLIKLER.md'de yazar.
# Oturumun durumu tek nesnede (tools/oturum.py): öğrenci, ders, seçilen eğitmen, anlatılan hedefler, bekleyen anlatımlar,
# son araç çağrısı, sessizlik sayacı. Öğrenci + ders başına diskte de durur; Claude yeniden açılırsa oturum sürer.
OTURUM = oturum_.Oturum()


def kural_izi(egitmen):
    """ortak.md + <egitmen>.md metninin kısa parmak izi. Satır sonu biçimi ve satır sonundaki boşluk izi değiştirmez."""
    h = hashlib.sha256()
    for ad in ((egitmen,) if egitmen == "nilgun" else ("ortak", egitmen)):  # Nilgün ortak çekirdeği yüklemez
        try:
            m = _metin_oku(os.path.join(KOK, "egitmenler", ad + ".md"))
        except OSError:
            m = ""
        duz = "\n".join(x.rstrip() for x in m.replace("\r\n", "\n").replace("\r", "\n").split("\n")).strip()
        h.update((ad + "\x00" + duz + "\x00").encode("utf-8"))
    return h.hexdigest()[:10]


def surum_damgasi(ders, eg=None):
    e = OTURUM.egitmenler.get(ders) or (eg or {}).get("egitmen") or "inci"
    return {"program": SURUM, "egitmen": e, "kural_izi": kural_izi(e)}


def damgala(k, ders, eg, gun):
    """Kayda sürüm damgasını işler: yalnız değiştiğinde yeni satır açar (bir damga, sonraki damgaya kadar geçerlidir)."""
    d = surum_damgasi(ders, eg)
    son = (k.get("surumler") or [None])[-1]
    if not son or any(son.get(x) != d[x] for x in d):
        k.setdefault("surumler", []).append(dict(d, tarih=gun))
    return d


def kayit_ozeti(k, eg):
    hedefler = {x["id"]: x for x in (eg or {}).get("hedefler", [])}
    ozet = {}
    for hid, h in hedefler.items():
        v = k["hedefler"].get(hid, {})
        ozet[hid] = {"baslik": h.get("baslik"), "hedef_duzey": h.get("bloom"),
                     "ulasilan_yardimsiz": v.get("yardimsiz_duzey"), "ulasilan_destekle": v.get("destekle_duzey"),
                     "durum": v.get("durum", "ele_alinmadi"), "sonraki_tekrar": v.get("sonraki_tekrar")}
    return {"hedefler": ozet,
            "acik_yanilgilar": [y for y, v in k["yanilgilar"].items() if v.get("durum") == "acik"],
            "tekrar_zamani_gelen": tekrar_zamani_gelenler(k),
            "mola": k.get("mola"), "mod": k.get("mod"),
            "oturum_sayisi": len(k.get("oturumlar", [])),
            # Öğrencinin son oturum kapanışında "en çok zorlandığım" dediği konu (ortak.md §9)
            "son_zorlandigi": next(({"tarih": o.get("tarih"), "metin": o["zorlandigi"]}
                                    for o in reversed(k.get("oturumlar", [])) if o.get("zorlandigi")), None),
            # Nilgün'ün son sınavında zayıf kalan hedefler (ortak.md §11); puan bilerek verilmez.
            "son_sinav": ({"tarih": k["sinavlar"][-1].get("tarih"), "zayif_hedefler": k["sinavlar"][-1].get("zayif") or []}
                          if k.get("sinavlar") else None),
            "testler": [{"tur": t.get("tur"), "tarih": t.get("tarih"), "puan": t.get("puan"), "toplam": t.get("toplam"),
                         "secilen_yanilgilar": t.get("secilen_yanilgilar")} for t in k.get("testler", [])]}


OGRENCI_TALIMAT = ("Sonraki bütün araçlarda (kayit_yaz, kayit_oku, karne, rapor_yaz, olcme_..., tekrar_listesi, "
                   "sinav_...) ogrenci alanına bu kimliği yaz: %s")


def ogrenci_sec(a):
    """egitmen_hazirla için öğrenciyi bulur ya da açar. (kimlik, None) ya da (None, sorulacak durum)."""
    d = depo()
    d.hazirla()
    ad = (a.get("ogrenci") or "").strip()
    ayirt = (a.get("ayirt") or "").strip()
    deneme = bool(a.get("deneme")) or kd.deneme_adi_mi(ad)
    defter = d.defter()["ogrenciler"]
    kim = (a.get("ogrenci_kimligi") or "").strip()
    if not kim and ad in defter and defter[ad].get("ayirt"):
        kim = ad  # ogrenci alanına zaten kimlik yazılmış
    if kim:
        if not d.var_mi(kim):
            raise kd.KayitHatasi("Bu kimlikle kayıt yok: %s" % kim)
        if not (defter.get(kim) or {}).get("ayirt") or deneme:
            d.eskiyi_bagla(kim, ayirt or None, deneme)
        return kim, None
    if not ad:
        return None, {"durum": "ad_gerekli",
                      "talimat": "Öğrenciye bir kez adını ve kısa bir ayırt ediciyi (öğrenci numarasının son 3 hanesi "
                                 "ya da kendi seçtiği bir takma ad) sor; sonra egitmen_hazirla'yı ogrenci ve ayirt ile "
                                 "yeniden çağır. Öğretmen deniyorsa ogrenci='deneme' ya da deneme=true ver."}
    if deneme:
        return d.kimlik_olustur(ad, ayirt or "ogretmen", deneme=True), None
    adaylar = d.adaylar(ad)
    if ayirt:
        for x in adaylar:
            if x.get("ayirt") and kd.kisalt(x["ayirt"]) == kd.kisalt(ayirt):
                return x["kimlik"], None
        if not adaylar or a.get("yeni_ogrenci"):
            return d.kimlik_olustur(ad, ayirt), None
    elif not adaylar:
        return None, {"durum": "ayirt_gerekli",
                      "talimat": "Bu adla kayıt yok; ilk giriş. Öğrenciye kısa bir ayırt edici sor: öğrenci numarasının "
                                 "son 3 hanesi ya da kendi seçeceği bir takma ad (aynı adlı başka öğrenciyle karışmasın "
                                 "diye). Sonra egitmen_hazirla'yı ogrenci ve ayirt ile yeniden çağır."}
    return None, {"durum": "ayni_ad_var", "soru": "Bu adla kayıt var, sen misin?",
                  "kayitlar": [{"kimlik": x["kimlik"], "dersler": x["dersler"], "son_calisma": x["son_calisma"],
                                "eski_kayit": x["eski"]} for x in adaylar],
                  "talimat": "Öğrenciye 'Bu adla kayıt var, sen misin?' diye sor (kaydın derslerini ve son çalışma "
                             "tarihini söyleyebilirsin). Evet derse egitmen_hazirla'yı ogrenci_kimligi=<kimlik> ile "
                             "çağır (eski kayıtsa ayirt'ı da ver, kayıt ona bağlanır). Hayır derse ayirt ve "
                             "yeni_ogrenci=true ile çağır; yeni ve ayrı bir kayıt açılır."}


BOLUM_PLANI_NOTU = ("Bu dersin bölümleri. Tahtada bölüm sayacı (ör. '2 / 6 · başlık') görünsün istersen ilk tahta "
                    "çağrısına {type:'plan', bolumler:[...]} komutunu bu listeyle ekle; sonra her tahta çağrısına "
                    "anlattığın bölümü bolum ile ver.")


HEDEF_GORSELLERI_NOTU = ("Her hedef için eldeki görseller, öncelik sırasıyla: önce makalenin şekli (image komutunda asset), "
                         "sonra öğretmenin seçtiği şablon, sonra onaylı serbest çizim (ikisi de hazir_cizimler'de).")


SURUM_UYARISI_NOTU = (" Güncellenene kadar bu dersin bazı çizimleri tahtada eksik görünebilir; derse başlamadan öğrenciye "
                      "programı güncellemesini söyle.")


def ar_egitmen_hazirla(a):
    ders = a.get("ders")
    OTURUM.vaka_dersleri.discard(ders)  # yeni ders hazırlığı: vaka muafiyeti biter
    OTURUM.sessize_al(False)  # ders hazırlığı: yarıda bırakılmış sınav / ölçme testinin sessiz kipi biter
    eg = egitmen_json(ders)
    d = ders_json(ders)
    if not eg:
        eg = {"egitmen": "inci", "izinliEgitmenler": ["inci", "mercan"], "hedefler": dersin_modeli(ders).alt_hedefler()}
    secilen = (a.get("egitmen") or eg.get("egitmen") or "inci").lower()
    izinli = eg.get("izinliEgitmenler") or [eg.get("egitmen")]
    not_ = None
    if secilen not in izinli:
        not_ = "%s bu ders için açık değil; dersin eğitmeni %s kullanılıyor." % (secilen, eg.get("egitmen"))
        secilen = eg.get("egitmen")
    if secilen not in EGITMENLER:
        raise ValueError("Bilinmeyen eğitmen: %s" % secilen)
    OTURUM.egitmenler[ders] = secilen
    kurallar = _metin_oku(os.path.join(KOK, "egitmenler", "ortak.md")) + "\n\n" + \
        _metin_oku(os.path.join(KOK, "egitmenler", secilen + ".md"))
    out = {"egitmen": EGITMENLER[secilen], "izinli_egitmenler": [EGITMENLER.get(x, x) for x in izinli],
           "kurallar": kurallar,
           "ders": {"kimlik": ders, "baslik": eg.get("baslik") or d.get("title"), "duzey": eg.get("duzey"),
                    "kaynak": eg.get("kaynak") or d.get("source"), "hedefler": eg.get("hedefler"),
                    "ogretmen_notlari": eg.get("ogretmenNotlari"), "bilinen_yanilgilar": eg.get("yanilgilar"),
                    "oturumlar": eg.get("oturumlar"), "arac_seti": eg.get("aracSeti"), "olcme": olcme_ozeti(eg),
                    "ogretmenin_sorulari": eg.get("soruBankasi") or None,
                    "onemli_noktalar": eg.get("onemliNoktalar") or None,
                    "hazir_cizimler": eg.get("cizimler") or None,
                    "gorseller": {k: v.get("aciklama") for k, v in (eg.get("gorseller") or {}).items()}
                    or {k: v.get("caption") for k, v in (d.get("assets") or {}).items()},
                    "hazir_anlatim_bolumleri": [b["id"] for b in dersin_modeli(ders).hazir_bolumler()],
                    "vakalar": [os.path.splitext(os.path.basename(y))[0]
                                for y in sorted(glob.glob(ders_yolu(ders, "vakalar", "*.json")))]},
           "bloom_sirasi": BLOOM}
    surum_uyarisi = ders_paketi.surum_uyarisi(ders_paketi.gereken_surum(d, eg))
    if surum_uyarisi:
        # Kurulu ders bu programdan yeni bir sürüm istiyor (4.1.3): ders yine açılır, eğitmen öğrenciye söyler.
        out["ders"]["surum_uyarisi"] = surum_uyarisi + SURUM_UYARISI_NOTU
    plan = dersin_modeli(ders).bolum_plani()
    if plan:
        # Dersin bölüm planı (4.1.3). Tahtaya kendiliğinden gönderilmez; eğitmen plan komutuyla gönderirse sayaç görünür.
        out["ders"]["bolum_plani"] = {"bolumler": plan["bolumler"], "not": BOLUM_PLANI_NOTU}
    hedef_gorselleri = dersin_modeli(ders).hedef_gorselleri()
    if hedef_gorselleri:
        # Her hedef için eldeki görseller öncelik sırasıyla (4.1.3): makale şekli → öğretmenin şablonu → onaylı serbest çizim.
        out["ders"]["hedef_gorselleri"] = {"hedefler": hedef_gorselleri, "not": HEDEF_GORSELLERI_NOTU}
    ilgili = dersle_ilgili_sablonlar(ders, eg, d)
    if ilgili:
        out["sablonlar"] = {"bu_dersle_ilgili": [sablon_ozeti(x) for x in ilgili],
                            "tum_sablonlar": sorted(sablonlar()),
                            "not": "Çizimde önce bu hazır şablonları kullan; parça ve varyant adlarını buradan al (tahmin "
                                   "etme). Başka şablon için sablon_bilgisi(template). Makaleye bağlı derste sayı makalede "
                                   "yoksa draw'a olcu:false ekle."}
    if not_:
        out["not"] = not_
    kimlik, soru = ogrenci_sec(a)
    OTURUM.ac(ogrenci=kimlik, ders=ders, kimlik=kimlik)  # oturum burada açılır: "önce anlat" ilk sorudan çalışır
    if kimlik:
        k = kayit_yukle(kimlik, ders)
        out["ogrenci"] = {"ad": k["ogrenci"], "kimlik": kimlik, "kayit": kayit_ozeti(k, eg),
                          "ilk_oturum": not k.get("oturumlar"), "olcme_sirasi": olcme_sirasi(k, eg),
                          "kayit_klasoru": depo().klasor(kimlik), "not": OGRENCI_TALIMAT % kimlik}
        if k.get("deneme"):
            out["ogrenci"]["deneme"] = True
            out["ogrenci"]["deneme_notu"] = ("Öğretmen deneme kaydı: karnede ve araştırma dışa aktarımında ayrı "
                                             "işaretlenir, anonim aktarıma katılmaz.")
        uyari_ekle(out["ogrenci"], k)
    else:
        out["ogrenci"] = soru
        out["sonraki_cagri"] = "Öğrenci adını verince egitmen_hazirla'yı yalniz_ogrenci: true ile çağır (kurallar yeniden gönderilmez)."
    if a.get("yalniz_ogrenci") is True:
        kisa = {"egitmen": out["egitmen"], "ders": {"kimlik": ders, "baslik": out["ders"]["baslik"]},
                "ogrenci": out["ogrenci"], "not": "Kurallar ve ders bilgisi bu konuşmadaki önceki egitmen_hazirla yanıtındadır."}
        if out.get("not"):
            kisa["egitmen_notu"] = out["not"]
        return metin(kisa)
    if depo().tasima_raporu and not getattr(depo(), "_tasima_soylendi", False):
        r = depo().tasima_raporu
        depo()._tasima_soylendi = True
        out["kayit_tasima"] = {"not": "Eski kayıtlar kalıcı kayıt klasörüne kopyalandı; eski dosyalar silinmedi.",
                               "kaynak": r["kaynak"], "yeni_yer": depo().kok, "kopyalanan": r["kopyalanan"]}
    if ders == makale_bulucu.KENDI:
        mo = makale_bulucu.ozet(ders)
        hd = {m["kisa"]: m["hazir_ders"] for m in mo["makaleler"] if m.get("hazir_ders")}
        if hd:
            out["hazir_dersler"] = {"makaleler": hd, "not": "Bu makalelerin öğretmenin hazırladığı sunumlu bir dersi var; "
                                    "öğrenci isterse o derse geç."}
        out["makaleler"] = {"hazir": [m["kisa"] for m in mo["makaleler"] if m["durum"] == "hazir"],
                            "not": "Öğrencinin kendi eklediği makaleler. Hangisiyle çalışmak istediğini sor; bilgiyi "
                                   "bilgi_ara(ders='kendi-makalelerim') ile bu makalelerden al."}
        if not out["makaleler"]["hazir"]:
            out["makaleler"]["not"] = ("Kitaplıkta henüz okunmuş makale yok. Öğrenciden PDF'in yolunu iste ve "
                                       "makale_ekle(ders='kendi-makalelerim') ile ekle, ya da makaleler(ac: true) ile "
                                       "sayfayı açıp PDF'i 'Kendi makalelerim' seçiliyken bırakmasını söyle.")
    elif makale_bulucu.kaynaklar(ders):
        mo = makale_bulucu.ozet(ders)
        out["makaleler"] = {"sayilar": mo["sayilar"],
                            "eksik": [m["kisa"] for m in mo["makaleler"] if m["durum"] != "hazir"]}
        if out["makaleler"]["eksik"]:
            out["makaleler"]["not"] = ("Bu dersin bazı makaleleri bu bilgisayarda yok ya da hiç denenmedi. Derse başlamadan "
                                       "öğrenciye söyle ve makale_bul ile indirmeyi öner; inmeyenler için makaleler (ac: true).")
    try:
        if ders_sonu.depolama()["asildi"]:
            out["depolama"] = {**depolama_ozeti(), "not": DEPOLAMA_NOTU}
    except Exception:  # depolama ölçülemese de ders açılır
        pass
    return metin(out)


# ---------- "Önce anlat" denetimi (Kemal'in kararı, 28 Kasım 2026) ----------
# Buse'nin raporu: öğrenci sorudan önce anlatım istedi, ama bir kez bölüm anlatılmadan soru geldi. "Önce anlat" kipinde
# (varsayılan) bu oturumda anlatılmamış ve daha önce hiç çalışılmamış bir hedeften soru_sor gelirse soru tahtaya
# GÖNDERİLMEZ; eğitmene önce anlatması söylenir. Denetim için eğitmen tahta'ya ve soru_sor'a hedef verir.
# Oturumu egitmen_hazirla açar (kayit_oku ve kayit_yaz da işler). Bir hedef ancak anlatımı GERÇEKTEN bitince
# (sonuç "bitti") anlatılmış sayılır: süren, duraklayan ya da öğrencinin araya girdiği anlatımın numarası izlenir ve
# bitişi bekle(no), tahta_durumu(no) ya da anlatima_devam ile görülünce işaretlenir. İptal, durdurma ve hatada
# işaret konmaz. Durum diskte de durur (tools/oturum.py): Claude yeniden açılırsa oturum kaldığı yerden sürer.
ANLATIM_SURUYOR = ("sürüyor", "duraklatildi", "kullanici_konustu", "iptal_edildi")  # bitiş henüz görülmedi


def _oturum_kimligi(ogrenci):
    """Oturum dosyası için öğrencinin kalıcı kimliği; çözülemiyorsa (ör. aynı adla iki kayıt) None."""
    try:
        return ogrenci_kimligi(ogrenci) if ogrenci else None
    except Exception:
        return None


def _oturum_isle(a):
    OTURUM.ac(ogrenci=a.get("ogrenci"), ders=a.get("ders"), kimlik=_oturum_kimligi(a.get("ogrenci")))


# ---- Anlatım günlüğü (4.1.3; yalnız öğretmen sürümü ve öğretmen profili) ----
# Tahtada biten her tahta çağrısı günlüğe yazılır (tools/anlatim_kaydi.py); öğretmen sonra anlatimi_kaydet ile
# seçtiklerini ders bölümü önerisine çevirir. Günlük veri klasöründe durur, hiçbir pakete girmez.
_GUNLUK_KILIT = threading.Lock()
_GUNLUK_BEKLEYEN = {}     # komut no -> kayıt: gönderilmiş, bitişi henüz görülmemiş tahta çağrıları
_GUNLUK_BEKLETILEN = {}   # bekletme jetonu -> kayıt: sunucunun beklettiği, henüz numara almamış çağrılar
EN_COK_GUNLUK_BEKLEYEN = 100


def gunluk_acik():
    return anlatim_kaydi is not None and profil() == "ogretmen"


def _gunluk_izle(r, kayit):
    """tahta komutu gönderildi (r: ilk sonuç). kayit: {ders, adimlar, hedef, bolum}; adimlar gönderilmeden önceki
    hâlidir (video kimlikleri dosya yoluna çevrilmeden)."""
    if kayit is None or not isinstance(r, dict):
        return
    with _GUNLUK_KILIT:
        if r.get("durum") == "bekletildi" and r.get("bekletme") is not None:
            _GUNLUK_BEKLETILEN[r["bekletme"]] = kayit
            return
        if r.get("gonderilmedi") or r.get("no") is None:
            return
        _GUNLUK_BEKLEYEN[int(r["no"])] = kayit
        for eski in sorted(_GUNLUK_BEKLEYEN)[:-EN_COK_GUNLUK_BEKLEYEN]:
            del _GUNLUK_BEKLEYEN[eski]
    _gunluk_sonucu(r["no"], r)


def _gunluk_sonucu(no, r):
    """no'lu komutun görülen sonucu: "bitti" ise günlüğe yazılır; sürüyorsa beklenir; başka her sonuçta (iptal,
    durduruldu, hata) kayıt atılır: yarım kalan anlatım günlüğe girmez."""
    durum = r.get("durum") if isinstance(r, dict) else None
    if no is None or durum in ANLATIM_SURUYOR:
        return
    with _GUNLUK_KILIT:
        kayit = _GUNLUK_BEKLEYEN.pop(int(no), None)
    if kayit and durum == "bitti":
        try:
            anlatim_kaydi.gunluge_yaz(kayit["ders"], kayit["adimlar"], kayit.get("hedef"), kayit.get("bolum"),
                                      araya_girdi=bool(r.get("araya_girdi")))
        except Exception:
            pass  # günlük yazılamasa da ders sürer


def _gunluk_tara():
    """Bitişi tek tek beklenmemiş çağrıların (bekle:false ile sıraya girenler) sonuçlarını sorar. Beklemez,
    öğrencinin sözüne dokunmaz."""
    with _GUNLUK_KILIT:
        nolar = sorted(_GUNLUK_BEKLEYEN)
    if not nolar:
        return
    try:
        y = _ham_istek("sonuclar?no=" + ",".join(str(n) for n in nolar), zaman=5)
    except Exception:
        return
    for n, sonuc in ((y or {}).get("sonuclar") or {}).items():
        _gunluk_sonucu(int(n), sonuc)


def gosterilen_gorseller(adimlar):
    """tahta çağrısının adımlarında gösterilen görsellerin kimlikleri (image komutu, compare sütunları), ilk geçiş
    sırasıyla. Canlı adım biçimi: {komutlar: [...]}."""
    out = []
    for adim in adimlar or []:
        for c in (adim.get("komutlar") or []) if isinstance(adim, dict) else []:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "image" and c.get("asset"):
                out.append(str(c["asset"]))
            if c.get("type") == "compare":
                out += [str(k["asset"]) for k in c.get("columns") or [] if isinstance(k, dict) and k.get("asset")]
    return list(dict.fromkeys(out))


def _anlatim_izle(r, ders, hedefler, gorseller=None):
    """tahta komutu gönderildi (r: ilk sonuç). Hedefleri bitince işaretlenmek üzere komut numarasıyla izlenir.
    Sunucu komutu beklettiyse (numarası yok, jetonu var) jetonla saklanır; anlatima_devam numarasını öğrenince izlenir.
    gorseller (4.1.3): bu çağrının gösterdiği görseller; anlatım bitince oturumda "gösterildi" diye işlenir."""
    if isinstance(r, dict) and r.get("durum") == "bekletildi" and r.get("bekletme") is not None:
        OTURUM.bekletildi(r["bekletme"], ders, hedefler)
        OTURUM.gorsel_bekletildi(r["bekletme"], ders, gorseller)
        return
    if not isinstance(r, dict) or r.get("gonderilmedi") or r.get("no") is None:
        return
    OTURUM.anlatim_bekliyor(int(r["no"]), ders, hedefler)
    OTURUM.gorsel_bekliyor(int(r["no"]), ders, gorseller)
    _anlatim_sonucu(r["no"], r)


def _anlatim_sonucu(no, r):
    """no'lu komutun görülen sonucu. "bitti": hedefleri anlatılmış sayılır. Sürüyorsa iz kalır. Başka her sonuçta
    (iptal, durduruldu, hata, bilinmiyor) iz silinir, hedef anlatılmış SAYILMAZ."""
    durum = r.get("durum") if isinstance(r, dict) else None
    if no is None or durum in ANLATIM_SURUYOR:
        return
    _gunluk_sonucu(no, r)
    iz = OTURUM.anlatim_al(int(no))
    if iz and durum == "bitti":
        ders, hedefler = iz
        # Öğrenci belirsizse (kimlik None) işaret yalnız bu çalıştırma için bellekte tutulur.
        OTURUM.anlatildi(OTURUM.kimlik or _oturum_kimligi(OTURUM.ogrenci), ders, hedefler)
    gorsel_izi = OTURUM.gorsel_al(int(no))
    if gorsel_izi and durum == "bitti":
        # Görseli gösteren anlatım tahtada bitti: görsel bu oturumda gösterilmiştir (oturum kapanınca kayda geçer).
        OTURUM.gosterildi(OTURUM.kimlik or _oturum_kimligi(OTURUM.ogrenci), gorsel_izi[0], gorsel_izi[1])


def _gorselleri_tara():
    """Bitişi tek tek beklenmemiş (bekle:false ile sıraya giren) görsel gösterimlerinin sonuçlarını sorar. Beklemez,
    öğrencinin sözüne dokunmaz. Bitmemiş olanlar izlenmeye devam eder."""
    _bitenleri_isle(OTURUM.bekleyen_gorsel_nolari())


def _hedefler(deger):
    if isinstance(deger, list):
        return [str(x).strip() for x in deger if str(x).strip()]
    return [x.strip() for x in str(deger or "").split(",") if x.strip()]


def once_anlat_denetle(a):
    """soru_sor gönderilmeden önce. Engel varsa sonuç sözlüğü, yoksa None döner. Emin olunamazsa engellemez."""
    hedefler = _hedefler(a.get("hedef"))
    ders = a.get("ders") or OTURUM.ders
    if not hedefler or not ders or not OTURUM.ogrenci:
        return None
    if re.match(r"\s*(ön|son)\s*test", str(a.get("etiket") or ""), re.I):
        return None
    if ders in OTURUM.vaka_dersleri or re.search(r"vaka", str(a.get("etiket") or ""), re.I):
        return None  # vaka çalışması uygulamadır; karar soruları engellenmez (Kemal, 29 Kasım)
    try:
        k = kayit_yukle(OTURUM.ogrenci, ders)
    except Exception:
        return None
    if k.get("mod", "once_anlat") != "once_anlat":
        return None
    anlatilan = OTURUM.anlatilanlar(k.get("_kimlik"), ders)
    eksik = []
    for h in hedefler:
        onceki = (k.get("hedefler") or {}).get(h) or {}
        if h in anlatilan or onceki.get("kanitlar") or onceki.get("durum") or onceki.get("yardimsiz_duzey") \
                or onceki.get("destekle_duzey"):
            continue
        eksik.append(h)
    if not eksik:
        return None
    return {"durum": "gonderilmedi", "neden": "once_anlat", "hedef": eksik,
            "not": ("Soru tahtaya gönderilmedi: çalışma modu 'önce anlat' ve %s bu oturumda henüz anlatılmadı. "
                    "Önce o bölümü tahta ile anlat (tahta çağrısına hedef: \"%s\" ekle), sonra soruyu yeniden sor. "
                    "Anlattıysan ama tahta çağrısında hedef vermediysen, kısa bir özet adımını hedefiyle gönder."
                    % (", ".join(eksik), eksik[0]))}


# ---------- Kural tablosu (4.1.3; düzenek: tools/kurallar.py) ----------
# Her satır: ad, ne zaman bakılır (hangi araçtan önce / sonra), koşul, etki (aracı durdur | sonuca `hatirlatma` ekle).
# Her kural ayarlar.json'dan tek tek kapatılır: "kural_<ad>": false (yoksa açık). İlk sürümde yalnız "önce anlat"
# durdurur; ötekiler yalnız hatırlatır (Fable incelemesi, Ö3 "Risk").
#
# Hatırlatma cümleleri eğitmen metnidir: Kemal Üstün 29 Kasım 2026'da kelimesi kelimesine onayladı
# (egitmenler/DEGISIKLIKLER.md). Onaysız değiştirilmez.
BITIS_ONERISI = ("Oturum yaklaşık 20 dakikadır sürüyor. Doğal bir durakta bir kez mola ya da bitiş öner; cevapla aynı "
                 "cümlede verme. Öğrenci 'devam' derse yeniden önerme.")
KAYIT_HATIRLATMASI = "Son üç cevap kayda işlenmedi; kayit_yaz ile işle."
BITIS_ONERISI_SN = 20 * 60   # etkin süre bunu geçince (bkz. tools/oturum.py, "Etkin süre nasıl ölçülür")
KAYITSIZ_CEVAP_SINIRI = 3
OLCME_ETIKETI = re.compile(r"\s*(ön|son)\s*test", re.I)  # "önce anlat" ile aynı ölçü: ölçme testi sorusu


def _oturum_anahtari():
    """Açık oturumun (öğrenci kimliği, ders) çifti; öğrenci belirsizse kimlik None (durum yalnız bellekte tutulur)."""
    return OTURUM.kimlik or _oturum_kimligi(OTURUM.ogrenci), OTURUM.ders


def _gonderilmedi(sonuc):
    """Araç tahtaya ulaşmadı mı? (sunucu kapalı, sayfa bağlı değil, öğrencinin sözü yüzünden gönderilmedi / bekletildi)"""
    return bool(sonuc.get("gonderilmedi")) or sonuc.get("durum") in ("bağlı değil", "sunucu kapalı", "bekletildi")


def bitis_onerisi_kurali(arac, a, sonuc):
    """Bitiş önerisi: etkin süre ~20 dakikayı geçtikten sonraki ilk tahta / bekle sonucunda, oturumda BİR kez.
    Sınav ya da ölçme testi sürerken, tahta moladayken ve araç tahtaya ulaşmadıysa söylenmez (sonraki sonuca kalır)."""
    kimlik, ders = _oturum_anahtari()
    if not ders or OTURUM.sessiz_mi() or _gonderilmedi(sonuc) or not OTURUM.su_an_etkin():
        return None
    if OTURUM.etkin_sure(kimlik, ders) < BITIS_ONERISI_SN or OTURUM.bitis_onerildi(kimlik, ders):
        return None
    OTURUM.bitis_onerisi_isle(kimlik, ders)
    return BITIS_ONERISI


def kayit_kurali(arac, a, sonuc):
    """Kayıt: cevaplanan (sonucu 'cevaplandi' olan) üç soru kayit_yaz ile işlenmediyse üçüncü cevabın sonucunda
    hatırlatır; sayaç sıfırlanır (aynı üç cevap için ikinci kez söylenmez). Cevap hangi araçta görülürse görülsün
    (soru_sor, bekle(no), tahta_durumu(no)) soru numarasıyla bir kez sayılır. Ölçme testi ve sınav soruları sayılmaz."""
    kimlik, ders = _oturum_anahtari()
    if not ders or sonuc.get("no") is None:
        return None
    cevaplandi = sonuc.get("durum") == "cevaplandi"
    if OTURUM.sessiz_mi() or (arac == "soru_sor" and OLCME_ETIKETI.match(str(a.get("etiket") or ""))):
        if arac == "soru_sor" or cevaplandi:  # sayılmayan soru: cevabı sonradan bekle(no) ile görülse de sayılmasın
            OTURUM.cevap_sayildi(kimlik, ders, int(sonuc["no"]), say=False)
        return None
    if not cevaplandi or OTURUM.cevap_sayildi(kimlik, ders, int(sonuc["no"])) < KAYITSIZ_CEVAP_SINIRI:
        return None
    OTURUM.kayit_islendi(kimlik, ders)
    return KAYIT_HATIRLATMASI


SEKIL_HATIRLATMASI = "Bu %s makalenin Şekil %s var (görsel: %s). Bu bölümü anlatırken göster."  # yer, N + iyelik eki, görsel adı


def _sekil_no_ekli(no):
    """Onaylı cümledeki "Şekil N'si": sayının okunuşuna uyan iyelik eki (1'i, 2'si, 3'ü, 6'sı, 9'u, 10'u, 40'ı...).
    Ek, sayının son sözcüğünün okunuşuna göre seçilir: bir, iki, üç, dört, beş, altı, yedi, sekiz, dokuz; sıfırla
    bitenlerde onlar basamağı (on, yirmi, otuz, kırk, elli, altmış, yetmiş, seksen, doksan), yüzler (yüz), binler (bin)."""
    s = str(no)
    if not s.isdigit():
        return s + "'si"
    n = int(s)
    birler = {1: "i", 2: "si", 3: "ü", 4: "ü", 5: "i", 6: "sı", 7: "si", 8: "i", 9: "u"}
    onlar = {1: "u", 2: "si", 3: "u", 4: "ı", 5: "si", 6: "ı", 7: "i", 8: "i", 9: "ı"}
    if n % 10:
        ek = birler[n % 10]
    elif n % 100:
        ek = onlar[(n // 10) % 10]
    elif n % 1000:
        ek = "ü"      # yüz
    else:
        ek = "i" if n else "ı"   # bin; sıfır
    return "%s'%s" % (s, ek)
SEKIL_NO = re.compile(r"(?<![a-zçğıöşü])(?:şekil|sekil|figure|figür|figur|fig\.?)\s*[-_ ]?\s*(\d+[a-z]?)\b", re.I)


def sekil_no(kimlik, baslik=None):
    """Makale şeklinin numarası ("Şekil N"deki N): başlıktaki "Şekil 2" / "Figure 2" / "Fig. 2" ya da görsel adındaki
    "sekil2" / "fig-2" kalıbından. Başka rakamdan (ör. "su2010-s3") numara ÇIKARILMAZ; bulunamazsa None."""
    for metin_ in (baslik, kimlik):
        e = SEKIL_NO.search(str(metin_ or ""))
        if e:
            return e.group(1)
    return None


def ders_sekilleri(ders):
    """Dersin makaleden şekilleri: {görsel adı: {baslik, no, hedef, kaynak, sayfa}} (tools/ders_modeli.py). Şeklin
    kendisi pakette yoktur; öğrencinin kendi PDF'inden çizilir. Ders okunamazsa boş."""
    out = {}
    try:
        gorseller = dersin_modeli(ders).gorseller()
    except Exception:
        return out
    for ad, g in gorseller.items():
        m = g.get("makaleden")
        if isinstance(m, dict) and m.get("kaynak"):
            out[ad] = {"baslik": g.get("baslik"), "no": sekil_no(ad, g.get("baslik")), "hedef": g.get("hedef"),
                       "kaynak": str(m["kaynak"]), "sayfa": m.get("sayfa")}
    return out


def _sayfadaki_sekiller(ders, sekiller, makale, sayfa):
    """Eğitmen makale'nin PDF'inin sayfa'sını okudu: o sayfadaki şekiller. Şeklin sayfası dersin sayfa numarasıdır;
    bu bilgisayardaki PDF kopyasındaki karşılığıyla karşılaştırılır (makale_sekil.pdf_sayfasi). Hedefin `sayfalar`
    alanı NOT bölümü sırasıdır, PDF sayfası değildir: burada kullanılmaz, ikisi birbirine çevrilmez."""
    out = []
    for ad, g in sekiller.items():
        if g["kaynak"] != str(makale):
            continue
        try:
            if makale_sekil.pdf_sayfasi(ders, g["kaynak"], g["sayfa"]) == int(sayfa):
                out.append(ad)
        except (TypeError, ValueError):
            continue
    return out


def makale_sekli_kurali(arac, a, sonuc):
    """Makale şekli: iki açık yoldan.
      (1) ders_oku(makale, sayfa): eğitmen bir makalenin PDF sayfasını okudu ve o sayfada şekil var  → "Bu sayfada ..."
      (2) tahta(hedef):            eğitmen bir hedefi anlatıyor ve o hedefe bağlı şekil var            → "Bu hedefte ..."
    Aynı şekil için oturumda BİR kez; şekil bu oturumda gösterildiyse ya da bu çağrının kendisi gösteriyorsa hiç.
    Numarası bilinmeyen şekil (bkz. sekil_no) için cümle kurulamaz, hatırlatılmaz. Yalnız açık oturumun dersinde."""
    kimlik, ders = _oturum_anahtari()
    if not ders or (a.get("ders") or ders) != ders or OTURUM.sessiz_mi():
        return None
    sekiller = ders_sekilleri(ders)
    if not sekiller:
        return None
    if arac == "ders_oku":
        if sonuc.get("makale") is None or sonuc.get("sayfa") is None:
            return None  # kaynağın paketteki sayfası (not bölümü) ya da ders özeti: PDF sayfası değil
        yer, adaylar, bu_cagri = "sayfada", _sayfadaki_sekiller(ders, sekiller, sonuc["makale"], sonuc["sayfa"]), []
    else:
        hedefler = _hedefler(a.get("hedef"))
        if not hedefler or _gonderilmedi(sonuc):
            return None
        yer, adaylar = "hedefte", [ad for ad, g in sekiller.items() if g["hedef"] in hedefler]
        bu_cagri = gosterilen_gorseller(a.get("adimlar"))
    if not adaylar:
        return None
    _gorselleri_tara()
    gecilen = set(OTURUM.gosterilenler(kimlik, ders)) | set(OTURUM.hatirlatilanlar(kimlik, ders)) | set(bu_cagri)
    yeni = [ad for ad in adaylar if ad not in gecilen and sekiller[ad]["no"]]
    if not yeni:
        return None
    OTURUM.hatirlatildi(kimlik, ders, yeni)
    return [SEKIL_HATIRLATMASI % (yer, _sekil_no_ekli(sekiller[ad]["no"]), ad) for ad in yeni]


KURALLAR = kurallar_.Tablo([
    kurallar_.Kural("once_anlat", kurallar_.ONCE, ("soru_sor",), lambda arac, a, sonuc: once_anlat_denetle(a),
                    kurallar_.DURDUR, "Önce-anlat kipinde anlatılmamış ve hiç çalışılmamış hedefin sorusu gönderilmez."),
    kurallar_.Kural("makale_sekli", kurallar_.SONRA, ("ders_oku", "tahta"), makale_sekli_kurali,
                    kurallar_.HATIRLAT, "Şekli olan makale sayfası okununca ya da şeklin hedefi anlatılınca hatırlatır."),
    kurallar_.Kural("kayit", kurallar_.SONRA, ("soru_sor", "bekle", "tahta_durumu"), kayit_kurali,
                    kurallar_.HATIRLAT, "Üç cevap kayda işlenmediyse hatırlatır."),
    kurallar_.Kural("bitis_onerisi", kurallar_.SONRA, ("tahta", "bekle", "dinle"), bitis_onerisi_kurali,
                    kurallar_.HATIRLAT, "Etkin süre ~20 dakikayı geçince oturumda bir kez mola / bitiş önerisini hatırlatır."),
], ayar_oku=lambda anahtar, varsayilan=None: _ayar(anahtar, varsayilan))


def tahta_etkin_mi():
    """Tahta sayfası bağlı VE mola verilmemiş mi? Sunucunun bildiği iki şey: sayfa bağlı mı (bagli) ve sayfanın son
    bildirdiği durumda mola var mı (sayfa.mola). Sunucu kapalıysa ya da ikisinden biri bilinmiyorsa etkin sayılmaz.
    Yalnız okur: bekleyen sözü almaz (durum?al=1 değil)."""
    try:
        d = _ham_istek("durum", zaman=2)
    except Exception:
        return False
    sayfa = d.get("sayfa") if isinstance(d, dict) else None
    return isinstance(sayfa, dict) and d.get("bagli") is True and sayfa.get("mola") is False


def etkin_ornekle():
    """Etkin süre için bir örnek alır (tools/oturum.py, "Etkin süre nasıl ölçülür"). Her araç çağrısının başında ve
    sonunda, ayrıca hatırlatma kurallarına bakılmadan hemen önce çağrılır. Oturum açık değilse sunucuya sorulmaz."""
    if not OTURUM.ders:
        return
    try:
        OTURUM.ornek(tahta_etkin_mi())
    except Exception:
        pass  # süre ölçülemese de ders sürer


def _sonuc_sozlugu(r):
    """Araç sonucunun (metin() çıktısı) taşıdığı sözlük; sonuç tek bir JSON metin parçası değilse ya da hataysa None."""
    try:
        if r.get("isError") or len(r["content"]) != 1 or r["content"][0].get("type") != "text":
            return None
        veri = json.loads(r["content"][0]["text"])
    except Exception:
        return None
    return veri if isinstance(veri, dict) else None


def kuralli(arac, f):
    """f aracını kural tablosundan geçirir: önce "once" kuralları (biri durdurursa araç çalışmaz), araç, sonra "sonra"
    kuralları (cümleleri sonuca `hatirlatma` olarak eklenir). Tabloda bu araç için satır yoksa f olduğu gibi döner."""
    if not (KURALLAR.bakilir_mi(kurallar_.ONCE, arac) or KURALLAR.bakilir_mi(kurallar_.SONRA, arac)):
        return f

    def g(a):
        engel, hatirlatmalar = KURALLAR.once(arac, a)
        if engel is not None:
            return metin(engel)
        r = f(a)
        if not hatirlatmalar and not KURALLAR.bakilir_mi(kurallar_.SONRA, arac):
            return r
        veri = _sonuc_sozlugu(r)
        if veri is None:
            return r  # görüntü, düz yazı ya da hata: sonuca dokunulmaz
        etkin_ornekle()  # uzun süren araçtan (anlatım, bekleme) sonra süre güncel olsun
        hatirlatmalar = hatirlatmalar + KURALLAR.sonra(arac, a, veri)
        if not hatirlatmalar:
            return r
        veri["hatirlatma"] = kurallar_.birlestir(hatirlatmalar)
        return metin(veri)
    g.__name__ = getattr(f, "__name__", arac)
    g.kuralsiz = f
    return g


def gosterilenleri_kayda_isle(k, ders):
    """Bu oturumda tahtada gösterilen görselleri öğrencinin kaydına işler: k["gosterilen_gorseller"] = {görsel: ilk
    gösterildiği gün} (dersin bütün oturumlarının birikimi). Oturum kapanışı ayrı bir olay olmadığı için her kayit_yaz
    ve ders_bitir'de işlenir. Alan boş da olsa yazılır: alanı OLMAYAN kayıt 4.1.3 öncesidir, gösterilenler bilinmiyordur
    (rapor o kayıtta "gösterilmeyen şekiller" demez). Eski kayıtlar olduğu gibi okunur."""
    try:
        _gorselleri_tara()  # bekle:false ile sıraya girip biten gösterimler de sayılsın
    except Exception:
        pass
    onceki = k.get("gosterilen_gorseller")
    g = dict(onceki) if isinstance(onceki, dict) else {}
    oturumda = OTURUM.gosterilenler(k.get("_kimlik"), ders) if ders else []
    for ad in oturumda:
        g.setdefault(ad, bugun())
    k["gosterilen_gorseller"] = g
    return oturumda


def ar_kayit_oku(a):
    _oturum_isle(a)
    k = kayit_yukle(a.get("ogrenci"), a.get("ders"))
    eg = egitmen_json(a.get("ders"))
    out = kayit_ozeti(k, eg)
    out["ogrenci_kimligi"] = k["_kimlik"]
    if k.get("deneme"):
        out["deneme"] = True
    if a.get("ayrinti"):
        out["kayit"] = kayit_temiz(k)
    return metin(uyari_ekle(out, k))


def ar_kayit_yaz(a):
    _oturum_isle(a)
    k = kayit_yukle(a.get("ogrenci"), a.get("ders"))
    eg = egitmen_json(a.get("ders")) or {}
    gecerli = {x["id"] for x in eg.get("hedefler", [])}
    uyarilar = []
    b = bugun()
    for g in a.get("hedefler") or []:
        hid = g.get("id")
        if gecerli and hid not in gecerli:
            uyarilar.append("Bilinmeyen hedef: %s" % hid)
            continue
        v = k["hedefler"].setdefault(hid, {"kutu": 0, "kanitlar": []})
        duzey = g.get("duzey")
        if duzey and duzey not in BLOOM:
            uyarilar.append("Geçersiz Bloom düzeyi: %s" % duzey)
            duzey = None
        iskele = g.get("iskele")
        if iskele is not None and iskele not in ISKELE:
            uyarilar.append("Geçersiz iskele basamağı: %s (S0–S4 olmalı)" % iskele)
            iskele = None
        if iskele and not g.get("yardim"):
            g["yardim"] = "yardimsiz" if iskele == "S0" else "destekle"
        elif iskele and (iskele == "S0") != (g.get("yardim") == "yardimsiz"):
            uyarilar.append("%s: yardim (%s) ile iskele (%s) uyuşmuyor; iskele esas alındı" % (hid, g.get("yardim"), iskele))
            g["yardim"] = "yardimsiz" if iskele == "S0" else "destekle"
        yardimsiz = g.get("yardim") == "yardimsiz"
        if duzey:
            alan = "yardimsiz_duzey" if yardimsiz else "destekle_duzey"
            if BLOOM.index(duzey) >= BLOOM.index(v.get(alan) or "hatirla") or not v.get(alan):
                v[alan] = duzey
        if g.get("durum"):
            v["durum"] = g["durum"]
        elif duzey:
            hedef = next((x.get("bloom") for x in eg.get("hedefler", []) if x["id"] == hid), None)
            if yardimsiz and g.get("dogru", True) and hedef in BLOOM and BLOOM.index(duzey) >= BLOOM.index(hedef):
                v["durum"] = "bagimsiz_yapti"
            elif v.get("durum") != "bagimsiz_yapti":
                v["durum"] = "destekle_yapti" if not yardimsiz else "devam_ediyor"
        if duzey or g.get("tur") == "geri_cagirma":
            # Aralıklı tekrar: yardımsız başarı bir üst kutu; yalnız genel yönlendirmeyle (S1) başarı kutuyu korur;
            # başarısızlık ya da daha fazla yardım 1. kutu.
            v["kutu"] = yeni_kutu(v.get("kutu", 0), g.get("dogru", True), yardimsiz, iskele)
            v["sonraki_tekrar"] = gun_ekle(b, TEKRAR_GUN[v["kutu"]])
        v["son"] = b
        if g.get("kanit"):
            v["kanitlar"] = (v.get("kanitlar") or [])[-9:] + [
                {"tarih": b, "tur": g.get("tur", "yanit"), "duzey": duzey, "yardim": g.get("yardim"),
                 **({"iskele": iskele} if iskele else {}), "solo": g.get("solo"), "dogru": g.get("dogru"), "ozet": g["kanit"]}]
    for y in a.get("yanilgilar") or []:
        v = k["yanilgilar"].setdefault(y.get("id"), {"durum": "acik", "ilk": b})
        v["durum"] = y.get("durum", v["durum"])
        if y.get("not"):
            v["not"] = y["not"]
        v["son"] = b
    for g in a.get("guven") or []:
        k["guven"].append(dict(g, tarih=b))
    for s in a.get("sorular") or []:
        k["sorular"].append(dict(s, tarih=b))
    for t in a.get("testler") or []:
        k["testler"].append(dict(t, tarih=b))
    for c in a.get("cevaplar") or []:
        c = dict(c, tarih=b, saat=time.strftime("%H:%M"))
        if c.get("bloom") and c["bloom"] not in BLOOM:
            uyarilar.append("Geçersiz Bloom düzeyi: %s" % c["bloom"])
            c.pop("bloom")
        try:
            c["puan"] = float(c.get("puan", 1 if c.get("dogru") else 0))
            c["en_yuksek"] = float(c.get("en_yuksek") or 1)
        except (TypeError, ValueError):
            uyarilar.append("Cevap puanı sayı olmalı: %s" % c.get("soru"))
            continue
        k.setdefault("cevaplar", []).append(c)
    if a.get("vaka_sonucu"):
        k.setdefault("vakalar", []).append(dict(a["vaka_sonucu"], tarih=b))
    if a.get("mod") in ("once_anlat", "once_yanitla"):
        k["mod"] = a["mod"]
    if "mola" in a:
        k["mola"] = a.get("mola")
    damga = damgala(k, a.get("ders"), eg, b)
    oturumda_gosterilen = gosterilenleri_kayda_isle(k, a.get("ders"))
    if a.get("oturum"):
        o = dict(a["oturum"], tarih=b, surum=damga)
        # Oturum özeti (4.1.3, yalnız ek alan): bu oturumda gösterilen görseller ve bitiş önerisinin saati.
        if oturumda_gosterilen:
            o["gosterilen_gorseller"] = oturumda_gosterilen
        onerildi = OTURUM.bitis_onerisi_saati(k.get("_kimlik"), a.get("ders"))
        if onerildi:
            o["bitis_onerisi"] = time.strftime("%H:%M", time.localtime(onerildi))
        if k["oturumlar"] and k["oturumlar"][-1].get("tarih") == b and not a["oturum"].get("yeni"):
            k["oturumlar"][-1].update(o)
        else:
            k["oturumlar"].append(o)
    yol = kayit_kaydet(k)
    if a.get("cevaplar") or a.get("hedefler"):
        OTURUM.kayit_islendi(*_oturum_anahtari())  # cevaplar kayda işlendi: kayıt hatırlatmasının sayacı sıfırlanır
    out = {"durum": "kaydedildi", "dosya": yol, "ozet": kayit_ozeti(k, eg)}
    if uyarilar:
        out["uyarilar"] = uyarilar
    return metin(uyari_ekle(out, k))


def ar_rapor_yaz(a):
    ders = a.get("ders")
    k = kayit_yukle(a.get("ogrenci"), ders)
    eg = egitmen_json(ders) or {}
    hed = {x["id"]: x for x in eg.get("hedefler", [])}
    dm = (k.get("surumler") or [{}])[-1]
    y = ["# Çalışma raporu — %s" % (eg.get("baslik") or ders), "",
         "Öğrenci: %s · Tarih: %s · Eğitmen: %s · Oturum sayısı: %d" % (
             k["ogrenci"], bugun(), EGITMENLER.get(dm.get("egitmen") or eg.get("egitmen"), "-"),
             len(k.get("oturumlar", []))),
         ""]
    if dm:
        y += ["Program sürümü: %s · Eğitmen metni: %s" % (dm.get("program"), dm.get("kural_izi")), ""]
    y += ["Bu rapor not için değildir. Öğrencinin bilgisayarında üretildi; otomatik gönderilmedi.", ""]
    if k.get("deneme"):
        y += ["> **DENEME KAYDI:** öğretmen denemesidir; araştırma verisine katılmaz.", ""]
    y += [
         "## Öğretmen özeti", "", (a.get("ogretmen_ozeti") or "(özet yazılmadı)").strip(), ""]
    y += ["## Hedefler", "", "| Hedef | Hedef düzey | Yardımsız ulaşılan | Destekle ulaşılan | Durum | Sonraki tekrar |",
          "| --- | --- | --- | --- | --- | --- |"]
    for hid, h in hed.items():
        v = k["hedefler"].get(hid, {})
        y.append("| %s %s | %s | %s | %s | %s | %s |" % (hid, h.get("baslik", ""), BLOOM_AD.get(h.get("bloom"), "-"),
                 BLOOM_AD.get(v.get("yardimsiz_duzey"), "-"), BLOOM_AD.get(v.get("destekle_duzey"), "-"),
                 DURUM_AD.get(v.get("durum", "ele_alinmadi"), v.get("durum")), v.get("sonraki_tekrar") or "-"))
    yan = {x["id"]: x for x in eg.get("yanilgilar", [])}
    if k["yanilgilar"]:
        y += ["", "## Yanılgılar", ""]
        for yid, v in k["yanilgilar"].items():
            y.append("- **%s** (%s): %s%s" % (yid, v.get("durum"), yan.get(yid, {}).get("metin", ""),
                                              (" — " + v["not"]) if v.get("not") else ""))
    yanlis_emin = [g for g in k.get("guven", []) if g.get("guven") == "emin" and g.get("dogru") is False]
    if k.get("guven"):
        y += ["", "## Güven ve doğruluk (olgu ve yanılgı soruları)", "",
              "Toplam %d güven sorusu; emin ama yanlış: %d." % (len(k["guven"]), len(yanlis_emin))]
        for g in yanlis_emin:
            y.append("- %s: %s" % (g.get("hedef", ""), g.get("soru", "")))
    if k.get("sorular"):
        y += ["", "## Öğrencinin soruları (notta olmayanlar ve ilginç olanlar)", ""]
        for s in k["sorular"]:
            y.append("- %s%s" % (s.get("soru", ""), " — kaynakta yok" if s.get("kaynakta_yok") else ""))
    if k.get("testler"):
        y += ["", "## Ölçme testleri (pilot)", "",
              "| Tarih | Test | Form | Puan | Emin ama yanlış | Seçilen yanılgılar |", "| --- | --- | --- | --- | --- | --- |"]
        for t in k["testler"]:
            y.append("| %s | %s%s | %s | %s / %s | %s | %s |" % (
                t.get("tarih"), TEST_AD.get(t.get("tur"), t.get("tur")), " (yarım)" if t.get("yarim_kaldi") else "",
                t.get("form", "-"), t.get("puan", t.get("dogru")), t.get("toplam"),
                t.get("emin_ama_yanlis", "-"), ", ".join(t.get("secilen_yanilgilar") or []) or "-"))
    if k.get("cevaplar"):
        kr = karne_.hesapla(k, karne_.ders_hedefleri(ders_yolu(ders)), bugun())
        y += ["", "## Bloom düzeyine göre başarı", ""] + karne_.bloom_tablosu(kr["bloom"])
        if kr["tehlikeli_secimler"]:
            y += ["", "Vakalarda hastaya zarar verebilecek seçim sayısı: %d" % len(kr["tehlikeli_secimler"])]
    for baslik, alan in (("Öğrenme güçlükleri", "guclukler"), ("Eğitmen için iyileştirme önerileri", "oneriler"),
                         ("Öğrencinin geri bildirimi", "geri_bildirim")):
        if a.get(alan):
            y += ["", "## " + baslik, "", a[alan].strip()]
    y += ["", "---", "Eğitmenin kendi değerlendirmesi bağımsız bir ölçüm değildir. Kalıcılık ancak sonraki oturumlardaki "
          "yardımsız geri çağırmayla gösterilir."]
    yol = depo().metin_yaz(k["_kimlik"], "raporlar", "%s_%s.md" % (ders, time.strftime("%Y-%m-%d_%H%M")),
                           "\n".join(y) + "\n")
    return metin(uyari_ekle({"durum": "yazıldı", "dosya": yol,
                             "not": "Öğrenciye dosyanın yerini söyle; isterse öğretmenine kendisi gönderir."}, k))


# ---------- Bilgi bankası ----------
_MODEL = None


def anlam_modeli():
    global _MODEL
    if _MODEL is None:
        try:
            _MODEL = bilgi_bankasi.AnlamModeli()
        except Exception as e:  # model bozuksa sözcük aramasıyla sürdür
            _MODEL = type("Yok", (), {"hazir": False, "neden": str(e)})()
    return _MODEL


_DIZIN_KILIDI = threading.Lock()
_ANLAM_IS = {"calisiyor": False, "hata": None}


def anlam_dizini_arka_planda(model):
    """Anlam vektörü eksik dersleri arka planda işler (aynı anda tek iş)."""
    if _ANLAM_IS["calisiyor"]:
        return

    def is_():
        try:
            with _DIZIN_KILIDI:
                bilgi_bankasi.dizinle(model=model, sessiz=True)
            _ANLAM_IS["hata"] = None
        except Exception as e:  # arama sözcükle sürer
            _ANLAM_IS["hata"] = str(e)
        finally:
            _ANLAM_IS["calisiyor"] = False

    _ANLAM_IS["calisiyor"] = True
    threading.Thread(target=is_, daemon=True, name="anlam-dizini").start()


_ANLAM_KURULUM = {"durum": None}  # None | "kuruluyor" | "bitti" | "hata"


def anlam_kurulumu_arka_planda():
    """Anlam araması kurulu değilse (ör. tek tuşla güncellenmiş eski kurulum) bir kez arka planda kurar.
    Kurulum bitince model yeniden yüklenir; o zamana dek arama sözcük + terim eşlemesiyle sürer."""
    if _ANLAM_KURULUM["durum"] or os.environ.get("KLINIK_KOC_ANLAM_KURMA"):
        return

    def is_():
        global _MODEL
        try:
            gunluk = os.path.join(veri_yeri.veri_kok(), "anlam-kurulumu.log")
            os.makedirs(os.path.dirname(gunluk), exist_ok=True)
            with open(gunluk, "w", encoding="utf-8") as f:
                kod = subprocess.call([sys.executable, os.path.join(KOK, "tools", "bilgi_bankasi.py"), "--kur-anlam"],
                                      stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=3600)
            _ANLAM_KURULUM["durum"] = "bitti" if kod == 0 else "hata"
        except Exception:
            _ANLAM_KURULUM["durum"] = "hata"
        if _ANLAM_KURULUM["durum"] == "bitti":
            _MODEL = None  # bir sonraki aramada yeni model yüklenir

    _ANLAM_KURULUM["durum"] = "kuruluyor"
    threading.Thread(target=is_, daemon=True, name="anlam-kurulumu").start()


def ar_bilgi_ara(a):
    sorgu = (a.get("sorgu") or "").strip()
    if not sorgu:
        raise ValueError("sorgu gerekli")
    if a.get("ders"):
        ders_yolu(a["ders"])
    model = anlam_modeli()
    # Değişen dersler her aramadan önce sözcük dizinine eklenir (hızlı; değişmeyenler atlanır). Anlam vektörleri
    # uzun sürebilir (büyük bir makale paketinde dakikalar): onlar arka planda hesaplanır, arama beklemez.
    if _DIZIN_KILIDI.acquire(timeout=2):  # arka plandaki anlam işi sürüyorsa beklemeden mevcut dizinde ara
        try:
            bilgi_bankasi.dizinle(sessiz=True)
        finally:
            _DIZIN_KILIDI.release()
    if model.hazir:
        anlam_dizini_arka_planda(model)
    else:
        anlam_kurulumu_arka_planda()
    k = max(1, min(int(a.get("k") or 6), 15))
    sonuclar, oz = bilgi_bankasi.ara_ve_dayanak(sorgu, a.get("ders"), a.get("tur"), k, model=model)
    out = {"sorgu": sorgu, "anlam_aramasi": "açık" if model.hazir else "kapalı (yalnız sözcük araması)",
           "dayanak": oz["dayanak"]}
    if not model.hazir and _ANLAM_KURULUM["durum"] == "kuruluyor":
        out["anlam_aramasi"] += "; arka planda kuruluyor (bir kez, ~120 MB), birkaç dakika sonra açılır"
    esler = bilgi_bankasi.ingilizce_karsiliklar(sorgu)
    if esler:
        out["terim_eslemesi"] = sorted({" ".join(e) for v in esler.values() for e in v})
    if model.hazir and _ANLAM_IS["calisiyor"]:
        out["anlam_dizini"] = ("hazırlanıyor: yeni eklenen metinler şimdilik yalnız sözcük aramasında; birkaç dakika "
                               "sonra anlam aramasına da girer")
    if DAYANAK_TALIMAT.get(oz["dayanak"]):
        out["talimat"] = DAYANAK_TALIMAT[oz["dayanak"]]
    out["dayanak_olcumu"] = {x: oz[x] for x in ("en_iyi_benzerlik", "en_iyi_kapsam", "sozcuk_eslesen_sayi")}
    out["sonuclar"] = sonuclar
    if not sonuclar:
        out["not"] = "Sonuç yok. Başka sözcüklerle ya da daha kısa bir sorguyla dene; yine yoksa 'kaynaklarda bulamadım' de."
    return metin(out)


DAYANAK_TALIMAT = {
    "yok": "Kaynakta bu soruya dayanak bulunamadı. Ders dışı bilgi verme; ortak kurallar §1'i uygula "
           "(\"Bu sorunun cevabı ders kaynağında yer almıyor.\"). Sorgu çok kısa ya da farklı sözcüklerle yazıldıysa "
           "bir kez başka sözcüklerle yeniden arayabilirsin.",
    "zayif": "Dayanak zayıf. Yalnız parçanın açıkça söylediğini aktar; kalanını 'kaynakta yok' diye ayır.",
}


# ---------- Vakalar ----------
VAKA_TALIMAT = """Vakayı şöyle yürüt (vaka bir sınav değil, klinik akıl yürütme alıştırmasıdır):
- Önce hastayı tanıt: yaş aralığı, şikâyet (hastanın sözleriyle), öykü ve 'acilis: baslangic' bulguları. Başlığı,
  tanıyı ve doğru seçenekleri söyleme. Vaka kurgusalsa bir kez "kurgusal vaka" de; öğretmen onayı yoksa "taslak".
- Düğümleri baslangic'tan başlayarak sırayla aç. Her düğümde önce 'anlat', sonra 'soru'.
- veri düğümü: Öğrenci hangi muayeneyi isterse yalnız o bulguyu ver. gerekli_bulgular'ın hepsi istenmeden geçme;
  eksik kalan için önce ipucu ver. İstenmeyen bulguyu kendiliğinden söyleme.
- karar düğümü: Seçenekleri soru_sor ile tahtada göster, 'dogru' alanını VERME (geri bildirimi sen vereceksin).
  Seçimden sonra o seçeneğin geribildirim'ini söyle. sonuc dogru ise (gerekce_iste false değilse) "Neden?" diye
  gerekçesini iste. yanlis ise sıradaki ipucunu ver ve aynı düğümde yeniden sor. tehlikeli ise nedenini sakin ve
  açık söyle; hastaya ne olacağını anlat. kabul ise neden en iyi seçenek olmadığını söyle ve sonraki'ye geç.
- acik düğümü: Öğrencinin cevabını rubrik ölçütlerine göre sessizce puanla. Sonra hangi ölçütleri karşıladığını
  (adıyla) ve eksik kalanları söyle, ardından ornek_cevap'ı "Öğretmenin örnek cevabı" diye göster (tahtada text).
  Zorunlu ölçüt eksikse bir kez daha denemesini iste.
- Takılma: Aynı düğümde iki denemede ilerleyemezse ya da "bilmiyorum" derse vakayı beklet: "Bunu birlikte
  hatırlayalım" de, takilirsa.bolum'u ders_oku ile oku ve o bölümü 2–4 adımda tahtada kısaca yeniden anlat
  (takilirsa.not'a odaklan). Sonra aynı düğüme dön ve soruyu küçültüp yeniden sor.
- Her cevaptan sonra kayit_yaz ile cevaplar listesine işle: soru (düğüm başlığı), vaka, dugum, hedef, bloom, tur
  (vaka_karar|vaka_acik|vaka_veri), puan, en_yuksek (karar: 1, acik: rubrik toplamı, veri: gerekli bulgu sayısı),
  ilk_deneme, ipucu, tehlikeli, karsilanan_olcutler, eksik_olcutler.
- son düğümünde 'anlat'ı söyle, kapanis.ozet ve ogrenme_noktalari ile toparla, kayit_yaz'a vaka_sonucu yaz
  (yeniden_anlatilan_bolumler dahil).
- Kapanışta bir "Ya şöyle olsaydı?" sorusu sor: vakanın tek bir bulgusunu değiştir (ör. "ateş de olsaydı",
  "lezyon dişetiyle sınırlı kalsaydı") ve tanının ya da tedavinin nasıl değişeceğini sor. Değiştirdiğin bulgu, ders
  kaynağında ya da vaka kartında tabloları birbirinden ayıran bir bulgu olarak geçmeli; kaynakta olmayan senaryo
  kurma. Bir soru yeter; cevabı kayit_yaz içinde uygulama türüyle işle.
- Sonra karnesini görmek isteyip istemediğini sor.
- Görseli göstermeden önce gorsel_bak ile bak; gorsel_aciklama'nın ötesinde yorum yapma."""


def vaka_yolu(ders, vaka):
    if not vaka or any(c in vaka for c in "/\\.") or vaka.startswith("_"):
        raise ValueError("Geçersiz vaka kimliği")
    return ders_yolu(ders, "vakalar", vaka + ".json")


def ar_vakalar(a):
    ders = a.get("ders")
    out = []
    for yol in sorted(glob.glob(ders_yolu(ders, "vakalar", "*.json"))):
        try:
            v = _json_oku(yol)
        except ValueError:
            out.append({"vaka": os.path.basename(yol), "hata": "okunamadı"})
            continue
        out.append({"vaka": v.get("id"), "baslik": v.get("baslik"), "duzey": v.get("duzey"), "sure_dk": v.get("sure_dk"),
                    "hedefler": v.get("hedefler"), "kurgusal": v.get("kurgusal"),
                    "ogretmen_onayi": bool((v.get("ogretmen_onayi") or {}).get("onaylandi"))})
    return metin({"ders": ders, "vakalar": out} if out else {"ders": ders, "vakalar": [], "not": "Bu derste vaka kartı yok."})


def ar_vaka_oku(a):
    import vaka_denetle
    yol = vaka_yolu(a.get("ders"), a.get("vaka"))
    if not os.path.exists(yol):
        raise ValueError("Vaka yok. vakalar aracıyla listeye bak.")
    hatalar, uyarilar, v = vaka_denetle.denetle(yol)
    if not hatalar and a.get("ders"):
        OTURUM.vaka_dersleri.add(a.get("ders"))  # Kemal, 29 Kasım: vaka karar soruları "önce anlat"tan muaf
    if hatalar:
        return metin({"durum": "kullanılamaz", "hatalar": hatalar,
                      "not": "Bu vaka kartında hata var; öğrenciye açma. Öğretmen tools/vaka_denetle.py ile düzeltmeli."}, hata=True)
    return metin({"talimat": VAKA_TALIMAT, "vaka": v, "uyarilar": uyarilar or None})


def ar_karne(a):
    ders = a.get("ders")
    k = kayit_yukle(a.get("ogrenci"), ders)
    hedefler = karne_.ders_hedefleri(ders_yolu(ders))
    sonuc = karne_.hesapla(k, hedefler, bugun())
    out = {"karne": sonuc}
    if a.get("yaz"):
        d = egitmen_json(ders) or {}
        baslik = d.get("baslik") or ders_json(ders).get("title")
        out["dosya"] = depo().metin_yaz(k["_kimlik"], "karneler", "%s_%s.md" % (ders, time.strftime("%Y-%m-%d_%H%M")),
                                        karne_.markdown(sonuc, baslik, bugun()))
    out["not"] = ("Öğrenciye karnenin özetini 3–5 cümleyle, cesaretlendirici ve somut söyle: en güçlü hedef, "
                  "geliştirilecek hedef ve bir sonraki adım. Puanı not gibi sunma. İstersen tahtada table ile göster.")
    return metin(uyari_ekle(out, k))


# ---------- Sınav: Nilgün ----------
# Nilgün yalnız öğrenci isteyince açılır; öğrencinin öz denetimi ve sınava hazırlığı içindir (Kemal Üstün,
# 27 Kasım 2026). Sonuç öğrencinin bilgisayarında kalır: öğretmene gitmez, anonim araştırma aktarımına girmez,
# ders kaydındaki hedef düzeylerini değiştirmez. Mantık tools/sinav.py'de; burada dosya ve araç işleri var.
NILGUN = "nilgun"
NILGUN_AD = "Nilgün (sınav)"

SINAV_HAZIRLIK_TALIMAT = """Sen artık Nilgün'sün; 'kurallar' alanındaki metne uy. Sınavı şu sırayla hazırla:
1. Öğrenciye hazırlığın birkaç dakika süreceğini söyle; tahtayi_ac ile tahtayı aç.
2. Her hedefin kaynak sayfalarını ders_oku ile oku (hedefin 'kaynak' alanı sayfaları söyler). Okumadığın sayfadan
   soru kurma; öğretmen notlarına uy.
3. Her hedef için soru yaz: duzey 'hedef' (hedefin Bloom düzeyinde), 'alt' (bir alt düzeyde) ve tam sınavda 'ust'
   (bir üst düzeyde; kısa sınavda yazma). 'onayli_sorular' içinde hedefe uyan soru varsa onu metnini değiştirmeden
   kullan. Her soruya: anahtar (beklenen cevabın maddeleri; her maddenin kaynak sayfası; kaynağın sözlerine yakın
   yaz), olcutler (2–6 ölçüt; olmazsa olmazlar zorunlu: true) ve istersen tam_icin (tam cevap için en az ölçüt sayısı).
4. Soruları sinav_plani_kaydet ile gönder. Reddedilen soru olursa nedenini oku, düzelt ve planın TAMAMINI yeniden
   gönder (en çok iki kez). Bir hedef için kaynağa dayanan soru kuramıyorsan o hedefi cikarilan_hedefler ile çıkar
   ve nedenini yaz; raporda görünür. Kaynakta yazmayan şeyi sorma.
5. Plan 'hazir' dönünce öğrenciye kaç hedef sorulacağını, yaklaşık süreyi ve kuralı söyle (ipucu yok, sonuçlar
   sonda). "Yüz üzerinden kaç bekliyorsun?" diye sor ve cevabı sinav_baslat'a tahmin olarak ver.
Cevap anahtarını, ölçütleri ve puanı sınav bitene kadar öğrenciye söyleme, tahtaya yazma."""

SINAV_YURUTME_TALIMAT = """Sınav başladı. Her soruda:
- Tahtaya yalnız soruyu yaz (tahta: clear, title, text) ve sesli sor; cevabı bekle ile al. Öğrencinin cevabı
  kendiliğinden gönderilmez: düzeltip "Cevapla" dediği metin gelir.
- Cevap gelince yalnız "Aldım." de. Cevap kısa kaldıysa en çok bir izleme sorusu sor ("Neden?"); yeni bilgi verme.
- Güveni sor: soru_sor ile secenekler ["Tahmin", "Biraz", "Emin"], etiket "Ne kadar eminsin?" (dogru ve aciklama verme).
- sinav_cevap çağır: no, cevap (öğrencinin sözü, kelimesi kelimesine), karsilanan (karşılanan ölçütlerin id'leri;
  emin değilsen karşılanmadı say), guven. Sıradaki soruyu araç verir; soruyu kendin seçme, sırayı değiştirme.
- "bitti: true" dönünce sinav_bitir çağır. Öğrenci bırakmak isterse sinav_bitir(yarim: true)."""

SINAV_SONUC_TALIMAT = """Sınav bitti; tonun artık açık sözlü ve yapıcı. Şu sırayla söyle (tahtada table kullanabilirsin):
1. Puan ve öğrencinin tahminiyle farkı. Puanı not gibi sunma; "bugünkü durumun" de.
2. Emin ama yanlış cevaplar: beklenen cevabı sayfasıyla göster.
3. Her soru için beklenen cevap, karşılanan ve eksik ölçütler (kısa).
4. Güçlü ve zayıf hedefler; önceki sınavı varsa yalnız kendi önceki sonucuyla karşılaştır.
5. Çalışma tavsiyesi: 'tavsiye' alanındaki hedefleri ve eğitmeni söyle, yeniden sınav gününü öner.
6. Kaçırılan soruların tekrar kartına yazıldığını söyle. Rapor dosyası öğrencinin bilgisayarında durur.
Ders anlatma; öğretimi dersin eğitmenine bırak. Öğrenci itiraz ederse ilgili kaynak sayfasını göster; haklıysa söyle."""


# Öğrencinin kendi makalelerinden yapılan sınavda (4.1.3) yukarıdaki talimatlara eklenen bölümler. Ders paketinden
# yapılan sınavın talimatı değişmez. (Kural: egitmenler/nilgun.md, "Kaynağa bağlılık"; Kemal Üstün, 29 Kasım 2026.)
SINAV_HAZIRLIK_KENDI_EK = """Bu sınav öğrencinin kendi makalelerinden yapılıyor ('sinav.makaleler'). Yukarıdaki adımlara şu farklarla uy:
- Hazır hedef ve öğretmenin onayladığı soru yok; hedefleri sen önerirsin. Önce her makalenin metinli sayfalarını
  ders_oku(ders='kendi-makalelerim', makale=<kimlik>, sayfa=<n>) ile oku.
- En çok 'en_cok_hedef' kadar hedef öner. Her hedef: id (N1, N2 …), makale (makalenin kimliği), baslik (öğrencinin
  yapabilmesi gereken iş, tek cümle), bloom ('bloom_sirasi' içinden) ve sayfalar (hedefin dayandığı, okuduğun sayfalar).
- Hedefleri sinav_plani_kaydet'in hedefler alanıyla, sorularla birlikte gönder. Sorularda ders 'kendi-makalelerim',
  hedef senin verdiğin id'dir; anahtarın her maddesinin sayfası o hedefin makalesindeki sayfadır. Program hedef
  sayfalarının o makalede olduğunu denetler; hata dönerse düzelt ve planın tamamını yeniden gönder.
- Dayanak yalnız bu makalelerde aranır. Dayanağı zayıf soru bu sınavda reddedilmez; raporda 'program doğrulayamadı'
  diye işaretlenir. Dayanağı olmayan soru bu sınavda da reddedilir.
- Sınavdan önce öğrenciye hedefleri öğretmenin değil senin belirlediğini söyle."""

SINAV_SONUC_KENDI_EK = """Bu sınav öğrencinin kendi makalelerinden yapıldı:
- Hedefleri öğretmenin değil senin belirlediğini söyle.
- 'dogrulanamayan_sorular' içindeki sorularda cevap anahtarını programın doğrulayamadığını söyle; öğrenci yazılan
  sayfaya kendisi de baksın. Bu sorular tekrar kartına yazılmadı."""


def sinav_hazirlik_talimati(kendi=False):
    return SINAV_HAZIRLIK_TALIMAT + ("\n\n" + SINAV_HAZIRLIK_KENDI_EK if kendi else "")


def sinav_sonuc_talimati(kendi=False):
    return SINAV_SONUC_TALIMAT + ("\n\n" + SINAV_SONUC_KENDI_EK if kendi else "")


def sinav_klasoru(kimlik):
    return os.path.join(depo().klasor(kimlik), "sinavlar")  # alt klasörde: ders kaydı (*.json) sanılmasın


def sinav_yolu(kimlik, no):
    if not re.fullmatch(r"[0-9]{8}-[0-9]{6}(-[0-9]+)?", no or ""):
        raise ValueError("Geçersiz sınav numarası")
    return os.path.join(sinav_klasoru(kimlik), no + ".json")


def sinav_oku(ogrenci, no):
    kimlik = ogrenci_kimligi(ogrenci)
    s, _ = kd.guvenli_oku(sinav_yolu(kimlik, no))
    if not s or s.get("tur") != sinav_.TUR:
        raise ValueError("Sınav bulunamadı: %s. Önce sinav_hazirla çağır." % no)
    return kimlik, s


def sinav_yaz(kimlik, s):
    return kd.atomik_yaz(sinav_yolu(kimlik, s["no"]), s, yedekle=False)


def bitmis_sinavlar(kimlik):
    """Öğrencinin bitirdiği sınavların özetleri, eskiden yeniye."""
    out = []
    for yol in sorted(glob.glob(os.path.join(glob.escape(sinav_klasoru(kimlik)), "*.json"))):
        try:
            s, _ = kd.guvenli_oku(yol)
        except (ValueError, OSError):
            continue
        if s and s.get("tur") == sinav_.TUR and s.get("sonuc_ozeti"):
            out.append(dict(s["sonuc_ozeti"], no=s["no"], dersler=s.get("dersler")))
    return out


def sinav_modu(etiket=None, kapat=False):
    """Tahtayı sınav görünümüne alır ya da çıkarır (tahta açık değilse sessizce geçer)."""
    OTURUM.sessize_al(not kapat)  # sınav sürerken kural tablosu hatırlatma yapmaz
    try:
        _ham_istek("gonder", {"komut": {"tur": "sinav", "acik": not kapat, "etiket": etiket}, "bekle": 0.5}, 8)
    except Exception:
        pass


def onayli_sorular(ders):
    """Öğretmenin onayladığı açık uçlu sorular: soru bankası, hazır anlatımın soruları ve vakaların açık düğümleri."""
    eg = egitmen_json(ders) or {}
    d = ders_json(ders)
    out = []
    for s in eg.get("soruBankasi") or []:
        if s.get("tur") in (None, "acik") and not s.get("secenekler"):
            out.append({"nereden": "soru bankası", "soru": s.get("metin"), "hedef": s.get("hedef"), "bloom": s.get("bloom"),
                        "rubrik": s.get("rubrik"), "ornek_cevap": s.get("ornek_cevap")})
    for sec in d.get("sections", []):
        for st in sec.get("steps", []):
            q = st.get("question") or {}
            if q.get("type") == "open":
                out.append({"nereden": "ders", "soru": q.get("prompt"), "hedef": q.get("goal"), "bloom": q.get("bloom"),
                            "rubrik": q.get("rubric"), "ornek_cevap": q.get("modelAnswer")})
    for yol in sorted(glob.glob(ders_yolu(ders, "vakalar", "*.json"))):
        try:
            v = _json_oku(yol)
        except ValueError:
            continue
        for nd in v.get("dugumler", []):
            if nd.get("tur") == "acik":
                out.append({"nereden": "vaka", "vaka_ozeti": (v.get("basvuru") or {}).get("sikayet"), "soru": nd.get("soru"),
                            "hedef": nd.get("hedef"), "bloom": nd.get("bloom"), "rubrik": nd.get("rubrik"),
                            "ornek_cevap": nd.get("ornek_cevap")})
    return [{a: b for a, b in x.items() if b not in (None, "", [])} for x in out if (x.get("soru") or "").strip()]


def olcme_sorulari(ders):
    """Pilot ölçme formlarının soru metinleri (taslak olsa da): Nilgün'e kapalıdır, benzeri de kurulmaz."""
    formlar = ((egitmen_json(ders) or {}).get("olcme") or {}).get("formlar") or {}
    return [s.get("soru") for f in formlar.values() for s in f if s.get("soru")]


# Sınavın kaynağı sınav dosyasına yazılır (kaynak_turu). Alan yoksa sınav ders paketindendir (4.1.2 dosyaları).
SINAV_KENDI = "kendi-makaleleri"
SINAV_PAKET = "ders-paketi"
SINAV_EN_COK_MAKALE = 6


def sinav_kendi_mi(s):
    return s.get("kaynak_turu") == SINAV_KENDI


def sinav_dersleri(a):
    dersler_ = a.get("dersler") or ([a["ders"]] if a.get("ders") else [])
    if not isinstance(dersler_, list) or not dersler_:
        raise ValueError("dersler gerekli: sınavın yapılacağı ders ya da dersler")
    out = []
    if makale_bulucu.KENDI in dersler_:
        # Öğrencinin kendi makalelerinden sınav (4.1.3): hedefleri Nilgün önerir, dayanak kuralı farklıdır. İki kural
        # tek sınavda karışmasın diye ders paketiyle birlikte açılmaz.
        if len(set(dersler_)) > 1:
            raise ValueError("Öğrencinin kendi makalelerinden sınav ders paketleriyle aynı sınavda yapılmaz; "
                             "ya ders paketlerinden ya da yalnız 'kendi-makalelerim' ile çağır.")
        return [makale_bulucu.KENDI]
    for d in dict.fromkeys(dersler_):
        ders_yolu(d)
        if not os.path.isdir(ders_yolu(d)):
            raise ValueError("Ders bulunamadı: %s. dersler aracıyla listeye bak." % d)
        if not karne_.ders_hedefleri(ders_yolu(d)):
            raise ValueError("Bu derste öğrenme hedefi tanımlı değil; sınav planı kurulamaz: %s" % d)
        out.append(d)
    return out


def sinav_makale_metinleri():
    """Kişisel kitaplıktaki makaleler, metni olan sayfalarıyla. Sayfa numarası dosya adından bütünüyle okunur
    (makale_metinleri yalnız iki haneyi okur: sayfa-100.txt'yi yanlış sayar; sınavda sayfa denetimi buna dayanamaz)."""
    out = []
    for m in makale_metinleri(makale_bulucu.KENDI):
        klasor = ders_yolu(makale_bulucu.KENDI, "makale-metin", m["klasor"])
        if os.path.isdir(klasor):
            m = dict(m, sayfalar=sorted(int(e.group(1)) for e in (re.fullmatch(r"sayfa-(\d+)\.txt", f)
                                                                  for f in os.listdir(klasor)) if e))
        out.append(m)
    return out


def sinav_makaleleri(a):
    """Kendi makalelerinden sınav için seçilen makaleler: [{id, kisa, sayfalar}] (sayfalar: metni olan sayfalar)."""
    egitmen_json(makale_bulucu.KENDI)  # kişisel kitaplık yoksa kurulur
    hepsi = [m for m in sinav_makale_metinleri() if m["sayfalar"]]
    var = [{"makale": m["id"], "kisa": m["kisa"], "sayfa_sayisi": len(m["sayfalar"])} for m in hepsi]
    istenen = a.get("makaleler")
    if not hepsi:
        raise ValueError("'Kendi makalelerim'de metni okunabilen makale yok. Öğrenci önce makalesini eklesin "
                         "(makale_ekle(ders='kendi-makalelerim') ya da makaleler sayfası).")
    if not isinstance(istenen, list) or not istenen:
        raise ValueError("makaleler gerekli: sınavın yapılacağı makalelerin kimlikleri. Öğrenciye hangi makalelerden "
                         "sınav olmak istediğini sor. Kitaplıktaki makaleler: %s" % json.dumps(var, ensure_ascii=False))
    out = []
    for i in dict.fromkeys(str(x).strip() for x in istenen):
        m = next((x for x in hepsi if x["id"].lower() == i.lower()), None)
        if not m:
            uyan = [x for x in hepsi if i.lower() in x["kisa"].lower() or i.lower() in x["id"].lower()]
            m = uyan[0] if len(uyan) == 1 else None
        if not m:
            raise ValueError("Makale bulunamadı ya da metni yok: %s. Kitaplıktaki makaleler: %s"
                             % (i, json.dumps(var, ensure_ascii=False)))
        if m["id"] not in [x["id"] for x in out]:
            out.append({"id": m["id"], "kisa": m["kisa"], "sayfalar": list(m["sayfalar"])})
    if len(out) > SINAV_EN_COK_MAKALE:
        raise ValueError("Bir sınavda en çok %d makale olabilir." % SINAV_EN_COK_MAKALE)
    return out


def sinav_hedefleri(kimlik, dersler_, sure):
    """(sorulacak hedefler, kısa sınavda sorulmayanlar). Kısa sınavda zayıf kalan ve hiç yoklanmamış hedefler önce."""
    hepsi, oncelik, ikincil = [], [], []
    onceki = {}
    for o in bitmis_sinavlar(kimlik):
        for h in o.get("hedefler") or []:
            onceki[sinav_.anahtar(h["ders"], h["hedef"])] = h.get("puan")
    for d in dersler_:
        eg = egitmen_json(d) or {}
        ek = {h["id"]: h for h in eg.get("hedefler") or []}
        hed = karne_.ders_hedefleri(ders_yolu(d))
        for h in hed:
            x = {"ders": d, "id": h["id"], "baslik": h.get("baslik"), "bloom": h.get("bloom")}
            for alan in ("kaynak", "odak"):
                if ek.get(h["id"], {}).get(alan):
                    x[alan] = ek[h["id"]][alan]
            hepsi.append(x)
        kr = karne_.hesapla(kayit_yukle(kimlik, d), hed, bugun())
        oncelik += [sinav_.anahtar(d, h) for h in kr["gelistirilecek"] + kr["tekrar_zamani_gelen"]]
        ikincil += [sinav_.anahtar(d, h) for h in kr["yoklanmayan"]]
    zayif = [a for a, p in onceki.items() if p is not None and p < 2]
    oncelik = list(dict.fromkeys(zayif + oncelik))
    ikincil = [a for a in ikincil if a not in onceki]  # sınavda da hiç sorulmamış olanlar
    secilen = hepsi if sure == "tam" else sinav_.kisa_secim(hepsi, oncelik, ikincil)
    sec = {sinav_.anahtar(h["ders"], h["id"]) for h in secilen}
    return secilen, [h for h in hepsi if sinav_.anahtar(h["ders"], h["id"]) not in sec]


def ar_sinav_hazirla(a):
    dersler_ = sinav_dersleri(a)
    sure = a.get("sure") or "kisa"
    if sure not in sinav_.SURELER:
        raise ValueError("sure 'kisa' ya da 'tam' olmalı")
    kimlik, soru = ogrenci_sec(a)
    if not kimlik:
        soru = json.loads(json.dumps(soru, ensure_ascii=False).replace("egitmen_hazirla", "sinav_hazirla"))
        return metin({"egitmen": NILGUN_AD, "ogrenci": soru,
                      "sonraki_cagri": "Öğrenci kim olduğunu söyleyince sinav_hazirla'yı aynı dersler ve süreyle yeniden çağır."})
    kendi = dersler_ == [makale_bulucu.KENDI]
    makaleler_ = sinav_makaleleri(a) if kendi else None
    # Kendi makalelerinde hedefleri Nilgün önerir (sinav_plani_kaydet ile gelir); kitaplığın iki genel hedefi sorulmaz.
    hedefler, sorulmayan = ([], []) if kendi else sinav_hedefleri(kimlik, dersler_, sure)
    no = time.strftime("%Y%m%d-%H%M%S")
    ek = 1
    while os.path.exists(sinav_yolu(kimlik, no)):
        ek += 1
        no = "%s-%d" % (no[:15], ek)
    s = {"tur": sinav_.TUR, "surum": sinav_.SURUM, "no": no, "durum": "hazirlaniyor", "dersler": dersler_, "sure": sure,
         "olusturma": time.strftime("%Y-%m-%dT%H:%M:%S"), "hedefler": hedefler, "sorular": [], "cevaplar": [],
         "surum_damgasi": {"program": SURUM, "egitmen": NILGUN, "kural_izi": kural_izi(NILGUN)},
         # Bu sınav hangi dayanak kuralıyla yapıldı (sınav dosyasında yazılı kalır).
         "kaynak_turu": SINAV_KENDI if kendi else SINAV_PAKET,
         "dayanak_kurali": sinav_.dayanak_kurali(True if kendi else None)}
    if kendi:
        s.update(makaleler=makaleler_, hedef_belirleyen="nilgun")
    sinav_yaz(kimlik, s)
    if kendi:
        bilgi = depo().defter()["ogrenciler"].get(kimlik) or {}
        return metin({
            "egitmen": NILGUN_AD, "kurallar": _metin_oku(os.path.join(KOK, "egitmenler", NILGUN + ".md")),
            "ogrenci": {"ad": bilgi.get("ad") or kimlik, "kimlik": kimlik, "not": OGRENCI_TALIMAT % kimlik},
            "sinav": {"sinav": no, "sure": sure, "kaynak": "öğrencinin kendi makaleleri", "ders": makale_bulucu.KENDI,
                      "makaleler": [{"makale": m["id"], "kisa": m["kisa"], "metinli_sayfalar": m["sayfalar"]}
                                    for m in makaleler_],
                      "hedefler": [], "hedef_sayisi": 0, "hedefleri_belirleyen": "Nilgün",
                      "en_cok_hedef": sinav_.NILGUN_HEDEF_EN_COK[sure], "dayanak_kurali": s["dayanak_kurali"],
                      "bloom_sirasi": BLOOM},
            "talimat": sinav_hazirlik_talimati(kendi=True)})
    ders_bilgisi = []
    for d in dersler_:
        eg = egitmen_json(d) or {}
        dj = ders_json(d)
        kay = eg.get("kaynak") or dj.get("source") or {}
        ders_bilgisi.append({
            "ders": d, "baslik": eg.get("baslik") or dj.get("title"), "duzey": eg.get("duzey"),
            "dersin_egitmeni": EGITMENLER.get(eg.get("egitmen") or "inci"),
            "kaynak": {x: kay.get(x) for x in ("baslik", "tur", "sayfaSayisi", "okumaNotu") if isinstance(kay, dict) and kay.get(x)},
            "ogretmen_notlari": eg.get("ogretmenNotlari"), "bilinen_yanilgilar": eg.get("yanilgilar"),
            "onayli_sorular": onayli_sorular(d)})
    onceki = [o for o in bitmis_sinavlar(kimlik) if sorted(o.get("dersler") or []) == sorted(dersler_)]
    bilgi = depo().defter()["ogrenciler"].get(kimlik) or {}
    out = {"egitmen": NILGUN_AD, "kurallar": _metin_oku(os.path.join(KOK, "egitmenler", NILGUN + ".md")),
           "ogrenci": {"ad": bilgi.get("ad") or kimlik, "kimlik": kimlik, "not": OGRENCI_TALIMAT % kimlik},
           "sinav": {"sinav": no, "sure": sure, "dersler": ders_bilgisi, "hedefler": hedefler,
                     "hedef_sayisi": len(hedefler),
                     "bu_sinavda_sorulmayan_hedefler": [sinav_.anahtar(h["ders"], h["id"]) for h in sorulmayan] or None,
                     "onceki_sinav": ({"tarih": onceki[-1].get("tarih"), "yuzde": onceki[-1].get("yuzde")} if onceki else None),
                     "bloom_sirasi": BLOOM},
           "talimat": sinav_hazirlik_talimati()}
    return metin(out)


def _sinav_dayanak(ders, madde):
    sonuclar, oz = bilgi_bankasi.ara_ve_dayanak(madde, ders, None, 4, model=anlam_modeli())
    return oz["dayanak"], [x["sayfa"] for x in sonuclar if x.get("sayfa")]


def _sinav_dayanak_makale(makale_adlari):
    """Kendi makalelerinden sınavda dayanak yalnız sınav için seçilen makalelerin sayfalarında aranır."""
    def fn(ders, madde):
        sonuclar, oz = bilgi_bankasi.ara_ve_dayanak(madde, ders, "kaynak", 4, model=anlam_modeli(),
                                                    makaleler=list(makale_adlari))
        return oz["dayanak"], [x["sayfa"] for x in sonuclar if x.get("sayfa")]
    return fn


def _sinav_plani_kendi(a, kimlik, s):
    """Kendi makalelerinden sınavın planı: önce Nilgün'ün hedefleri (sayfalar makalede var mı), sonra sorular."""
    # Makalenin metni sınav hazırlanırken değişmiş olabilir: sayfalar kayıt anında yeniden okunur.
    simdi = {m["id"]: m for m in sinav_makale_metinleri()}
    makaleler_ = [{"id": m["id"], "kisa": (simdi.get(m["id"]) or m)["kisa"],
                   "sayfalar": list((simdi.get(m["id"]) or {}).get("sayfalar") or [])} for m in s.get("makaleler") or []]
    hedefler, hatalar = sinav_.hedef_denetle(a.get("hedefler"), makaleler_, makale_bulucu.KENDI, s["sure"], BLOOM)
    s["plan_denemesi"] = int(s.get("plan_denemesi") or 0) + 1
    if hatalar:
        sinav_yaz(kimlik, s)
        return None, metin({"durum": "eksik", "sinav": s["no"], "kaydedilmedi": True, "deneme": s["plan_denemesi"],
                            "hedef_hatalari": hatalar,
                            "not": "Plan kaydedilmedi: hedeflerde hata var. Hedefleri düzelt ve planın tamamını "
                                   "(hedefler ve sorular) yeniden gönder."})
    sayfalar = {m["id"]: m["sayfalar"] for m in makaleler_}
    r = sinav_.plan_denetle(a.get("sorular"), hedefler, {makale_bulucu.KENDI: None},
                            dayanak_fn=_sinav_dayanak_makale([m["kisa"] for m in makaleler_]),
                            cikarilan=a.get("cikarilan_hedefler"),
                            zayif_kabul=s.get("dayanak_kurali") == sinav_.KURAL_ZAYIF_ISARET,
                            gecerli_sayfalar={sinav_.anahtar(h["ders"], h["id"]): sayfalar[h["makale"]] for h in hedefler})
    return (hedefler, r), None


def ar_sinav_plani_kaydet(a):
    kimlik, s = sinav_oku(a.get("ogrenci"), a.get("sinav"))
    if s["durum"] != "hazirlaniyor":
        raise ValueError("Bu sınavın planı kaydedildi; cevap anahtarı ve ölçütler artık değişmez. Sınavı sinav_baslat ile başlat.")
    dersler_ = s["dersler"]
    if _DIZIN_KILIDI.acquire(timeout=2):
        try:
            bilgi_bankasi.dizinle(sessiz=True)
        finally:
            _DIZIN_KILIDI.release()
    kendi = sinav_kendi_mi(s)
    if kendi:
        sonuc_, hata = _sinav_plani_kendi(a, kimlik, s)
        if hata:
            return hata
        hedefler_, r = sonuc_
    else:
        if a.get("hedefler"):
            raise ValueError("Bu sınavın hedefleri ders paketinden gelir ve değiştirilemez; hedefler yalnız öğrencinin "
                             "kendi makalelerinden yapılan sınavda gönderilir.")
        sayfa = {}
        for d in dersler_:
            kay = (egitmen_json(d) or {}).get("kaynak") or {}
            sayfa[d] = kay.get("sayfaSayisi") if isinstance(kay, dict) else None
        r = sinav_.plan_denetle(a.get("sorular"), s["hedefler"], sayfa,
                                onayli={d: [x["soru"] for x in onayli_sorular(d)] for d in dersler_},
                                olcme={d: olcme_sorulari(d) for d in dersler_},
                                dayanak_fn=_sinav_dayanak, cikarilan=a.get("cikarilan_hedefler"))
        s["plan_denemesi"] = int(s.get("plan_denemesi") or 0) + 1
    if r["eksik_hedefler"] or not r["sorular"]:
        sinav_yaz(kimlik, s)
        return metin({"durum": "eksik", "sinav": s["no"], "kaydedilmedi": True, "deneme": s["plan_denemesi"],
                      "eksik_hedefler": r["eksik_hedefler"], "reddedilen": r["reddedilen"], "uyarilar": r["uyarilar"] or None,
                      "not": "Plan kaydedilmedi. Eksik hedefler için kaynağa dayanan, hedef düzeyinde soru yaz ve planın "
                             "tamamını yeniden gönder. İki denemede olmuyorsa hedefi cikarilan_hedefler ile çıkar."})
    if kendi:
        s["hedefler"] = hedefler_
    s.update(sorular=r["sorular"], cikarilan=r["cikarilan"], durum="hazir", plan_saati=time.strftime("%Y-%m-%dT%H:%M:%S"))
    sinav_yaz(kimlik, s)
    n = len(sinav_.sorulan_hedefler(s))
    out = {"durum": "hazir", "sinav": s["no"], "hedef_sayisi": n, "soru_sayisi": len(s["sorular"]),
           "yaklasik_sure_dk": max(5, int(round(n * 2.5))),
           "not": "Plan kaydedildi; cevap anahtarı ve ölçütler artık değişmez. Öğrenciye hedef sayısını, yaklaşık süreyi ve "
                  "kuralı söyle; \"Yüz üzerinden kaç bekliyorsun?\" diye sor; sonra sinav_baslat çağır."}
    if r["reddedilen"]:
        out["plana_girmeyen_sorular"] = r["reddedilen"]
    if r["cikarilan"]:
        out["cikarilan_hedefler"] = r["cikarilan"]
    if r["uyarilar"]:
        out["uyarilar"] = r["uyarilar"]
    if kendi:
        zayif = [{"no": q["no"], "hedef": q["hedef"], "duzey": q["duzey"]} for q in s["sorular"] if q.get("dayanak") == "zayif"]
        out["hedefleri_belirleyen"] = "Nilgün"
        if zayif:
            out["dogrulanamayan_sorular"] = {"isaret": sinav_.DOGRULANAMADI, "sorular": zayif}
    return metin(out)


def _soru_gorunumu(s, q):
    i, n = sinav_.hedef_sirasi(s, q)
    return {"no": q["no"], "ders": q["ders"], "hedef": q["hedef"], "duzey": q["duzey"], "soru": q["soru"],
            "olcutler": q["olcutler"], "tam_icin": q["tam_icin"], "anahtar": q["anahtar"], "hedef_sirasi": "%d / %d" % (i, n)}


def ar_sinav_baslat(a):
    kimlik, s = sinav_oku(a.get("ogrenci"), a.get("sinav"))
    if s["durum"] == "hazirlaniyor":
        raise ValueError("Sınav planı henüz kaydedilmedi; önce sinav_plani_kaydet.")
    if s["durum"] in ("bitti", "yarim"):
        raise ValueError("Bu sınav bitti. Yeni sınav için sinav_hazirla çağır.")
    if s["durum"] == "hazir":
        t = a.get("tahmin")
        if isinstance(t, (int, float)) and not isinstance(t, bool) and 0 <= t <= 100:
            s["tahmin"] = int(round(t))
        s.update(durum="suruyor", baslama=time.strftime("%Y-%m-%dT%H:%M:%S"))
        sinav_yaz(kimlik, s)
    q = sinav_.sonraki(s)
    if q is None:
        return metin({"bitti": True, "not": "Sorulacak soru kalmadı; sinav_bitir çağır."})
    sinav_modu("Hedef %s" % _soru_gorunumu(s, q)["hedef_sirasi"])
    return metin({"sinav": s["no"], "tahmin": s.get("tahmin"), "soru": _soru_gorunumu(s, q), "talimat": SINAV_YURUTME_TALIMAT})


def ar_sinav_cevap(a):
    kimlik, s = sinav_oku(a.get("ogrenci"), a.get("sinav"))
    if s["durum"] != "suruyor":
        raise ValueError("Sınav sürmüyor (durum: %s). Başlatmak için sinav_baslat." % s["durum"])
    try:
        no = int(a.get("no"))
    except (TypeError, ValueError):
        raise ValueError("no gerekli: cevaplanan sorunun numarası")
    c = sinav_.cevap_isle(s, no, a.get("karsilanan"), a.get("guven"), a.get("cevap"), time.strftime("%H:%M:%S"))
    sinav_yaz(kimlik, s)
    q = sinav_.sonraki(s)
    out = {"kaydedildi": c["no"], "bitti": q is None}
    if q is None:
        out["not"] = "Sorular bitti; sinav_bitir çağır."
    else:
        out["soru"] = _soru_gorunumu(s, q)
        sinav_modu("Hedef %s" % out["soru"]["hedef_sirasi"])
    return metin(out)


def ar_sinav_bitir(a):
    kimlik, s = sinav_oku(a.get("ogrenci"), a.get("sinav"))
    if s["durum"] in ("bitti", "yarim") and s.get("sonuc_ozeti"):
        r = sinav_.sonuc(s)
        return metin({"durum": s["durum"], "sinav": s["no"], "sonuc": r, "not": "Bu sınav daha önce bitirildi."})
    if s["durum"] != "suruyor":
        raise ValueError("Sınav başlamadı (durum: %s)." % s["durum"])
    r = sinav_.sonuc(s)
    if not r["tamamlandi"] and not a.get("yarim"):
        q = sinav_.sonraki(s)
        raise ValueError("Sınav bitmedi; sıradaki soru %d. Öğrenci bırakmak istiyorsa yarim: true ile çağır." % q["no"])
    b = bugun()
    kendi = sinav_kendi_mi(s)
    # Kendi makalelerinden sınavlar birbiriyle karşılaştırılmaz: makaleler ve Nilgün'ün hedefleri her sınavda başkadır.
    onceki = [] if kendi else \
        [o for o in bitmis_sinavlar(kimlik) if sorted(o.get("dersler") or []) == sorted(s["dersler"])]
    kars = sinav_.karsilastir(dict(r, hedefler=r["hedefler"]), onceki[-1] if onceki else None)
    s.update(durum="bitti" if r["tamamlandi"] else "yarim", tarih=b, bitis=time.strftime("%Y-%m-%dT%H:%M:%S"),
             sonuc_ozeti={"tarih": b, "yuzde": r["yuzde"], "puan": r["puan"], "en_yuksek": r["en_yuksek"],
                          "hedefler": [{"ders": h["ders"], "hedef": h["hedef"], "puan": h["puan"]} for h in r["hedefler"]]})
    if kendi:
        s["sonuc_ozeti"].update(kaynak_turu=SINAV_KENDI, dayanak_kurali=s.get("dayanak_kurali"),
                                dogrulanamayan_sorular=(r.get("dogrulanamayan_sorular") or {}).get("sorular") or [])
    adlar, tavsiye, kart_sayisi = {}, [], 0
    yeniden = gun_ekle(b, 7)
    for d in s["dersler"]:
        eg = egitmen_json(d) or {}
        adlar[d] = eg.get("baslik") or ders_json(d).get("title") or d
        if kendi:
            adlar[d] = "%s (%s)" % (adlar[d], "; ".join(m["kisa"] for m in s.get("makaleler") or []))
        zayif = [h for h in r["zayif_hedefler"] if h["ders"] == d]
        if zayif:
            tavsiye.append({"ders": d, "ders_adi": adlar[d], "egitmen": (EGITMENLER.get(eg.get("egitmen") or "inci") or "").split(" (")[0],
                            "hedefler": ["%s %s" % (h["hedef"], h.get("baslik") or "") for h in zayif]})
        if not kendi:
            # Ders kaydına yalnız özet: eğitmen "sınavda zayıf kalan hedefler"i görür, puanı görmez (ortak.md §11).
            k = kayit_yukle(kimlik, d)
            k.setdefault("sinavlar", []).append({
                "sinav": s["no"], "tarih": b, "sure": s["sure"], "yarim": not r["tamamlandi"],
                "hedefler": {h["hedef"]: h["puan"] for h in r["hedefler"] if h["ders"] == d and h["puan"] is not None},
                "zayif": [h["hedef"] for h in zayif]})
            kayit_kaydet(k)
        # Kendi makalelerinden sınav ders kaydına yazılmaz (Nilgün'ün hedef kimlikleri o sınava özeldir; eğitmenin
        # "sınavda zayıf kalan hedefler" özetinde anlamsız kalır). Programın doğrulayamadığı cevap anahtarı tekrar
        # kartına da yazılmaz: kart, doğrulanmamış bilgiyi doğruymuş gibi tekrar ettirmesin.
        kartlar = [{"soru": x["soru"], "hedef": x["hedef"], "ornek_cevap": "; ".join(m["madde"] for m in x["beklenen"]),
                    "sayfalar": sorted({m["sayfa"] for m in x["beklenen"] if m.get("sayfa")})}
                   for x in r["sorular"] if x["ders"] == d and x["sonuc"] != "tam" and x["duzey"] != "ust"
                   and not x.get("isaret")]
        kart_sayisi += len(ders_sonu.sinav_kartlari_ekle(kimlik, d, kartlar)) if kartlar else 0
    tavsiye_md = "\n".join("- %s: %s. %s ile çalış." % (t["ders_adi"], "; ".join(t["hedefler"]), t["egitmen"]) for t in tavsiye)
    tavsiye_md = (tavsiye_md + "\n- Yeniden sınav: %s ya da sonrası." % yeniden) if tavsiye else \
        "Bu sınavda sorulan bütün hedeflerde hedef düzeyine ulaştın. Sorulmayan hedefler için tam sınav olabilirsin."
    sinav_yaz(kimlik, s)
    rapor = depo().metin_yaz(kimlik, "sinavlar", s["no"] + ".md", sinav_.rapor_md(s, r, adlar, kars, tavsiye_md))
    sinav_modu(kapat=True)
    out = {"durum": s["durum"], "sinav": s["no"], "sonuc": r, "onceki_sinavla_karsilastirma": kars,
           "tavsiye": {"calisilacak": tavsiye, "yeniden_sinav": yeniden}, "tekrar_karti": kart_sayisi,
           "rapor_dosyasi": rapor, "talimat": sinav_sonuc_talimati(kendi)}
    if kendi:
        out["hedefleri_belirleyen"] = sinav_.HEDEFI_NILGUN_BELIRLEDI
        out["dayanak_kurali"] = s.get("dayanak_kurali")
    return metin(out)


# ---------- Dersler arası tekrar ----------
TEKRAR_TALIMAT = """Bu bir tekrar oturumu: öğrencinin bütün derslerinden, zamanı gelen ve zayıf kalan hedefler.
- Listenin başından başla; bir oturumda en çok 5 hedef (~10–15 dk). Hangi derslerden geleceğini kısaca söyle.
- Her hedefte önce anlatma, önce sor (geri çağırma): hedefin Bloom düzeyinde tek bir soru ya da kısa bir vaka
  sahnesi. Cevaptan sonra kısa düzelt; gerekiyorsa ders_oku ile o bölümden 2–3 cümlelik yeniden anlatım yap.
- Açık yanılgısı olan hedefte, o yanılgıyı yoklayan bir soru sor; doğru cevaplarsa yanılgıyı kapat.
- Her cevabı o dersin kaydına kayit_yaz ile işle (ders alanı o dersin kimliği). Böylece sonraki tekrar zamanı güncellenir.
- Bitince hangi hedeflerin bir sonraki tekrara kaldığını söyle."""


def gun_farki(once, sonra):
    return int((time.mktime(time.strptime(sonra, "%Y-%m-%d")) - time.mktime(time.strptime(once, "%Y-%m-%d")) + 3600) // 86400)


def ar_tekrar_listesi(a):
    klasor = ogrenci_klasoru(a.get("ogrenci"))
    b = bugun()
    liste = []
    for yol in sorted(glob.glob(os.path.join(klasor, "*.json"))):
        ders = os.path.splitext(os.path.basename(yol))[0]
        if not os.path.isdir(os.path.join(KOK, "lessons", ders)):
            continue
        try:
            k, _ = kd.guvenli_oku(yol)
            if not k:
                continue
            kr = karne_.hesapla(k, karne_.ders_hedefleri(ders_yolu(ders)), b)
        except (ValueError, KeyError, OSError):
            continue
        hb = {h["id"]: h for h in kr["hedefler"]}
        for hid in dict.fromkeys(kr["tekrar_zamani_gelen"] + kr["gelistirilecek"]):
            h = hb.get(hid, {})
            st = h.get("sonraki_tekrar")
            neden = [x for x, v in (("tekrar zamanı geldi", hid in kr["tekrar_zamani_gelen"]),
                                    ("başarı düşük", hid in kr["gelistirilecek"])) if v]
            liste.append({"ders": ders, "hedef": hid, "baslik": h.get("baslik"), "bloom": h.get("hedef_bloom"),
                          "neden": " · ".join(neden), "basari": h.get("oran"),
                          "gecikme_gun": gun_farki(st, b) if st and st <= b else 0})
        for y, v in (k.get("yanilgilar") or {}).items():
            if v.get("durum") == "acik":
                liste.append({"ders": ders, "yanilgi": y, "neden": "açık yanılgı", "basari": None, "gecikme_gun": 0})
    liste.sort(key=lambda x: (-x["gecikme_gun"], x["basari"] if x["basari"] is not None else 1))
    kartlar = [{k: v for k, v in x.items() if k not in ("sonuclar", "eklenme")}
               for x in ders_sonu.zamani_gelen_kartlar(ogrenci_kimligi(a.get("ogrenci")))]
    if not liste and not kartlar:
        return metin({"ogrenci": a.get("ogrenci"), "liste": [], "not": "Bugün tekrar zamanı gelen ya da zayıf kalan hedef yok."})
    out = {"talimat": TEKRAR_TALIMAT, "ogrenci": a.get("ogrenci"), "liste": liste[:20], "toplam": len(liste)}
    if kartlar:
        out["kartlar"] = kartlar[:10]
        out["kart_talimati"] = KART_TALIMAT
    return metin(out)


KART_TALIMAT = """Tekrar kartları: öğrencinin bitirdiği derslerde zorlandığı sorular (ders arşivde olabilir).
- Kartın sorusunu olduğu gibi sor (seçenek varsa soru_sor ile; vaka sorusunda önce vaka_ozeti'ni bir cümleyle söyle).
- Cevaptan sonra kısa düzelt: ornek_cevap ya da doğru seçenek. Ders arşivdeyse ders_oku/bilgi_ara kullanılamaz;
  karttaki bilgiyle yetin, fazlasını uydurma.
- Her kartın sonucunu tekrar_karti_yaz ile işle (dogru: yardımsız doğru mu). Hedefli tekrardan önce kartları sor."""


# ---------- Ölçme (pilot) ----------
TEST_AD = {"on": "Ön test", "son": "Son test", "gecikmeli": "Gecikmeli test"}

OLCME_TALIMAT = """Bu bir ölçme testi, ders değil. Eğitmen kurallarını test bitene kadar askıya al:
- İpucu, açıklama, doğru/yanlış bilgisi verme; öğrencinin cevabını yorumlama. "Bilmiyorum" geçerli bir cevaptır.
- Önce öğrenciye kısaca söyle: soru sayısı, yaklaşık 15 dakika, not için değil, sonuçlar ve doğru cevaplar sonda.
- Soruları sırayla, tek tek sor. Çoktan seçmeli soruda soru_sor'u 'dogru' ve 'aciklama' OLMADAN, verilen secenekler
  sırasıyla ve etiket ile çağır (ör. "Ön test · 3/12"). Dönen 'secim' değerini not al.
- Kısa yazılı soruda soruyu tahtaya yaz (tahta: title + text) ve öğrencinin cevabını sohbetten ya da bekle ile al.
  Puanı 'olcut'e göre sessizce ver (0, 1, 2); öğrenciye söyleme. olcme_kaydet'te öğrencinin cevabını kelimesi
  kelimesine ham_yanit olarak ver (düzeltme, özetleme yok; konuştuysa bekle'nin ham_metin'i).
- Her sorudan sonra güveni sor: soru_sor ile secenekler ["Tahmin", "Biraz", "Emin"], etiket "Ne kadar eminsin?".
- Bütün sorular bitince olcme_kaydet'i çağır. Sonra puanı ve her yanlış sorunun doğru cevabını kısa, sakin bir dille
  göster; 'emin ama yanlış' olanları özellikle düzelt. Öğrenci testi yarıda bırakırsa yarim_kaldi=true ile kaydet.
- Test sonucu kayit_yaz'daki hedef düzeylerini değiştirmez; ölçme ile öğretim ayrı tutulur."""


def olcme(eg):
    o = (eg or {}).get("olcme") or {}
    return o if o.get("durum") == "onaylandi" and o.get("formlar") else None


def olcme_ozeti(eg):
    o = olcme(eg)
    if not o:
        return {"durum": ((eg or {}).get("olcme") or {}).get("durum", "yok"),
                "not": "Onaylı ölçme sorusu yok; test yapma."}
    return {"durum": "onaylandi", "plan": o.get("plan"), "puanlama": o.get("puanlama"),
            "soru_sayisi": {f: len(v) for f, v in o["formlar"].items()},
            "not": "Soruları burada görmüyorsun; testi olcme_testi aracıyla başlat."}


def olcme_sirasi(k, eg):
    o = olcme(eg)
    if not o:
        return None
    yapilan = {t.get("tur"): t for t in k.get("testler", []) if not t.get("yarim_kaldi")}
    if "on" not in yapilan:
        if k.get("oturumlar"):
            return {"oneri": None, "not": "Ön test yapılmadan derse başlanmış; ön test artık önerilmez."}
        return {"oneri": "on", "not": "İlk oturum: derse başlamadan önce isteğe bağlı ön testi öner (yaklaşık 15 dk). "
                                       "Öğrenci istemezse doğrudan derse geç."}
    if "son" not in yapilan:
        return {"oneri": None, "not": "Son test, öğrenci bütün hedefleri çalışıp dersi bitirdiğinde ya da kendisi "
                                       "isterse önerilir (olcme_testi tur=son)."}
    if "gecikmeli" not in yapilan:
        gun = int((o.get("plan") or {}).get("gecikmeli_en_erken_gun", 21))
        hazir = gun_ekle(yapilan["son"].get("tarih", bugun()), gun)
        if bugun() >= hazir:
            return {"oneri": "gecikmeli", "not": "Gecikmeli test zamanı geldi; oturumun başında, tekrar sorularından "
                                                  "ÖNCE öner."}
        return {"oneri": None, "not": "Gecikmeli test %s tarihinden itibaren yapılabilir." % hazir}
    return {"oneri": None, "not": "Üç test de tamamlandı."}


def karisik_sira(ogrenci, ders, tur, no, n):
    tohum = hashlib.sha256(("%s|%s|%s|%s" % (ogrenci.strip().lower(), ders, tur, no)).encode("utf-8")).hexdigest()
    sira = list(range(n))
    random.Random(int(tohum[:16], 16)).shuffle(sira)
    return sira


def olcme_grubu(k, o):
    """Çapraz form tasarımında öğrencinin grubu: 1 → plan olduğu gibi (ör. A→B→A), 2 → formlar yer değiştirir
    (B→A→B). Grup bir kez belirlenir ve kayda yazılır. Öğrenci numarasının son hanesi varsa tek/çift (sınıfta
    yaklaşık yarı yarıya ve öğretmen tarafından denetlenebilir), yoksa kimlikten türetilen sabit bir sayı."""
    if not (o.get("plan") or {}).get("capraz") or len(o.get("formlar") or {}) != 2:
        return None
    if k.get("olcme_grubu") in (1, 2):
        return k["olcme_grubu"]
    bilgi = depo().defter()["ogrenciler"].get(k.get("_kimlik") or k.get("ogrenci_kimligi")) or {}
    ayirt = "".join(c for c in str(bilgi.get("ayirt") or "") if c.isdigit())
    if ayirt:
        g = 1 if int(ayirt[-1]) % 2 == 0 else 2
    else:
        g = 1 + int(hashlib.sha256(tohum(k).strip().lower().encode("utf-8")).hexdigest()[:8], 16) % 2
    k["olcme_grubu"] = g
    return g


def test_formu(a, k=None):
    ders, ogr, tur = a.get("ders"), (a.get("ogrenci") or "").strip(), a.get("tur")
    if not ogr:
        raise ValueError("ogrenci gerekli")
    if tur not in TEST_AD:
        raise ValueError("tur: on, son ya da gecikmeli olmalı")
    eg = egitmen_json(ders)
    o = olcme(eg)
    if not o:
        raise ValueError("Bu derste öğretmenin onayladığı ölçme sorusu yok; test yapılamaz.")
    form = (o.get("plan") or {}).get(tur)
    if form not in o["formlar"]:
        raise ValueError("Bu test türü için form tanımlı değil: %s" % tur)
    if k is not None and olcme_grubu(k, o) == 2:
        a_, b_ = sorted(o["formlar"])
        form = b_ if form == a_ else a_
    return eg, o, form, ogr


def ar_olcme_testi(a):
    test_formu(a)  # önce girdileri denetle
    OTURUM.sessize_al(True)  # ölçme testi sürerken kural tablosu hatırlatma yapmaz (olcme_kaydet açar)
    tur, ders = a["tur"], a["ders"]
    k = kayit_yukle(a["ogrenci"].strip(), ders)
    yeni_grup = "olcme_grubu" not in k
    eg, o, form, ogr = test_formu(a, k)
    if yeni_grup and k.get("olcme_grubu"):
        kayit_kaydet(k)
    ogr = tohum(k)
    uyari = list(k.get("_uyarilar") or [])
    if any(t.get("tur") == tur and not t.get("yarim_kaldi") for t in k.get("testler", [])):
        uyari.append("Bu öğrenci %s testini daha önce tamamladı; tekrarı araştırmada ayrı sayılır." % TEST_AD[tur].lower())
    sira_onerisi = olcme_sirasi(k, eg) or {}
    if sira_onerisi.get("oneri") not in (None, tur):
        uyari.append("Sıradaki önerilen test: %s." % TEST_AD.get(sira_onerisi["oneri"]))
    sorular = []
    for i, s in enumerate(o["formlar"][form], 1):
        x = {"sira": "%d/%d" % (i, len(o["formlar"][form])), "no": s["no"], "hedef": s.get("hedef"),
             "tur": s["tur"], "soru": s["soru"]}
        if s["tur"] == "secmeli":
            sira = karisik_sira(ogr, ders, tur, s["no"], len(s["secenekler"]))
            x["secenekler"] = [s["secenekler"][j] for j in sira]
        else:
            x["olcut"] = s.get("olcut")
        sorular.append(x)
    out = {"test": TEST_AD[a["tur"]], "form": form, "soru_sayisi": len(sorular), "puanlama": o.get("puanlama"),
           "talimat": OLCME_TALIMAT, "sorular": sorular}
    if uyari:
        out["uyarilar"] = uyari
    return metin(out)


def ar_olcme_kaydet(a):
    test_formu(a)
    OTURUM.sessize_al(False)
    tur, ders = a["tur"], a["ders"]
    k = kayit_yukle(a["ogrenci"].strip(), ders)
    eg, o, form, ogr = test_formu(a, k)
    ogr = tohum(k)
    sorular = {s["no"]: s for s in o["formlar"][form]}
    toplam = sum(1 if s["tur"] == "secmeli" else 2 for s in sorular.values())
    ayrinti, uyarilar, yanilgilar = [], [], []
    puan = emin_yanlis = 0
    for y in a.get("yanitlar") or []:
        s = sorular.get(y.get("no"))
        if not s:
            uyarilar.append("Bilinmeyen soru: %s" % y.get("no"))
            continue
        r = {"no": s["no"], "hedef": s.get("hedef"), "guven": y.get("guven")}
        if s["tur"] == "secmeli":
            sec = y.get("secim")
            if not isinstance(sec, int) or not 0 <= sec < len(s["secenekler"]):
                r.update(puan=0, cevap=None)
            else:
                asil = karisik_sira(ogr, ders, tur, s["no"], len(s["secenekler"]))[sec]
                r.update(puan=1 if asil == s["dogru"] else 0, cevap=s["secenekler"][asil])
                yid = (s.get("yanilgi_secenekleri") or {}).get(str(asil))
                if yid:
                    r["yanilgi"] = yid
                    yanilgilar.append(yid)
            r["dogru_cevap"] = s["secenekler"][s["dogru"]]
            tam = r["puan"] == 1
        else:
            p = y.get("puan")
            r.update(puan=p if p in (0, 1, 2) else 0, cevap=y.get("yanit_ozet"))
            # Ham cevap: Claude'un puanını sonradan körlemeli insan puanıyla karşılaştırabilmek için (araştırma).
            if (y.get("ham_yanit") or "").strip():
                r["ham_yanit"] = y["ham_yanit"].strip()
            else:
                uyarilar.append("%s: ham_yanit eksik; öğrencinin cevabını kelimesi kelimesine ver" % s["no"])
            tam = r["puan"] == 2
            if r["puan"] == 0 and s.get("yanilgi") and y.get("yanilgi_secildi"):
                yanilgilar.append(s["yanilgi"])
        if y.get("guven") == "emin" and not tam:
            r["emin_ama_yanlis"] = True
            emin_yanlis += 1
        puan += r["puan"]
        ayrinti.append(r)
    eksik = [n for n in sorular if n not in {r["no"] for r in ayrinti}]
    kayit = {"tur": tur, "form": form, "grup": k.get("olcme_grubu"), "tarih": bugun(), "saat": time.strftime("%H:%M"), "puan": puan,
             "toplam": toplam, "emin_ama_yanlis": emin_yanlis, "secilen_yanilgilar": sorted(set(yanilgilar)),
             "yarim_kaldi": bool(a.get("yarim_kaldi") or eksik), "yanitlar": ayrinti}
    if eksik:
        kayit["cevapsiz"] = eksik
    damgala(k, ders, eg, bugun())
    k.setdefault("testler", []).append(kayit)
    yol = kayit_kaydet(k)
    out = {"durum": "kaydedildi", "dosya": yol, "test": TEST_AD[tur], "puan": puan,
           "toplam": toplam, "emin_ama_yanlis": emin_yanlis, "secilen_yanilgilar": kayit["secilen_yanilgilar"],
           "yanlislar": [{"no": r["no"], "cevap": r.get("cevap"), "dogru_cevap": r.get("dogru_cevap"),
                          "olcut": sorular[r["no"]].get("olcut"), "emin_ama_yanlis": r.get("emin_ama_yanlis", False)}
                         for r in ayrinti if r["puan"] < (1 if sorular[r["no"]]["tur"] == "secmeli" else 2)],
           "not": "Şimdi öğrenciye puanı ve yanlışların doğru cevabını kısa ve sakin göster; emin ama yanlış olanları "
                  "özellikle düzelt. Sonra derse ya da molaya geç."}
    if eksik:
        out["cevapsiz"] = eksik
    if uyarilar:
        out["uyarilar"] = uyarilar
    return metin(uyari_ekle(out, k))


# ---------- Kayıtları aktarma (yalnız bu bilgisayarda; hiçbir yere gönderilmez) ----------
def ar_kayit_disa_aktar(a):
    r = kayit_aktar.disa_aktar(depo(), a.get("ogrenci"), a.get("cikti") or None)
    r["not"] = ("Öğrenciye dosyanın yerini söyle. Bu dosyayı başka bilgisayara (USB bellek, e-posta) kendisi taşır; "
                "orada kayit_ice_aktar ile ya da tools/kayit_aktar.py ice ile içe alır. Dosyada adı vardır; "
                "yalnız güvendiği yere koysun.")
    return metin(r)


def ar_kayit_ice_aktar(a):
    yol = os.path.abspath(os.path.expanduser((a.get("dosya") or "").strip().strip('"')))
    if not os.path.isfile(yol):
        raise ValueError("Dosya bulunamadı: %s" % yol)
    r = kayit_aktar.ice_aktar(depo(), yol, bool(a.get("uzerine")))
    r["not"] = "Sonraki araçlarda ogrenci alanına bu kimliği yaz: %s" % r["kimlik"]
    return metin(r)


def ar_kayit_anonim_aktar(a):
    r = kayit_aktar.anonim(depo(), a.get("ogrenciler") or None, a.get("dosyalar") or None,
                           bool(a.get("deneme_dahil")), a.get("cikti") or veri_yeri.masaustu(),
                           ham_yanitlar=bool(a.get("ham_yanitlar")))
    return metin({"dosya": r["dosya"], "ogrenci_sayisi": r["ogrenci_sayisi"],
                  "haric_tutulan_deneme": r["haric_tutulan_deneme"],
                  "not": ("Dosyada ad, kimlik ve ayırt edici yoktur; kodlar rastgeledir. Ölçme testlerinin kısa yazılı "
                          "cevapları ham metin olarak VAR: paylaşmadan önce içinde ad ya da kimlik geçmediğini kontrol et.")
                  if a.get("ham_yanitlar") else
                  "Dosyada ad, kimlik, ayırt edici ve serbest metin yoktur; kodlar rastgeledir."})


# ---------- Tahta ----------
def _ayni_klasor(a, b):
    try:
        return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))
    except (TypeError, ValueError):
        return False


def baska_kurulum_mu(d):
    """Açık sunucu başka bir KlinikKoç kurulumundan mı? Eski sürüm sunucu yolunu söylemez: o zaman None."""
    kok = (d or {}).get("kok")
    if not kok:
        return None
    return None if _ayni_klasor(kok, KOK) else kok


def ar_ses_yeniden_baslat(_):
    if not sunucu_acik():
        return metin({"durum": "sunucu kapalı", "not": "Önce tahtayi_ac."})
    try:
        return metin(istek("ses_yeniden", {}, zaman=10))
    except urllib.error.HTTPError as e:
        return metin({"durum": "desteklenmiyor", "hata": "Açık sunucu bu komutu bilmiyor (%s); sunucu penceresini "
                                                         "kapatıp tahtayi_ac'ı yeniden çağır." % e.code}, hata=True)


def ortak_uyarisi():
    """Ortak (bulut) klasör kullanılıyorsa ve başka bilgisayar açıksa ya da klasöre ulaşılamıyorsa Claude'a uyarı."""
    try:
        import ortak_klasor
        od = ortak_klasor.durum()
    except Exception:
        return {}
    if not od.get("uyari"):
        return {}
    return {"ortak_klasor_uyarisi": od["uyari"] + " Bunu öğrenciye derse başlamadan önce bir cümleyle söyle."}


def ar_ortak_klasor(a):
    import ortak_klasor
    islem = a.get("islem") or "durum"
    if islem == "durum":
        return metin(dict(ortak_klasor.durum(), adaylar=ortak_klasor.adaylar()))
    if a.get("onay") is not True:
        raise ValueError("Kullanıcının açık onayı gerekli (onay: true).")
    if islem == "ayarla":
        r = ortak_klasor.ayarla(str(a.get("yol") or ""))
        threading.Thread(target=makale_bulucu.ortak_esitle, daemon=True).start()
        return metin({**r, "not": "Öbür bilgisayarda da aynı bulut klasörü seçilmeli (ana ekran › Raporlarım › "
                                  "İki bilgisayarda çalışma ya da bu araç). Ders paketleri iki bilgisayara ayrı kurulur."})
    if islem == "kapat":
        return metin(ortak_klasor.kapat())
    raise ValueError("islem: durum | ayarla | kapat")


def ar_tahtayi_ac(_):
    d = sunucu_acik()
    yabanci = baska_kurulum_mu(d)
    if d and (yabanci or "kok" not in d):
        # Aynı bilgisayarda iki kurulum: açık sunucu başka klasörden. Dersler, görseller ve ses karışmasın diye
        # onu kapatıp bu kurulumun sunucusunu açarız. Eski sürüm sunucu kapatılamazsa kullanıcıya söyleriz.
        try:
            istek("kapat", {}, zaman=5)
            for _ in range(20):
                time.sleep(0.5)
                if not sunucu_acik():
                    break
        except Exception:
            pass
        d = sunucu_acik()
        if d:
            return metin({"durum": "başka kurulum", "hata": (
                "Bu bilgisayarda açık olan KlinikKoç sunucusu başka bir kurulumdan çalışıyor%s; bu kurulum: %s. "
                "Kullanıcıdan o kurulumun siyah sunucu penceresini (ya da BASLAT penceresini) kapatmasını iste, "
                "sonra tahtayi_ac'ı yeniden çağır." % (" (%s)" % yabanci if yabanci else " (eski bir sürüm)", KOK))},
                hata=True)
    if not d:
        sunucuyu_baslat()
        for _ in range(30):
            time.sleep(0.5)
            d = sunucu_acik()
            if d:
                break
        if not d:
            import komut
            return metin({"durum": "hata", "hata": "Yerel sunucu açılamadı. Bilgisayarda şunu çalıştırın: "
                                                    + komut.yazi("sunucu.py", "--sayfa", "canli.html")}, hata=True)
    if not d.get("bagli"):
        webbrowser.open("http://localhost:%d/canli.html" % PORT)
        for _ in range(40):
            time.sleep(0.5)
            d = sunucu_acik() or {}
            if d.get("bagli"):
                break
    if not d.get("bagli"):
        return metin({"durum": "bekleniyor", "not": "Tarayıcıda canli.html açılıyor; birkaç saniye sonra tekrar dene."})
    out_ortak = ortak_uyarisi()
    return metin({"durum": "hazır", "surum": surum_bilgisi(d), "tahta": d.get("sayfa"), "ses": d.get("ses"),
                  "dikte": dikte_durumu(d), **out_ortak,
                  "not": "Tahta açık. 'ses' alanı gerçekten kullanılacak sesi söyler (yedek sese düşüldüyse kullanıcıya bir "
                         "cümleyle söyle). Kullanıcı ilk açılışta sayfada 'başlat' düğmesine bir kez dokunmalı. Tarayıcı sesi "
                         "engellerse anlatım o cümlede bekler ve tahta_durumu'nda sayfa.ses_engelli true olur: kullanıcıdan "
                         "ekrandaki 'Sesi açmak için dokunun' düğmesine basmasını iste."})


def surum_bilgisi(d=None):
    """Çalışan program sürümü; yeni sürüm varsa (ya da sunucu başka sürümse) Claude'un söyleyeceği uyarı."""
    out = {"program": SURUM}
    sunucu = (d or {}).get("surum")
    if sunucu and sunucu != SURUM:
        out["sunucu"] = sunucu
        out["uyari"] = ("Tahta sunucusu %s, bu araç %s: güncellemeden sonra Claude masaüstü uygulaması eski araçlarla "
                        "çalışıyor. Kullanıcıdan Claude masaüstü uygulamasını TAMAMEN kapatıp yeniden açmasını iste; "
                        "pencereyi kapatmak yetmez: Windows'ta saatin yanındaki simge alanında Claude simgesine sağ tıklayıp "
                        "'Çıkış', Mac'te Claude › Çıkış (⌘Q)." % (sunucu, SURUM))
    try:
        g = surum_.denetle()
        if g.get("var") and not g.get("gelistirici"):
            out["yeni_surum"] = g.get("yeni_surum")
            out["uyari"] = ("Yeni sürüm var (%s; kurulu %s). Kullanıcıya bir cümleyle söyle: ana ekrandaki "
                            "'Güncelle' düğmesiyle tek tuşla güncellenir." % (g.get("yeni_surum"), SURUM))
    except Exception:
        pass
    return out


def dikte_durumu(d):
    """Mikrofonun hangi tanıyıcıyla çalıştığı ve Duyu'nun kurulum durumu."""
    out = {}
    sayfa = d.get("sayfa") if isinstance(d.get("sayfa"), dict) else {}
    if sayfa.get("dikte"):
        out["motor"] = sayfa["dikte"]
    try:
        r = urllib.request.Request(ADRES + "/api/duyu/durum")
        with urllib.request.urlopen(r, timeout=10) as y:
            du = json.loads(y.read().decode("utf-8"))
    except Exception:
        du = None
    if du is None:
        out["duyu"] = "bilinmiyor (sunucu eski sürüm olabilir)"
    elif not du.get("kurulu"):
        out["duyu"] = "kurulu değil"
        out["not"] = ("Mikrofon tarayıcının tanıyıcısıyla çalışıyor; alan terimlerini bozabilir. Daha doğru tanıma için "
                      "kullanıcıya bir kez şu komutu çalıştırmasını önerebilirsin: " + du.get("komut", ""))
    else:
        out["duyu"] = "hazır" if du.get("hazir") else ("kurulu" if du.get("model_indirildi")
                                                       else "kurulu, model ilk kullanımda indirilecek")
    out["terim_duzeltme"] = ("Dikteyle gelen sözlerde 'metin' terim sözlüğüyle düzeltilmiştir; 'ham_metin' tanıyıcının "
                             "ilk çıktısıdır. İkisi farklıysa ve anlam belirsizse öğrenciye kısaca sor. 'belirsiz: true' "
                             "tanıyıcının kendinden emin olmadığını söyler; bağlama uymayan gündelik sözcük de dikte "
                             "hatası olabilir (ör. 'hâlini' → 'kalesini'): tahmin etme, 'Şunu mu demek istediniz?' diye sor.")
    return out


# Serbest çizim (draw.shapes) alanları ve bütün tahta komutları tek yerde tanımlıdır: schema/tahta-komutlari.json.
# Denetleyici tools/komut_denetle.py'dir; tahta bilinmeyen alanı sessizce yok saydığı için Claude uyarılır.


_SABLONLAR = {}


def sablonlar():
    """Şablonların parça ve varyant dökümü (tools/sablonlar.json; node tools/sablon_dokum.mjs üretir)."""
    if not _SABLONLAR:
        try:
            with open(os.path.join(KOK, "tools", "sablonlar.json"), encoding="utf-8") as f:
                _SABLONLAR.update(json.load(f))
        except (OSError, ValueError):
            pass
    return _SABLONLAR


def sablon_ozeti(ad, varyant=None):
    """Bir şablonun Claude'a gösterilen bilgisi: varyantlar, parçalar (kimlik → tahtadaki adı), yalnız bazı
    varyantlarda bulunan parçalar."""
    s = sablonlar().get(ad)
    if not s:
        return None
    out = {"template": ad, "ad": s["ad"], "varyantlar": s["varyantlar"], "parcalar": dict(s["parcalar"])}
    if s.get("ayrinti"):
        out["ayrinti_parcalari"] = s["ayrinti"]
    if s.get("yalniz"):
        out["yalniz_bu_varyantlarda"] = s["yalniz"]
    if s.get("not"):
        out["not"] = s["not"]
    if s.get("takma"):
        out["eski_adlar"] = s["takma"]
    if varyant:
        if varyant not in s["varyantlar"]:
            out["uyari"] = "'%s' varyantı yok; geçerli: %s" % (varyant, ", ".join(s["varyantlar"]))
        else:
            # Bu durumda tahtada görünen gerçek etiket metinleri (bazı parçaların adı duruma göre değişir).
            out["bu_varyantta"] = {p: (s.get("adlar", {}).get(p, {}).get(varyant) or s["parcalar"][p])
                                   for p in sorted(_sablon_parcalari(s, varyant))}
    elif s.get("adlar"):
        out["adi_duruma_gore_degisen"] = s["adlar"]
        out["adi_notu"] = "Bu parçaların tahtadaki etiketi duruma göre değişir; kesin metin için variant ile sor."
    return out


def _sablon_parcalari(s, varyant):
    return {p for p in s["parcalar"] if p not in s.get("yalniz", {}) or varyant in s["yalniz"][p]}


def sablon_uyarilari(c, yer):
    """template'li draw: bilinmeyen şablon, varyant, parça (labels, highlight, isaretle.dogru, etiket_surukle.etiketler).
    Tahta bunları sessizce yok sayar (bilinmeyen varyant ilk varyant gibi çizilir); Claude'a geçerli adlar söylenir."""
    tum = sablonlar()
    ad = c.get("template")
    if not tum or not ad:
        return []
    s = tum.get(ad)
    if not s:
        return ["%s: '%s' şablonu yok; hiçbir şey çizilmedi. Geçerli şablonlar: %s" % (yer, ad, ", ".join(sorted(tum)))]
    out = []
    v = c.get("variant")
    if v and v not in s["varyantlar"]:
        out.append("%s: %s şablonunda '%s' varyantı yok, '%s' çizildi. Geçerli: %s"
                   % (yer, ad, v, s["varyantlar"][0], ", ".join(s["varyantlar"])))
        v = None
    v = v or s["varyantlar"][0]
    var = _sablon_parcalari(s, v) | set(s.get("takma") or {})
    istenen = []
    lab = c.get("labels")
    if isinstance(lab, list):
        istenen += [("labels", l.get("part") if isinstance(l, dict) else l) for l in lab]
    elif isinstance(lab, str) and lab not in ("hepsi", "all", "ayrinti"):
        out.append("%s: labels '%s' tanınmıyor; 'hepsi', 'ayrinti' ya da parça listesi ver" % (yer, lab))
    h = c.get("highlight")
    istenen += [("highlight", x) for x in (h if isinstance(h, list) else [h] if h else [])]
    isr = c.get("isaretle") if isinstance(c.get("isaretle"), dict) else {}
    dg = isr.get("dogru")
    istenen += [("isaretle.dogru", x) for x in (dg if isinstance(dg, list) else [dg] if dg else [])]
    es = c.get("etiket_surukle") if isinstance(c.get("etiket_surukle"), dict) else {}
    et = [x for x in (es.get("etiketler") or [])]
    istenen += [("etiket_surukle.etiketler", x) for x in et]
    yok, baska = [], []
    for alan, x in istenen:
        if x in var:
            continue
        if x in s["parcalar"]:
            baska.append("%s '%s' (yalnız: %s)" % (alan, x, ", ".join(s["yalniz"].get(x, []))))
        else:
            yok.append("%s '%s'" % (alan, x))
    if yok:
        out.append("%s: %s şablonunda bu parçalar yok, yok sayıldı: %s. Geçerli parçalar (%s): %s"
                   % (yer, ad, "; ".join(yok), v, ", ".join(sorted(var))))
    if baska:
        out.append("%s: %s şablonunun '%s' varyantında bu parçalar yok, yok sayıldı: %s" % (yer, ad, v, "; ".join(baska)))
    if c.get("etiket_surukle") is not None and not [x for x in et if x in var]:
        out.append("%s: etiket_surukle için geçerli etiket kalmadı; öğrenciye etiket kartı GÖSTERİLMEDİ." % yer)
    return out


def cizim_uyarilari(adimlar):
    """draw komutlarında: şekillerde bilinmeyen tür/alan ya da eksik zorunlu alan; şablonlarda bilinmeyen ad."""
    return komut_denetle.cizim_uyarilari(adimlar, sablon_uyarilari)


def dersle_ilgili_sablonlar(ders, eg, d, en_cok=4):
    """Derste adı geçen ya da başlığı dersin başlığıyla örtüşen şablonlar (egitmen_hazirla bunların parça listesini verir)."""
    tum = sablonlar()
    if not tum:
        return []
    ham = json.dumps([eg, d], ensure_ascii=False).lower()
    baslik = set(re.findall(r"[a-zçğıöşü]{5,}", ((eg or {}).get("baslik") or (d or {}).get("title") or "").lower()))
    puan = {}
    for ad, s in tum.items():
        p = 0
        if re.search(r"[\"'`]%s[\"'`]" % re.escape(ad), ham):
            p += 10
        p += len(baslik & set(re.findall(r"[a-zçğıöşü]{5,}", (s["ad"] + " " + ad).lower())))
        if p:
            puan[ad] = p
    return sorted(puan, key=lambda a: -puan[a])[:en_cok]


def _veri_alani_ozeti(tanim):
    """Sözlükteki bir veri alanının Claude'a gösterilen özeti: tür, zorunluluk, seçenekler, açıklama; iç alanlar."""
    tur = tanim.get("tur") or "herhangi"
    parca = [" | ".join(tanim["secenekler"]) if tanim.get("secenekler") else
             " ya da ".join(komut_denetle._TUR_ADI.get(t, t) for t in (tur if isinstance(tur, list) else [tur]))]
    if tanim.get("zorunlu"):
        parca.append("zorunlu")
    if tanim.get("varsayilan") is not None:
        parca.append("varsayılan %s" % tanim["varsayilan"])
    ozet = ", ".join(parca) + (". " + tanim["aciklama"] if tanim.get("aciklama") else "")
    ic = tanim.get("oge") or tanim.get("alanlar")
    if not ic:
        return ozet
    return {"aciklama": ozet, "her_oge" if tanim.get("oge") else "alanlar": {k: _veri_alani_ozeti(v) for k, v in ic.items()}}


# Örnek veri uydurmadır (hiçbir makaleden alınmadı); yalnız komutun biçimini gösterir.
_KAVRAM_ORNEKLERI = {
    "orman-grafigi": {"type": "draw", "template": "orman-grafigi", "veri": {
        "olcu": "RR", "baslik": "Örnek (uydurma veri)",
        "calismalar": [{"ad": "Örnek A 2001", "etki": 0.72, "alt": 0.51, "ust": 1.02, "agirlik": 40},
                       {"ad": "Örnek B 2004", "etki": 0.90, "alt": 0.70, "ust": 1.16, "agirlik": 60}],
        "ozet": {"etki": 0.83, "alt": 0.68, "ust": 1.01}, "sol_etiket": "Deney lehine", "sag_etiket": "Kontrol lehine",
        "kaynak": {"makale": "<dersin makale kimliği>", "sayfa": 7}}},
}
_KAVRAM_KURALLARI = {
    "orman-grafigi": [
        "Koordinat yazma: eksen, kare boyutu, elmas ve sayı sütunu şablon tarafından hesaplanır. shapes ile orman grafiği çizme.",
        "Sayıları kaynaktaki gibi ver (ondalık nokta ile: 0.75); tahtada Türkçe ondalık virgülle yazılır. alt ≤ etki ≤ ust.",
        "Kaynak: veri.kaynak {makale, sayfa} dersin makale listesindeki bir makaleyi göstermeli (tahta aracına ders alanını da "
        "ver). Kaynak yoksa, eksikse ya da makale derste yoksa grafiğin altına 'Taslak: veriler kaynaktan doğrulanmadı' yazılır. "
        "Kaynakta olmayan sayı uydurma; kavramı anlatmak için örnek veri kullanıyorsan baslik'ta örnek olduğunu söyle.",
        "En çok 15 çalışma; ad kısa olsun (yazar ve yıl), uzun ad kısaltılır.",
        "Üstüne not ya da ok eklemek için sonraki komutta ekle:true ile şekil gönder (template yazmadan); viewBox 0 0 160 90.",
    ],
}


def kavram_ozeti(ad):
    """Kavramsal şablonun Claude'a gösterilen bilgisi (alanlar komut sözlüğünden gelir)."""
    t = komut_denetle.kavram_sablonu(ad)
    if not t:
        return None
    out = {"template": ad, "ad": t.get("ad"), "tur": "kavramsal (veriyle beslenen)", "aciklama": t.get("aciklama"),
           "veri": {k: _veri_alani_ozeti(v) for k, v in (t.get("veri") or {}).items()},
           "kullanim": "draw{template:'%s', veri:{...}, title?}. variant, labels, highlight, isaretle bu şablonda çalışmaz." % ad}
    if _KAVRAM_KURALLARI.get(ad):
        out["kurallar"] = _KAVRAM_KURALLARI[ad]
    if _KAVRAM_ORNEKLERI.get(ad):
        out["ornek"] = _KAVRAM_ORNEKLERI[ad]
    return out


def kavram_kaynaklarini_bagla(adimlar, ders):
    """Kaynak kuralı: kavramsal şablonların veri.kaynak alanını dersin makale listesine bağlar (komutları yerinde
    değiştirir; bkz. komut_denetle.kavram_kaynagini_bagla). Makalenin kısa adını program yazar; derste olmayan makale
    kaynak sayılmaz ve grafik taslak notuyla çizilir. Döner: uyarılar."""
    out, makaleler = [], None
    for i, adim in enumerate(adimlar or [], 1):
        for c in (adim or {}).get("komutlar") or [] if isinstance(adim, dict) else []:
            if not isinstance(c, dict) or c.get("type") != "draw" or komut_denetle.kavram_sablonu(c.get("template")) is None:
                continue
            if makaleler is None:
                try:
                    makaleler = {str(k["id"]): k.get("kisa") or k.get("baslik") or str(k["id"])
                                 for k in (makale_bulucu.kaynaklar(ders) if ders else [])}
                except Exception:
                    makaleler = {}
            out += komut_denetle.kavram_kaynagini_bagla(c, makaleler, yer="adım %d" % i)
    return out


def ar_sablon_bilgisi(a):
    ad = (a.get("template") or "").strip()
    tum = sablonlar()
    if not tum:
        raise ValueError("Şablon dökümü (tools/sablonlar.json) bulunamadı.")
    kavramsal = komut_denetle.kavram_sablonlari()
    if not ad:
        out = {"sablonlar": {k: {"ad": v["ad"], "varyantlar": v["varyantlar"]} for k, v in tum.items()},
               "not": "Parça adları için sablon_bilgisi(template: '<ad>') çağır."}
        if kavramsal:
            out["kavramsal_sablonlar"] = {k: {"ad": v.get("ad")} for k, v in kavramsal.items()}
            out["kavramsal_notu"] = "Kavramsal şablon veri alır (draw{template, veri}); alanları için sablon_bilgisi(template: '<ad>') çağır."
        return metin(out)
    if ad in kavramsal:
        return metin(kavram_ozeti(ad))
    o = sablon_ozeti(ad, a.get("variant"))
    if not o:
        raise ValueError("'%s' şablonu yok. Geçerli: %s" % (ad, ", ".join(sorted(tum) + sorted(kavramsal))))
    o["kullanim"] = ("draw{template, variant, labels:'hepsi'|[parça], highlight:[parça], gecis:sn, olcu:false, "
                     "isaretle:{soru, dogru:[parça]}, etiket_surukle:{etiketler:[parça]}}. Parça KİMLİKLERİNİ (soldaki adlar) "
                     "kullan; tahtada sağdaki Türkçe ad görünür. olcu:false hazır etiketlerdeki şematik sayıları (mm) yazmaz: "
                     "makaleye bağlı derste, sayı makalede yoksa böyle çiz.")
    return metin(o)


def ar_tahta(a):
    adimlar = a.get("adimlar") or []
    if not isinstance(adimlar, list) or not adimlar:
        raise ValueError("adimlar boş")
    if _hedefler(a.get("hedef")):
        # Hedefli anlatım: vakadan derse dönüldü; vaka muafiyeti biter, "önce anlat" yeniden işler.
        OTURUM.vaka_dersleri.discard(a.get("ders") or OTURUM.ders)
    # Kaynak kuralı (4.1.3): kavramsal şablonun kaynağı dersin makale listesine bağlanır. Günlükten önce yapılır:
    # kaydedilen bölüm de yalnız doğrulanmış kaynağı taşır.
    kaynak_uyari = kavram_kaynaklarini_bagla(adimlar, a.get("ders") or OTURUM.ders)
    # Günlük için adımların gönderilmeden önceki hâli (videolari_coz video kimliğini bu bilgisayardaki dosya yoluna çevirir).
    gunluk_kaydi = None
    if gunluk_acik():
        gunluk_kaydi = {"ders": a.get("ders") or OTURUM.ders, "adimlar": json.loads(json.dumps(adimlar)),
                        "hedef": _hedefler(a.get("hedef")), "bolum": a.get("bolum")}
    gorseller = gosterilen_gorseller(adimlar)
    videolari_coz(adimlar, a.get("ders"))
    komut = {"tur": "adimlar", "adimlar": adimlar}
    if a.get("ders"):
        komut["ders"] = a["ders"]
    uyari = cizim_uyarilari(adimlar) + kaynak_uyari
    komut_uyari = komut_denetle.komut_uyarilari(adimlar)  # yalnız uyarır; komut olduğu gibi gider
    # Bölüm planı (4.1.3): bu anlatım planın hangi bölümü? Tahta, anlatım oynamaya başlayınca sayacı ilerletir.
    bolum = a.get("bolum")
    if bolum is not None:
        if komut_denetle.bolum_gosterimi_mi(bolum):
            komut["bolum"] = bolum.strip() if isinstance(bolum, str) else bolum
        else:
            komut_uyari = komut_uyari + ["bolum %r anlaşılmadı (tam sayı: 1'den başlayan sıra; yazı: bölümün id'si); "
                                         "bölüm sayacı değişmedi" % (bolum,)]
    r = gonder(komut, a.get("bekle", True) is not False)
    _gunluk_izle(r, gunluk_kaydi)
    _anlatim_izle(r, a.get("ders") or OTURUM.ders, _hedefler(a.get("hedef")), gorseller)
    if uyari and isinstance(r, dict):
        r["cizim_uyarilari"] = uyari[:12]
        r["cizim_notu"] = "Bu şekiller istediğin gibi çizilmemiş olabilir; tahta_durumu(goruntu: true) ile bak."
    if komut_uyari and isinstance(r, dict):
        r["komut_uyarilari"] = komut_uyari[:12]
    return metin(r)


def ar_soru_sor(a):
    # "Önce anlat" denetimi kural tablosunun ilk satırıdır (KURALLAR); soru buraya ancak kural durdurmadıysa gelir.
    komut = {"tur": "soru", "soru": a.get("soru"), "secenekler": a.get("secenekler")}
    for k in ("dogru", "aciklama", "anlat", "etiket"):
        if a.get(k) is not None:
            komut[k] = a[k]
    return metin(gonder(komut))


def tahta_goruntusu(en_fazla=1400):
    """Tahtanın o anki görüntüsü (PNG). Sayfa komutu sırasını beklemeden çıkarır (js/tahta-goruntu.js)."""
    y = istek("gonder", {"komut": {"tur": "goruntu", "en_fazla": int(en_fazla)}, "bekle": 15}, zaman=35)
    if isinstance(y, dict) and y.get("durum") == "sürüyor" and y.get("no"):
        y = istek("sonuc?no=%d&bekle=10" % int(y["no"]), zaman=30)
    return y


def ar_tahta_durumu(a):
    if a.get("goruntu"):
        try:
            y = tahta_goruntusu(a.get("en_fazla") or 1400)
        except urllib.error.URLError:
            return metin({"durum": "bağlı değil", "not": "tahtayi_ac ile aç."})
        png = (y or {}).get("png") if isinstance(y, dict) else None
        if not png or not str(png).startswith("data:image/png;base64,"):
            return metin({"durum": "görüntü alınamadı", "ayrinti": y,
                          "not": "Tahta sayfası açık mı ve güncel mi? Sayfayı yenileyip yeniden dene."})
        bilgi = {"baslik": y.get("baslik", ""), "boyut": "%sx%s" % (y.get("en"), y.get("boy")),
                 "not": "Tahtanın şu anki görüntüsü. Kendi çiziminde taşan, üst üste binen, okunmayan ya da yanlış "
                        "yerde duran bir şey varsa düzelt; öğrenciye bundan söz etmen gerekmez."}
        return {"content": [{"type": "image", "data": png.split(",", 1)[1], "mimeType": "image/png"},
                            {"type": "text", "text": json.dumps(bilgi, ensure_ascii=False)}]}
    if a.get("no"):
        try:
            r = _suruyor_notu(uzun_bekle(int(a["no"])))
            _anlatim_sonucu(int(a["no"]), r)  # beklenen bir anlatımsa ve bittiyse hedefi anlatılmış sayılır
            if gunluk_acik():
                _gunluk_tara()  # ondan önce sıraya girip biten çağrılar da günlüğe geçsin
            return metin(r)
        except urllib.error.URLError:
            return metin({"durum": "bağlı değil"})
    try:
        return metin(istek("durum?al=1", zaman=5))
    except Exception:
        return metin({"durum": "sunucu kapalı", "not": "tahtayi_ac ile aç."})


VIDEO_UZANTI = (".mp4", ".m4v", ".webm", ".ogv", ".mov")


def ders_videolari(ders):
    """Kimlik → {src | youtube, baslik, ...}. Klasördeki dosyalar (lessons/<ders>/videolar/) ve tanımlı bağlantılar.
    İsteğe bağlı lessons/<ders>/videolar/videolar.json: {"dosya.mp4": {"baslik", "aciklama", "credit"}}."""
    out = {}
    klasor = ders_yolu(ders, "videolar")
    bilgi = {}
    yol = os.path.join(klasor, "videolar.json")
    if os.path.exists(yol):
        try:
            with open(yol, encoding="utf-8") as f:
                bilgi = json.load(f) or {}
        except ValueError:
            bilgi = {}
    if os.path.isdir(klasor):
        for ad in sorted(os.listdir(klasor)):
            if not ad.lower().endswith(VIDEO_UZANTI):
                continue
            kimlik = os.path.splitext(ad)[0]
            b = bilgi.get(ad) or bilgi.get(kimlik) or {}
            out[kimlik] = dict(b, dosya=ad, src="/lessons/%s/videolar/%s" % (ders, urllib.request.quote(ad)),
                               boyut_mb=round(os.path.getsize(os.path.join(klasor, ad)) / 1e6, 1), internet=False)
    tanimli = dict((ders_json_ham(ders) or {}).get("videos") or {})
    tanimli.update((egitmen_json(ders) or {}).get("videolar") or {})
    for kimlik, v in tanimli.items():
        v = dict(v)
        if v.get("src") and not v["src"].startswith(("/", "http")):
            v["src"] = "/lessons/%s/%s" % (ders, v["src"])
        v["internet"] = bool(v.get("youtube") or str(v.get("src", "")).startswith("http"))
        out[kimlik] = v
    return out


def ders_json_ham(ders):
    yol = ders_yolu(ders, "ders.json")
    if not os.path.exists(yol):
        return None
    with open(yol, encoding="utf-8") as f:
        return json.load(f)


def ar_videolar(a):
    v = ders_videolari(a.get("ders"))
    if not v:
        return metin({"ders": a.get("ders"), "videolar": {},
                      "not": "Bu dersin videosu yok. Öğretmen videoları lessons/%s/videolar/ klasörüne koyabilir; "
                             "kullanıcı bir YouTube bağlantısı verirse {type:'video', youtube:'<bağlantı>'} ile oynatılır." % a.get("ders")})
    return metin({"ders": a.get("ders"), "videolar": v})


def videolari_coz(adimlar, ders):
    """tahta aracındaki video komutlarında 'video' kimliğini dosya yoluna ya da YouTube bağlantısına çevirir."""
    liste = None
    for adim in adimlar:
        for c in (adim or {}).get("komutlar") or []:
            if not isinstance(c, dict) or c.get("type") != "video" or c.get("src") or c.get("youtube"):
                continue
            if not c.get("video"):
                raise ValueError("video komutunda video, youtube ya da src gerekli")
            if not ders:
                raise ValueError("Ders videosu için tahta aracına ders alanını da ver")
            if liste is None:
                liste = ders_videolari(ders)
            v = liste.get(c["video"])
            if not v:
                raise ValueError("Video yok: %s. Bu dersin videoları: %s" % (c["video"], ", ".join(liste) or "yok"))
            for k in ("src", "youtube", "baslangic", "bitis"):
                if v.get(k) is not None and c.get(k) is None:
                    c[k] = v[k]
            if not c.get("caption") and (v.get("baslik") or v.get("caption")):
                c["caption"] = v.get("baslik") or v.get("caption")
            if v.get("credit"):
                c["credit"] = v["credit"]
            c.pop("video", None)


def _bekletilenleri_izle(r):
    """anlatima_devam sonucu: bekletilen anlatımlar numara aldı (r['bekletilen']: [{bekletme, no}]). Hedefleri artık
    numarayla izlenir. Döner: numaralar (oynama sırasıyla)."""
    nolar = []
    for x in (r.get("bekletilen") or []) if isinstance(r, dict) else []:
        if not isinstance(x, dict) or x.get("no") is None:
            continue
        nolar.append(int(x["no"]))
        with _GUNLUK_KILIT:
            kayit = _GUNLUK_BEKLETILEN.pop(x.get("bekletme"), None)
            if kayit:
                _GUNLUK_BEKLEYEN[int(x["no"])] = kayit
        iz = OTURUM.bekletilen_al(x.get("bekletme"))
        if iz:
            OTURUM.anlatim_bekliyor(int(x["no"]), iz[0], iz[1])
        gorsel_izi = OTURUM.bekletilen_gorsel_al(x.get("bekletme"))
        if gorsel_izi:
            OTURUM.gorsel_bekliyor(int(x["no"]), gorsel_izi[0], gorsel_izi[1])
    return nolar


def _bitenleri_isle(nolar):
    """Bitişi tek tek beklenmemiş komutların (bekletilip sırayla oynayanlar) sonuçlarını sorar ve işler. Beklemez,
    öğrencinin sözüne dokunmaz. Eski sunucuda bu istek yoktur; o zaman bir şey yapmaz."""
    if not nolar:
        return
    try:
        y = _ham_istek("sonuclar?no=" + ",".join(str(n) for n in nolar), zaman=5)
    except Exception:
        return
    for n, sonuc in ((y or {}).get("sonuclar") or {}).items():
        _anlatim_sonucu(int(n), sonuc)


def ar_anlatima_devam(a):
    birak = a.get("birak") is True
    r = gonder({"tur": "devam", "birak": birak}, bekle=True)
    no = r.get("anlatim_no")
    if birak:
        OTURUM.bekleyenleri_birak()  # bırakılan anlatımın hedefi anlatılmış sayılmaz (bekletilenler de bırakılır)
        with _GUNLUK_KILIT:
            _GUNLUK_BEKLETILEN.clear()
    bekletilen = [] if birak else _bekletilenleri_izle(r)
    suruyor = r.get("durum") in ("devam_ediyor", "zaten_suruyor") and bool(no)
    if birak or not (suruyor or bekletilen):
        return metin(r)
    # Anlatım sürüyor: bitişini tahta aracındaki gibi bekle (kullanıcı yine konuşursa hemen döner). Bekletilen
    # anlatımlar onun ardından sırayla oynar; sonuncusunun bitişi beklenir.
    try:
        s = _suruyor_notu(uzun_bekle(int(no))) if suruyor else None
        if s is not None:
            _anlatim_sonucu(int(no), s)  # araya girilen anlatım devamla bittiyse hedefi anlatılmış sayılır
        if bekletilen and (s is None or s.get("durum") == "bitti"):
            s = _suruyor_notu(uzun_bekle(bekletilen[-1]))
            _anlatim_sonucu(bekletilen[-1], s)
            _bitenleri_isle(bekletilen[:-1])
    except urllib.error.URLError:
        return metin(r)
    s["devam"] = r.get("durum")
    if bekletilen:
        s["bekletilen"] = bekletilen  # bekletilip şimdi sırayla oynayan komutların numaraları
    return metin(s)


SESSIZ_SINIR_SN = 600  # kullanıcı bu kadar süre hiç konuşmazsa dinleme döngüsü bırakılır
UYANDIRMALI_SINIR_SN = 180  # otomatik uyandırma açıksa Claude dinlemeyi daha erken bırakabilir: söz sohbete düşer


def ar_bekle(a):
    """Tek bekleme aracı: no verilirse anlatımın/sorunun bitmesini, verilmezse öğrencinin sözünü bekler."""
    if a.get("no"):
        return ar_tahta_durumu({"no": a["no"]})
    return ar_dinle(a)


def ar_dinle(a):
    bas = time.time()
    try:
        y = uzun_bekle(None)
        if isinstance(y, dict) and y.get("durum") == "sessiz":
            simdi = time.time()
            if OTURUM.sessizlik_bas is None:
                OTURUM.sessizlik_bas = bas
            gecen = int(simdi - OTURUM.sessizlik_bas)
            uyandirmali = bool(y.pop("uyandirma", False))
            sinir = UYANDIRMALI_SINIR_SN if uyandirmali else SESSIZ_SINIR_SN
            y["sessiz_sn"] = gecen
            y["devam"] = gecen < sinir
            if y["devam"]:
                y["not"] = "Kullanıcı ara vermiş olabilir; hemen yeniden bekle çağır."
            else:
                OTURUM.sessizlik_bas = None
                if uyandirmali:
                    y["not"] = ("Uzun sessizlik: beklemeyi bırak, sohbete tek cümlelik kısa bir not yaz. Otomatik uyandırma "
                                "açık: öğrenci tahtada konuşunca sözü bu sohbete 'Tahtadan sesli soru: ...' diye kendiliğinden "
                                "düşer; ona tahtada cevap ver.")
                else:
                    y["not"] = ("Uzun sessizlik: beklemeyi bırak. Sohbete kısa not yaz: tahtaya dönünce mikrofona basıp "
                                "konuşsun ya da buraya 'tahtaya bak' yazsın.")
        else:
            OTURUM.sessizlik_bas = None
            if isinstance(y, dict):
                y.pop("uyandirma", None)
        return metin(y)
    except urllib.error.URLError:
        return metin({"durum": "bağlı değil", "hata": "Yerel tahta sunucusu kapalı. Önce tahtayi_ac aracını çağır."})


def ar_durdur(_):
    OTURUM.bekleyenleri_birak()  # durdurulan anlatımın hedefi anlatılmış sayılmaz
    with _GUNLUK_KILIT:
        _GUNLUK_BEKLETILEN.clear()
    return metin(gonder({"tur": "dur"}, bekle=True))


# ---------- Makaleler (ders paketindeki makale listesi) ----------
def ar_makaleler(a):
    ders = a.get("ders")
    if not ders:
        return metin({"dersler": makale_bulucu.makaleli_dersler()})
    ders_yolu(ders)
    out = makale_bulucu.ozet(ders)
    aramada_durumu(ders, out)
    if a.get("ac"):
        if not sunucu_acik():
            sunucuyu_baslat()
            for _ in range(30):
                time.sleep(0.5)
                if sunucu_acik():
                    break
        webbrowser.open("http://localhost:%d/makaleler.html?ders=%s" % (PORT, ders))
        out["sayfa"] = "Makaleler sayfası tarayıcıda açıldı."
    if not out["pdf_okuyucu"]:
        out["uyari"] = "PDF okuyucu kurulu değil; inen makaleler metne çevrilemez. KUR dosyasını yeniden çalıştırın."
    eksik = [m["kisa"] for m in out["makaleler"] if m["durum"] in ("eksik", "hata", "aramada_degil")]
    if eksik:
        out["not"] = ("Eksik makaleler aramada yok. Öğrenciye söyle; makaleler sayfasında yayıncı bağlantısı var, "
                      "PDF'i indirip sayfaya sürükleyebilir.")
    return metin(out)


def aramada_durumu(ders, out):
    """'hazir' görünen her makalenin metni gerçekten aramada mı? Değilse durumu dürüstçe değiştirir."""
    try:
        if _DIZIN_KILIDI.acquire(timeout=2):
            try:
                bilgi_bankasi.dizinle([ders], sessiz=True)
            finally:
                _DIZIN_KILIDI.release()
        sayilar = bilgi_bankasi.makale_parca_sayilari(ders)
    except Exception as e:
        out["arama_dizini"] = "okunamadı: %s" % e
        return out
    for m in out.get("makaleler") or []:
        if m.get("durum") != "hazir" or m.get("nereden") == "ders" or m.get("eslesme") == "icerik":
            continue
        klasor = makale_bulucu.metin_klasoru(ders, m["id"])
        bilgi = {}
        try:
            with open(os.path.join(klasor, "bilgi.json"), encoding="utf-8") as f:
                bilgi = json.load(f)
        except (OSError, ValueError):
            pass
        n = sayilar.get(bilgi.get("kisa") or m.get("kisa"), 0)
        m["aramada"] = n
        if not n:
            m["durum"] = "aramada_degil"
            m["neden"] = ("PDF var ama metni aramaya girmedi. Makaleler sayfasında bu makaleyi yeniden ekleyin; yine "
                          "olmazsa PDF taranmış (resim) olabilir. Şimdilik makale_sayfasi_bak ile sayfaya bakabilirsin.")
    sayi = {}
    for m in out.get("makaleler") or []:
        sayi[m["durum"]] = sayi.get(m["durum"], 0) + 1
    out["sayilar"] = sayi
    return out


def ar_ders_paketi_ekle(a):
    yol = (a.get("zip") or "").strip().strip('"')
    if not yol:
        sayfayi_ac("makaleler.html#paketKutu")
        return metin({"durum": "sayfa açıldı", "not": "Ders paketleri sayfası tarayıcıda açıldı. Öğrenciden zip dosyasını "
                                                      "'Ders paketi ekle' alanına sürüklemesini iste."})
    yol = os.path.expanduser(yol)
    if not os.path.isfile(yol):
        raise ValueError("Dosya bulunamadı: %s. Dosyanın tam yolunu sor ya da zip vermeden çağırıp sayfayı aç." % yol)
    try:
        r = ders_paketi.yukle(yol, bool(a.get("uzerine")))
    except FileExistsError as e:
        return metin({"durum": "zaten kurulu", "not": "%s Öğrenci isterse uzerine: true ile yeniden çağır." % e})
    out = {"durum": "kuruldu", "ders": r["ders"], "baslik": r["baslik"], "makale": r["makale"]}
    if r["makale"]:
        out["makaleler"] = makale_bulucu.arka_planda_hazirla(r["ders"])
        out["not"] = ("Makaleler arka planda aranıyor; birkaç dakika sonra makaleler aracıyla durumu kontrol et. "
                      "Eksik kalanları öğrenci yayıncı sayfasından indirip ekleyebilir.")
    return metin(out)


def ar_makale_bul(a):
    ders = a.get("ders")
    ders_yolu(ders)
    if not makale_bulucu.kaynaklar(ders):
        return metin({"durum": "makale yok", "not": "Bu dersin paketinde makale listesi yok."})
    out = makale_bulucu.arka_planda_hazirla(ders)
    out["not"] = "Makaleler arka planda indiriliyor. Birkaç dakika sonra makaleler aracıyla durumu kontrol et."
    return metin(out)


def ar_makale_ekle(a):
    ders = a.get("ders") or makale_bulucu.KENDI
    ders_yolu(ders)
    yol = os.path.expanduser(a.get("dosya") or "")
    if not os.path.isfile(yol):
        raise ValueError("Dosya bulunamadı: %s" % yol)
    with open(yol, "rb") as f:
        veri = f.read()
    return metin(makale_bulucu.elle_ekle(ders, veri, os.path.basename(yol), a.get("kaynak") or None))


def ar_sihirbaz_oku(a):
    if not a.get("ders"):
        return metin({"taslaklar": sihirbaz.liste(),
                      "not": "Öğretmen yeni dersi sihirbaz sayfasında açar: http://localhost:%d/sihirbaz.html" % PORT})
    return metin(sihirbaz.claude_icin_malzeme(a["ders"]))


def ar_sihirbaz_oner(a):
    ders = a.get("ders")
    o = sihirbaz.oneri_yaz(ders, {k: a.get(k) for k in sihirbaz.ONERI_TURLERI}, kim="claude")
    out = {"durum": "yazıldı", "sayilar": {k: len(v) for k, v in o.items() if isinstance(v, list)},
           "not": "Öneriler sihirbaz sayfasında öğretmenin onayını bekliyor. Öğretmene bunu söyle."}
    if a.get("ac"):
        if not sunucu_acik():
            sunucuyu_baslat()
            for _ in range(30):
                time.sleep(0.5)
                if sunucu_acik():
                    break
        webbrowser.open("http://localhost:%d/sihirbaz.html?ders=%s" % (PORT, ders))
    return metin(out)


# ---- Claude'un sihirbaz araçları (4.1.3): taslak aç, not ekle ----
# İkisi de taslağa kendisi yazmaz; sunucunun sihirbaz sayfasına verdiği uçları çağırır (tek yazar, aynı denetim).
# Bilerek yalnız bu ikisidir: ders hazırlama işini Claude'a devreden bir "ders hazırlama yardımcısı" ayrı bir iştir.
NOT_UZANTILARI = (".docx", ".pdf", ".txt", ".md")
NOT_EN_BUYUK = 50 * 1024 * 1024


def _sunucu_hazir():
    if sunucu_acik():
        return
    sunucuyu_baslat()
    for _ in range(30):
        time.sleep(0.5)
        if sunucu_acik():
            return
    raise ValueError("Yerel KlinikKoç sunucusu açılamadı. Önce tahtayi_ac aracını çağır.")


def sihirbaz_istegi(yol, govde=None, ham=None, zaman=120):
    """Sunucunun sihirbaz ucu (/api/sihirbaz/<yol>). govde: JSON gövdesi; ham: dosya baytları. Sunucunun hata iletisi
    ValueError olarak yükselir. Başlık, isteğin Claude'un araç sürecinden geldiğini sunucuya söyler."""
    veri = ham if ham is not None else json.dumps(govde or {}, ensure_ascii=False).encode("utf-8")
    r = urllib.request.Request(ADRES + "/api/sihirbaz/" + yol, data=veri,
                               headers={"Content-Type": "application/octet-stream" if ham is not None else "application/json",
                                        "X-KlinikKoc-Arac": "1"})
    try:
        with urllib.request.urlopen(r, timeout=zaman) as y:
            return json.loads(y.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            ileti = json.loads(e.read().decode("utf-8")).get("hata")
        except Exception:
            ileti = None
        raise ValueError(ileti or "Sihirbaz isteği başarısız (HTTP %s)." % e.code)


def ar_sihirbaz_taslak_ac(a):
    ders, baslik = (a.get("ders") or "").strip(), (a.get("baslik") or "").strip()
    sihirbaz.ders_gecerli(ders)
    if not baslik:
        raise ValueError("Dersin başlığını ver (baslik).")
    alanlar = {k: a[k] for k in ("duzey", "egitmen") if a.get(k)}
    # Önce denetle, sonra aç: geçersiz düzey ya da eğitmen yarım bir taslak bırakmasın.
    if alanlar.get("duzey") and alanlar["duzey"] not in sihirbaz.DUZEYLER:
        raise ValueError("Düzey Lisans ya da Uzmanlık olmalı.")
    if alanlar.get("egitmen") and alanlar["egitmen"] not in sihirbaz.EGITMENLER:
        raise ValueError("Eğitmen inci ya da mercan olmalı.")
    _sunucu_hazir()
    t = sihirbaz_istegi("yeni", {"ders": ders, "baslik": baslik})
    if alanlar:
        t = sihirbaz_istegi("kart", {"ders": ders, "alanlar": alanlar})
    return metin({"durum": "açıldı", "ders": t.get("ders"), "baslik": t.get("baslik"), "duzey": t.get("duzey"),
                  "egitmen": t.get("egitmen"), "sayfa": "http://localhost:%d/sihirbaz.html?ders=%s" % (PORT, ders),
                  "not": TASLAK_AC_NOTU})


TASLAK_AC_NOTU = ("Boş taslak açıldı (yalnız ders kartı). Öğretmene söyle: makaleleri, ders notunu ve öteki adımları sihirbaz "
                  "sayfasında kendisi sürdürür. Senin önerilerin (sihirbaz_oner) onun onayını bekler.")
NOT_EKLE_NOTU = ("Not taslağa 'Claude ekledi, öğretmen onayı bekliyor' diye eklendi ve 'Hiç paylaşılmaz' durumunda. Öğretmene "
                 "söyle: sihirbazın 3. adımında notu onaylayıp paylaşım kademesini seçmeden not hiçbir pakete girmez ve "
                 "önerilere kaynak olmaz.")


def ar_sihirbaz_not_ekle(a):
    ders = sihirbaz.ders_gecerli((a.get("ders") or "").strip())
    yol = os.path.expanduser(a.get("dosya") or "")
    if not os.path.isfile(yol):
        raise ValueError("Dosya bulunamadı: %s. Öğretmenden notun bu bilgisayardaki tam yolunu iste." % yol)
    if not yol.lower().endswith(NOT_UZANTILARI):
        raise ValueError("Desteklenen not biçimleri: .docx, .pdf, .txt, .md")
    if os.path.getsize(yol) > NOT_EN_BUYUK:
        raise ValueError("Dosya çok büyük (en çok 50 MB).")
    kademe = a.get("kademe") or "fakulte"
    if kademe not in sihirbaz.KADEMELER:
        raise ValueError("Kademe fakulte, acik ya da paylasilmaz olmalı.")
    _sunucu_hazir()
    n = sihirbaz_istegi("not?" + urllib.parse.urlencode({"ders": ders, "ad": os.path.basename(yol), "kademe": kademe,
                                                         "ekleyen": "claude"}), ham=_ikili_oku(yol))
    out = {"durum": "eklendi, öğretmen onayı bekliyor", "ders": ders, "not_id": n.get("id"), "ad": n.get("ad"),
           "bolum_sayisi": n.get("bolum_sayisi"), "sozcuk": n.get("sozcuk"), "kademe": n.get("kademe"),
           "onerilen_kademe": n.get("onerilen_kademe"), "not": NOT_EKLE_NOTU}
    if n.get("yayin_izi"):
        out["yayin_izi"] = n["yayin_izi"]
        out["yayin_notu"] = ("Bu dosya yayımlanmış bir makaleye benziyor. Abonelikli makalenin metni pakete giremez; öğretmene "
                             "makaleyi DOI ile Makaleler adımına eklemesini söyle.")
    return metin(out)


# ---- Canlı anlatımı ders bölümü olarak kaydetme (4.1.3; yalnız öğretmen) ----
TASLAKSIZ_NOTU = ("Bu dersin sihirbaz taslağı yok (betikle üretilmiş ders ya da 'Kendi makalelerim'). Canlı anlatım yalnız "
                  "ders hazırlama sihirbazıyla hazırlanmış bir derse bölüm olarak kaydedilebilir; bu derste kaydedilemez.")
GUNLUK_SECIM_NOTU = ("Bu derste tahtada biten tahta çağrıları (eskiden yeniye). Bölüme girecek olanların sıra numaralarını "
                     "cagrilar ile, bölümün başlığını baslik ile vererek yeniden çağır. Öğrencinin sorusuna araya giren "
                     "cevapları (araya_girdi) bölüme alma.")
BOLUM_ONERI_NOTU = ("Bölüm sihirbaza 'bölüm önerisi' olarak yazıldı; pakete girmedi. Öğretmene söyle: sihirbazın 8. adımında "
                    "bölümü küçük tahtada adım adım önizleyip düzeltir, onaylar ya da siler. 'yalniz_canli' adımları oynatıcıda "
                    "eksik görünür; öğretmen önizlemede görür. Bölümün hazır sesi yoktur (oynatıcı tarayıcı sesiyle okur).")


def ar_anlatimi_kaydet(a):
    if anlatim_kaydi is None or sihirbaz is None:
        raise ValueError("Anlatımı bölüm olarak kaydetme yalnız öğretmen sürümünde vardır.")
    ders = (a.get("ders") or OTURUM.ders or "").strip()
    if not ders:
        raise ValueError("Hangi ders? ders alanını ver.")
    taslak = sihirbaz.kurulu_dersin_taslagi(ders)
    if not taslak:
        return metin({"durum": "kaydedilemez", "ders": ders, "not": TASLAKSIZ_NOTU}, hata=True)
    kurulu = ortak.ozel_kimlik(taslak)
    _gunluk_tara()
    kayitlar = anlatim_kaydi.gunluk(kurulu)
    istenen = a.get("cagrilar")
    if not istenen:
        out = {"ders": kurulu, "taslak": taslak, "cagrilar": anlatim_kaydi.gunluk_ozeti(kayitlar)[-60:], "not": GUNLUK_SECIM_NOTU}
        if not kayitlar:
            out["not"] = ("Bu ders için günlükte biten tahta çağrısı yok. Günlüğe yalnız tahtada sonuna kadar oynayan tahta "
                          "çağrıları girer; tahta çağrılarına ders alanını ('%s') ver." % kurulu)
        return metin(out)
    if not isinstance(istenen, list):
        raise ValueError("cagrilar bir sıra numarası listesi olmalı (ör. [3, 4, 5]).")
    sirali = {k.get("sira"): k for k in kayitlar}
    try:
        istenen = [int(x) for x in istenen]
    except (TypeError, ValueError):
        raise ValueError("cagrilar bir sıra numarası listesi olmalı (ör. [3, 4, 5]).")
    yok = [x for x in istenen if x not in sirali]
    if yok:
        raise ValueError("Günlükte bu sıra numaraları yok: %s. Önce cagrilar vermeden çağırıp listeye bak." % ", ".join(map(str, yok)))
    baslik = (a.get("baslik") or "").strip()
    if not baslik:
        raise ValueError("Bölümün başlığını ver (baslik).")
    secilen = [sirali[x] for x in istenen]
    adimlar = anlatim_kaydi.cevir(secilen)
    hedefler = _hedefler(a.get("hedef")) or list(dict.fromkeys(h for k in secilen for h in k.get("hedef") or []))
    # Görsel kimlikleri kurulu derste tanımlı olmalı (taslaktakiler de sayılır: sihirbaz ikisine de bakar).
    try:
        x = sihirbaz.bolum_onerisi_yaz(taslak, baslik, adimlar, hedefler, kim="claude",
                                       kaynak={"ders": kurulu, "cagrilar": istenen,
                                               "saat": [secilen[0].get("saat"), secilen[-1].get("saat")]})
    except ValueError as e:
        return metin({"durum": "kaydedilmedi", "neden": str(e)}, hata=True)
    out = {"durum": "öneri yazıldı", "taslak": taslak, "oneri_id": x.get("oneri_id"), "baslik": x.get("baslik"),
           "adim": len(x.get("adimlar") or []), "hedefler": x.get("hedefler"), "not": BOLUM_ONERI_NOTU}
    if x.get("canli"):
        out["yalniz_canli"] = x["canli"]
    if x.get("uyarilar"):
        out["komut_uyarilari"] = x["uyarilar"][:12]
    if x.get("yerel"):
        # Alıntı taşıyan bölüm: öğretmen onaylayıp kendi bilgisayarında kullanabilir; hiçbir pakete girmez.
        out["yalniz_bu_bilgisayarda"] = x["yerel"]["not"]
    return metin(out)


# ---------- Ders sonu: tamamlama raporu, tekrar kartları, depolama, arşiv ----------
def sayfayi_ac(adres):
    if not sunucu_acik():
        sunucuyu_baslat()
        for _ in range(30):
            time.sleep(0.5)
            if sunucu_acik():
                break
    webbrowser.open("http://localhost:%d/%s" % (PORT, adres))


def depolama_ozeti():
    d = ders_sonu.depolama()
    return {"kullanilan": ders_sonu.okunur_boyut(d["toplam_bayt"]), "sinir_gb": d["sinir_gb"], "asildi": d["asildi"],
            "dersler": [{"ders": x["ders"], "baslik": x["baslik"], "boyut": ders_sonu.okunur_boyut(x["toplam"]),
                         "son_acilma": x["son_acilma"], "tamamlandi": x["tamamlandi"],
                         **({"programla_gelir": True} if x["yerlesik"] else {})} for x in d["dersler"]],
            "arsiv_onerisi": d["arsiv_adaylari"][:5],
            "arsivdekiler": [{"ders": a["ders"], "baslik": a.get("baslik"), "tarih": a.get("tarih"), "dosya": a.get("dosya")}
                             for a in d["arsiv"]]}


DEPOLAMA_NOTU = ("Ders verisi sınırı aşıldı. Öğrenciye kısaca söyle ve 'Hangi dersleri arşive kaldıralım?' diye sor; "
                 "dersleri boyutları ve son açılma tarihleriyle say (öneri: en uzun süredir açılmayanlar). Arşivleme "
                 "otomatik değildir: yalnız öğrencinin seçtiği dersi ders_arsivle ile kaldır. PDF'ler ve tekrar kartları "
                 "kalır; ders istenince geri yüklenir. İsterse sınırı depolama sayfasından büyütebilir (depolama, ac: true).")


def ar_ders_bitir(a):
    ders = a.get("ders")
    ders_yolu(ders)
    kimlik = ogrenci_kimligi(a.get("ogrenci"))
    k, _ = depo().yukle(kimlik, ders)
    if k:  # rapor yalnız kaydı okur: bu oturumda gösterilen görseller rapordan önce kayda işlenir
        k["_kimlik"] = kimlik
        gosterilenleri_kayda_isle(k, ders)
        depo().yaz(kimlik, ders, kayit_temiz(k))
    r = ders_sonu.tamamlama_raporu(kimlik, ders, a.get("ogrenci_notu"))
    tespit = degerlendirme.claude_notu(kimlik, ders, a.get("claude_tespitleri") or [])
    oneri = ana_ekran.oneri_ekle(ders, a.get("program_onerileri") or []) if a.get("program_onerileri") else None
    out = {"durum": "tamamlandı", "rapor": r["dosya"], "tekrar_karti": r["kart_sayisi"],
           "genel_basari": karne_.yuzde(r["genel_basari"]), "gelistirilecek": r["gelistirilecek"],
           "yoklanmayan": r["yoklanmayan"], "claude_tespiti": len(tespit),
           "not": "Öğrenciye raporun yerini ve 3–4 cümlelik özetini söyle (en güçlü hedef, zorlandığı konu, tekrar kartı "
                  "sayısı). Ders yerinde kalır. Tekrar kartları zamanı gelince tekrar_listesi'nde çıkar."}
    if r.get("gosterilmeyen_sekiller"):
        out["gosterilmeyen_sekiller"] = r["gosterilmeyen_sekiller"]  # makalenin tahtada gösterilmeyen şekilleri (raporda da var)
    if a.get("form", True):
        sayfayi_ac("degerlendirme.html?ders=%s&ogrenci=%s" % (urllib.parse.quote(ders), urllib.parse.quote(kimlik)))
        out["form"] = "Değerlendirme formu tarayıcıda açıldı."
        out["not"] += (" Sonra kısaca söyle: tarayıcıda 2–3 dakikalık bir değerlendirme formu açıldı; isteğe bağlı ve "
                       "adsız. Kendi tespitlerin formun ikinci bölümünde; göndermeden önce görüp çıkarabilir. Göndermek "
                       "öğrenciye kalmış.")
    if oneri:
        out["program_onerisi"] = oneri
    else:
        out["program_onerisi_iste"] = PROGRAM_ONERISI_NOTU
    d = ders_sonu.depolama()
    if d["asildi"]:
        out["depolama"] = depolama_ozeti()
        out["depolama"]["not"] = DEPOLAMA_NOTU
    return metin(out)


PROGRAM_ONERISI_NOTU = (
    "Şimdi program_onerisi aracını çağır: bu derste PROGRAMIN KENDİSİNDE eksik ya da zor bulduğun 1–3 somut şeyi yaz "
    "(ör. gereken çizim şablonu yoktu, öğrencinin sorusu kaynakta bulunamadı, bir araç hata verdi ya da yavaştı, "
    "öğrenci bir düğmeyi bulamadı). Öğrencinin adını, başarısını ya da kişisel bilgisini yazma. Gerçekten bir şey "
    "yoksa çağırma. Öneriler yalnız bu bilgisayarda durur; kullanıcı isterse kendisi gönderir.")


def ar_program_onerisi(a):
    ders = a.get("ders")
    if ders:
        ders_yolu(ders)
    r = ana_ekran.oneri_ekle(ders, a.get("oneriler") or [])
    r["not"] = ("Kaydedildi (yalnız bu bilgisayarda; ana ekranda 'Geri bildirim' bölümünde görünür). Kullanıcıya tek "
                "cümleyle söyle: programı geliştirmek için birkaç not yazdın, isterse ana ekrandan görüp gönderebilir.")
    return metin(r)


def ar_calisma_secimi(_):
    s = ana_ekran.secim_metni()
    if not s["dersler"] and not s["pdfler"]:
        return metin({"secim": None, "not": "Ana ekranda işaretlenmiş bir ders ya da PDF yok. Öğrenciye hangi dersi "
                                            "çalışmak istediğini sor; dersler aracıyla listeyi görebilirsin."})
    if s.get("sinav") and s["dersler"]:
        return metin({"sinav": True, "sure": s["sinav"]["sure"], "secim_tarihi": s["tarih"],
                      "dersler": [{"ders": d, "baslik": b} for d, b in zip(s["dersler"], s["ders_adlari"])],
                      "not": "Öğrenci ana ekranda 'Sözlü sınav ol' düğmesine bastı: ders anlatma. "
                             "sinav_hazirla(dersler=%s, sure='%s') çağır ve dönen kurallarla Nilgün ol."
                             % (json.dumps(s["dersler"], ensure_ascii=False), s["sinav"]["sure"])})
    if s.get("sinav") and s["pdfler"]:
        return metin({"sinav": True, "sure": s["sinav"]["sure"], "secim_tarihi": s["tarih"],
                      "kendi_makaleleri": [{"makale": p, "baslik": b} for p, b in zip(s["pdfler"], s["pdf_adlari"])],
                      "not": "Öğrenci ana ekranda kendi makalelerini işaretleyip 'Sözlü sınav ol' düğmesine bastı: ders "
                             "anlatma. sinav_hazirla(dersler=['%s'], makaleler=%s, sure='%s') çağır ve dönen kurallarla "
                             "Nilgün ol." % (makale_bulucu.KENDI, json.dumps(s["pdfler"], ensure_ascii=False),
                                             s["sinav"]["sure"])})
    ana = s["dersler"][0] if s["dersler"] else makale_bulucu.KENDI
    diger = s["dersler"][1:]
    out = {"dersler": [{"ders": d, "baslik": b} for d, b in zip(s["dersler"], s["ders_adlari"])],
           "kendi_pdfleri": s["pdf_adlari"], "secim_tarihi": s["tarih"], "ilk_ders": ana}
    hazir = {}
    for pid, ad in zip(s["pdfler"], s["pdf_adlari"]):
        try:
            hd = makale_bulucu.hazir_ders_bul(pid)
        except Exception:
            hd = None
        if hd:
            hazir[ad] = hd
    if hazir:
        out["kendi_pdflerinin_hazir_dersleri"] = hazir
        out["hazir_ders_notu"] = ("Bu PDF'lerin öğretmenin hazırladığı (sunumlu, görselli) bir dersi de var. Öğrenci "
                                  "'sunumlu hâli', 'dersi' gibi bir şey isterse o derse geç (egitmen_hazirla(ders=...)); "
                                  "yalnız makaleyi tartışmak isterse kendi-makalelerim ile sürdür. Emin değilsen sor.")
    out["not"] = (
        "Öğrenci ana ekranda bunları işaretledi. egitmen_hazirla(ders='%s') ile başla ve tahtayi_ac çağır. " % ana
        + ("Sonra sırayla öteki dersler: %s (her biri için yeniden egitmen_hazirla). " % ", ".join(diger) if diger else "")
        + ("Öğrencinin kendi PDF'leri 'kendi-makalelerim' dersindedir: bilgi_ara(ders='kendi-makalelerim') ile "
           "onlardan da yararlan ve hangi makaleden aldığını söyle. Yalnız işaretlenen makaleleri kullan: %s. "
           % ", ".join(s["pdf_adlari"]) if s["pdfler"] else "")
        + "Birden çok konu seçildiyse önce kısa bir çalışma planı söyle (hangi sırayla, kaç dakika).")
    return metin(out)


def _makale_pdf(ders, kaynak):
    ders_yolu(ders)
    pdf = makale_sekil._pdf_yolu(ders, kaynak)
    if not pdf:
        raise ValueError("Bu makalenin PDF'i bu bilgisayarda hazır değil (%s). Önce makaleler sayfasından ekleyin." % kaynak)
    if not makale_sekil.cizici_var():
        raise ValueError("Şekil çizici (pypdfium2) kurulu değil: KUR dosyasını yeniden çalıştırın.")
    return pdf


def ar_makale_sayfasi_bak(a):
    pdf = _makale_pdf(a.get("ders"), a.get("kaynak"))
    veri = makale_sekil.onizleme(pdf, makale_sekil.pdf_sayfasi(a.get("ders"), a.get("kaynak"), a.get("sayfa")), a.get("bolge"))
    return {"content": [{"type": "image", "data": base64.b64encode(veri).decode("ascii"), "mimeType": "image/png"},
                        {"type": "text", "text": "Sayfa %s%s. Bölge [sol, üst, sağ, alt], 0–1 oran." % (
                            a.get("sayfa"), " (yalnız bölge)" if a.get("bolge") else "")}]}


def ar_makale_sekli_ekle(a):
    ders = a.get("ders")
    _makale_pdf(ders, a.get("kaynak"))
    hedef = str(a.get("hedef") or "").strip() or None
    if hedef and hedef not in dersin_modeli(ders).hedef_kimlikleri():
        raise ValueError("Bu derste böyle bir hedef yok: %s. Hedef kimliklerini egitmen_hazirla ya da ders_oku verir." % hedef)
    r = makale_sekil.tanimla(ders, a.get("ad"), a.get("kaynak"), a.get("sayfa"), a.get("bolge"),
                             a.get("baslik"), a.get("aciklama"), hedef=hedef)
    icerik = []
    if r.get("dosya") and os.path.exists(r["dosya"]):
        icerik.append({"type": "image", "data": base64.b64encode(_ikili_oku(r["dosya"])).decode("ascii"),
                       "mimeType": "image/png"})
    # Ders sihirbazla hazırlandıysa taslağa da yaz: yeniden paketlenince şekil tanımı kaybolmasın.
    taslak_ders = sihirbaz.kurulu_dersin_taslagi(ders) if sihirbaz else None
    if taslak_ders:
        sihirbaz.oge_kaydet(taslak_ders, "gorseller", dict(
            {"id": a.get("ad"), "baslik": a.get("baslik"), "aciklama": a.get("aciklama"), "makaleden": r["makaleden"]},
            **({"hedef": hedef} if hedef else {})))  # hedef verilmediyse taslaktaki seçim korunur
        r["sihirbaz_taslagi"] = taslak_ders
    r["not"] = ("Kesilen şekle bak: eksik ya da fazla kenar varsa bolge'yi düzeltip yeniden çağır. Şekil dosyası pakete "
                "girmez; öğrenci makaleyi ekleyince kendi bilgisayarında çizilir.")
    icerik.append({"type": "text", "text": json.dumps(r, ensure_ascii=False)})
    return {"content": icerik}


def ar_degerlendirme_notu(a):
    ders = a.get("ders")
    ders_yolu(ders)
    kimlik = ogrenci_kimligi(a.get("ogrenci"))
    t = degerlendirme.claude_notu(kimlik, ders, [{"tur": a.get("tur"), "ayrinti": a.get("ayrinti"), "yer": a.get("yer")}])
    return metin({"durum": "not alındı", "tespit_sayisi": len(t),
                  "not": "Öğrenciye bundan söz etmen gerekmez; ders sonunda formda görecek."})


def ar_degerlendirme_ozeti(a):
    k = a.get("klasor") or degerlendirme.klasor()
    if not os.path.isdir(k):
        return metin({"durum": "klasör yok", "klasor": k,
                      "not": "Öğrencilerden gelen form dosyalarını (.json ya da .txt) bir klasöre koyup yolunu ver."})
    cikis = os.path.join(k, "ozet-%s.md" % time.strftime("%Y-%m-%d")) if a.get("kaydet") else None
    r = degerlendirme.topla([k], cikis, bool(a.get("deneme_dahil")))
    return metin({"form_sayisi": r["form_sayisi"], "ozet": r["metin"], "dosya": r["dosya"],
                  "not": "Öğretmene en çok öne çıkan 3–5 bulguyu söyle: düşük puanlı sorular, sık geçen tespitler, "
                         "açık uçlu cevaplardaki ortak istekler."})


def ar_tekrar_karti_yaz(a):
    kimlik = ogrenci_kimligi(a.get("ogrenci"))
    k = ders_sonu.kart_sonucu(kimlik, a.get("ders"), a.get("kart"), bool(a.get("dogru")))
    return metin({"durum": "kaydedildi", "kutu": k["kutu"], "sonraki_tekrar": k["sonraki_tekrar"],
                  "ogrenildi": bool(k.get("ogrenildi"))})


def ar_eski_surumler(a):
    import eski_surumler
    eski = eski_surumler.bul()
    return metin({"eski_klasorler": eski, "yedek_yeri": eski_surumler.yedek_klasoru(),
                  "not": ("Eski klasör yok." if not eski else
                          "Hiçbir şey silinmedi. Kullanıcıya klasörleri say; silinmesini açıkça istediklerini "
                          "eski_surumleri_sil ile (onay: true) sil.")})


def ar_eski_surumleri_sil(a):
    import eski_surumler
    if a.get("onay") is not True:
        raise ValueError("Kullanıcının açık onayı gerekli (onay: true). Önce eski_surumler ile listeyi göster ve sor.")
    klasorler = [str(x) for x in (a.get("klasorler") or []) if x]
    if not klasorler:
        raise ValueError("klasorler gerekli")
    return metin({"sonuc": eski_surumler.temizle(klasorler)})


def ar_depolama(a):
    out = depolama_ozeti()
    if out["asildi"]:
        out["not"] = DEPOLAMA_NOTU
    if a.get("ac"):
        sayfayi_ac("makaleler.html#depolama")
        out["sayfa"] = "Depolama sayfası tarayıcıda açıldı."
    return metin(out)


def ar_ders_arsivle(a):
    r = ders_sonu.arsivle(a.get("ders") or "")
    r["acilan_yer"] = ders_sonu.okunur_boyut(r["acilan_yer"])
    r["boyut"] = ders_sonu.okunur_boyut(r["boyut"])
    r["not"] = ("Öğrenciye söyle: ders arşive kaldırıldı, arşiv zip'i ve PDF'lerin yeri burada; ilerlemesi ve tekrar "
                "kartları duruyor; isterse dersi depolama sayfasından ya da arsivden_geri_yukle ile geri getirebilir.")
    return metin(r)


def ar_arsivden_geri_yukle(a):
    dosya = os.path.expanduser(a.get("dosya") or "")
    if not dosya and a.get("ders"):
        g = next((x for x in ders_sonu.arsiv_listesi() if x["ders"] == a["ders"]), None)
        if not g:
            raise ValueError("Arşiv listesinde böyle bir ders yok: %s" % a["ders"])
        dosya = g["dosya"]
    if not os.path.isfile(dosya):
        raise ValueError("Arşiv dosyası bulunamadı: %s. Öğrenciden zip'in yerini iste." % (dosya or "-"))
    r = ders_sonu.geri_yukle(dosya)
    r["not"] = "Ders geri geldi; makaleler arka planda hazırlanıyor (makaleler aracıyla izle). İlerleme kaldığı yerden sürer."
    return metin(r)


ISLEYICILER = {"egitmen_hazirla": ar_egitmen_hazirla, "kayit_oku": ar_kayit_oku, "kayit_yaz": ar_kayit_yaz,
               "rapor_yaz": ar_rapor_yaz, "olcme_testi": ar_olcme_testi, "olcme_kaydet": ar_olcme_kaydet,
               "tahtayi_ac": ar_tahtayi_ac, "dersler": ar_dersler, "ders_oku": ar_ders_oku,
               "gorsel_bak": ar_gorsel_bak, "tahta": ar_tahta, "soru_sor": ar_soru_sor,
               "tahta_durumu": ar_tahta_durumu, "dinle": ar_dinle, "bekle": ar_bekle, "durdur": ar_durdur,
               "anlatima_devam": ar_anlatima_devam, "videolar": ar_videolar,
               "bilgi_ara": ar_bilgi_ara, "vakalar": ar_vakalar, "vaka_oku": ar_vaka_oku, "karne": ar_karne,
               "sinav_hazirla": ar_sinav_hazirla, "sinav_plani_kaydet": ar_sinav_plani_kaydet,
               "sinav_baslat": ar_sinav_baslat, "sinav_cevap": ar_sinav_cevap, "sinav_bitir": ar_sinav_bitir,
               "tekrar_listesi": ar_tekrar_listesi,
               "kayit_disa_aktar": ar_kayit_disa_aktar, "kayit_ice_aktar": ar_kayit_ice_aktar,
               "kayit_anonim_aktar": ar_kayit_anonim_aktar, "makaleler": ar_makaleler,
               "makale_bul": ar_makale_bul, "makale_ekle": ar_makale_ekle,
               "sihirbaz_oku": ar_sihirbaz_oku, "sihirbaz_oner": ar_sihirbaz_oner,
               "sihirbaz_taslak_ac": ar_sihirbaz_taslak_ac, "sihirbaz_not_ekle": ar_sihirbaz_not_ekle,
               "anlatimi_kaydet": ar_anlatimi_kaydet,
               "ders_bitir": ar_ders_bitir, "program_onerisi": ar_program_onerisi,
               "calisma_secimi": ar_calisma_secimi, "sablon_bilgisi": ar_sablon_bilgisi, "degerlendirme_notu": ar_degerlendirme_notu,
               "degerlendirme_ozeti": ar_degerlendirme_ozeti,
               "makale_sayfasi_bak": ar_makale_sayfasi_bak, "makale_sekli_ekle": ar_makale_sekli_ekle, "tekrar_karti_yaz": ar_tekrar_karti_yaz, "depolama": ar_depolama,
               "eski_surumler": ar_eski_surumler, "ortak_klasor": ar_ortak_klasor, "eski_surumleri_sil": ar_eski_surumleri_sil,
               "ders_arsivle": ar_ders_arsivle, "ders_paketi_ekle": ar_ders_paketi_ekle,
               "ses_yeniden_baslat": ar_ses_yeniden_baslat, "arsivden_geri_yukle": ar_arsivden_geri_yukle}
ISLEYICILER = {ad: kuralli(ad, f) for ad, f in ISLEYICILER.items()}  # kural tablosu: araçlar buradan geçer


def metin(veri, hata=False):
    t = veri if isinstance(veri, str) else json.dumps(veri, ensure_ascii=False, indent=1)
    out = {"content": [{"type": "text", "text": t}]}
    if hata:
        out["isError"] = True
    return out


# ---------- MCP (JSON-RPC, satır satır stdin/stdout) ----------
YAZ_KILIT = threading.Lock()  # kanal iş parçacığı ile ana döngü aynı anda yazmasın


def yaz(mesaj):
    with YAZ_KILIT:
        sys.stdout.buffer.write(json.dumps(mesaj, ensure_ascii=False).encode("utf-8") + b"\n")
        sys.stdout.buffer.flush()


# ---------- Claude Code kanalı (isteğe bağlı: --kanal) ----------
# Claude Code'un "channels" özelliği (araştırma önizlemesi) bir MCP sunucusunun oturuma kendiliğinden ileti
# göndermesine izin verir: notifications/claude/channel. Claude masaüstü sohbeti bunu desteklemez; bu yüzden
# yalnız --kanal ile açılır (yoksa söz, iletilmediği hâlde sunucudan alınıp kaybolurdu).
# Claude Code'u şöyle başlatın:  claude --dangerously-load-development-channels server:klinik-koc
KANAL = "--kanal" in sys.argv or os.environ.get("KLINIK_KOC_KANAL") == "1"
_kanal_basladi = False


def kanal_dongusu():
    while True:
        try:
            r = istek("kanal?bekle=25", zaman=45)
        except Exception:
            time.sleep(3)  # sunucu kapalı: tahtayi_ac açınca bağlanılır
            continue
        if r.get("durum") == "konustu" and r.get("metin"):
            sayfa = r.get("sayfa") or {}
            meta = {"kaynak": "tahta_mikrofonu"}
            if sayfa.get("ders"):
                meta["ders"] = str(sayfa["ders"])
            yaz({"jsonrpc": "2.0", "method": "notifications/claude/channel",
                 "params": {"content": r["metin"], "meta": meta}})


def kanali_baslat():
    global _kanal_basladi
    if KANAL and not _kanal_basladi:
        _kanal_basladi = True
        threading.Thread(target=kanal_dongusu, daemon=True).start()


# Beklemeli araçlar ayrı iş parçacığında, ötekiler eskisi gibi sırayla çalışır (kayıt dosyaları aynı anda yazılmasın).
BEKLEMELI = {"tahta", "soru_sor", "tahta_durumu", "dinle", "bekle", "anlatima_devam", "durdur", "tahtayi_ac"}
_SIRALI = threading.Lock()
_ISTEKLER = {}  # JSON-RPC id → çağrı bağlamı (iptal için)
_ISTEK_KILIT = threading.Lock()


def iptal_et(istek_no, neden=""):
    """Claude bir çağrıyı iptal etti (kullanıcı durdurdu ya da zaman aşımı): sunucudaki beklemesi hemen biter,
    o çağrıya verilmiş söz kuyruğa geri döner."""
    with _ISTEK_KILIT:
        c = _ISTEKLER.get(istek_no)
    if not c:
        return
    c["iptal"] = True
    c["neden"] = str(neden or "")
    _arka_planda("iptal?bekleme=%s" % c["bekleme"])


def _ogren(c, gecen):
    """Zaman aşımıyla kesilen bekleme: Claude'un bu bilgisayardaki araç süresi sınırını öğren."""
    neden = c.get("neden", "").lower()
    if c.get("araci") in BEKLEMELI and ("timed out" in neden or "timeout" in neden or "zaman" in neden) and gecen >= 25:
        _ayar_yaz("arac_bekleme_sn", max(20, int(gecen) - 12))


def arac_cagir(no, p):
    """tools/call: bağlam kurar, aracı çalıştırır, yanıtı yazar; teslim onayını ya da geri koymayı yapar."""
    ad = p.get("name")
    ilerleme = ((p.get("_meta") or {}).get("progressToken"))
    bas = time.time()
    c = {"bekleme": "%x-%s" % (os.getpid(), no), "teslimler": [], "iptal": False, "araci": ad,
         "bitis": bas + bekleme_butcesi(ilerleme is not None)}
    with _ISTEK_KILIT:
        _ISTEKLER[no] = c
    dur = threading.Event()
    if ilerleme is not None and ad in BEKLEMELI:
        def nabiz():
            # Çağrı uzun sürerken Claude'a "hâlâ çalışıyorum" bildirimi (zaman aşımını uzatabilir).
            while not dur.wait(NABIZ_SN):
                yaz({"jsonrpc": "2.0", "method": "notifications/progress",
                     "params": {"progressToken": ilerleme, "progress": int(time.time() - bas),
                                "message": "Tahta bekleniyor"}})
        threading.Thread(target=nabiz, daemon=True).start()
    _arka_planda("etkin", zaman=2)
    _BAGLAM.c = c
    try:
        if ad in BEKLEMELI:
            sonuc = isle({"jsonrpc": "2.0", "id": no, "method": "tools/call", "params": p})
        else:
            with _SIRALI:
                sonuc = isle({"jsonrpc": "2.0", "id": no, "method": "tools/call", "params": p})
        hata = None
    except Exception as e:
        sonuc, hata = None, e
    finally:
        _BAGLAM.c = None
        dur.set()
        with _ISTEK_KILIT:
            _ISTEKLER.pop(no, None)
    _arka_planda("etkin", zaman=2)
    if c["iptal"]:
        # İptal edilen çağrıya yanıt yazılmaz; ona verilmiş söz kaybolmasın, kuyruğa geri dönsün.
        for t in c["teslimler"]:
            _arka_planda("teslim?no=%d&onay=0" % int(t))
        _ogren(c, time.time() - bas)
        return
    basarisiz = hata is not None or (isinstance(sonuc, dict) and sonuc.get("isError"))
    try:
        if hata is not None:
            yaz({"jsonrpc": "2.0", "id": no, "error": {"code": -32603, "message": str(hata)}})
        else:
            yaz({"jsonrpc": "2.0", "id": no, "result": sonuc})
        yazildi = True
    except Exception:
        yazildi = False
    for t in c["teslimler"]:
        _arka_planda("teslim?no=%d&onay=%d" % (int(t), 1 if yazildi and not basarisiz else 0))


def isle(m):
    yontem, no, p = m.get("method"), m.get("id"), m.get("params") or {}
    if no is None:
        if yontem == "notifications/initialized":
            kanali_baslat()
        elif yontem == "notifications/cancelled":
            iptal_et(p.get("requestId"), p.get("reason"))
        return None  # bildirim: yanıt verilmez
    if yontem == "initialize":
        yetenek = {"tools": {}}
        if KANAL:
            yetenek["experimental"] = {"claude/channel": {}}
        return {"protocolVersion": p.get("protocolVersion") or "2025-06-18",
                "capabilities": yetenek,
                "serverInfo": {"name": AD, "title": "KlinikKoç", "version": SURUM},
                "instructions": TALIMAT}
    if yontem == "ping":
        return {}
    if yontem == "tools/list":
        return {"tools": araclar()}
    if yontem == "tools/call":
        f = ISLEYICILER.get(p.get("name"))
        if not f:
            raise LookupError("Bilinmeyen araç: %s" % p.get("name"))
        arg = p.get("arguments") or {}
        if arg.get("ogrenci") and arg.get("ders"):
            OTURUM.aktif.update(ogrenci=arg["ogrenci"], ders=arg["ders"])
        etkin_ornekle()
        try:
            return f(arg)
        except Exception as e:
            _hatayi_forma_yaz(p.get("name"), e)
            return metin("Hata: %s" % e, hata=True)
        finally:
            etkin_ornekle()
    if yontem in ("resources/list", "prompts/list"):
        return {yontem.split("/")[0]: []}
    raise NotImplementedError(yontem)


# OTURUM.aktif (son çalışılan öğrenci + ders): araç hataları o dersin değerlendirme formuna kendiliğinden yazılır.
def _hatayi_forma_yaz(arac, hata):
    if not OTURUM.aktif.get("ders") or arac in ("degerlendirme_notu", "degerlendirme_ozeti"):
        return
    try:
        degerlendirme.otomatik_not(ogrenci_kimligi(OTURUM.aktif["ogrenci"]), OTURUM.aktif["ders"],
                                   {"tur": "teknik", "ayrinti": "%s aracı hata verdi: %s" % (arac, str(hata)[:300])})
    except Exception:
        pass


def calis():
    while True:
        satir = sys.stdin.buffer.readline()
        if not satir:
            break
        satir = satir.strip()
        if not satir:
            continue
        try:
            m = json.loads(satir.decode("utf-8"))
        except Exception:
            yaz({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Geçersiz JSON"}})
            continue
        if m.get("method") == "tools/call" and m.get("id") is not None:
            # Araç ayrı iş parçacığında çalışır: o beklerken ping, iptal ve başka çağrılar hemen işlenir.
            threading.Thread(target=arac_cagir, args=(m["id"], m.get("params") or {}), daemon=True).start()
            continue
        try:
            sonuc = isle(m)
            if m.get("id") is not None:
                yaz({"jsonrpc": "2.0", "id": m["id"], "result": sonuc})
        except NotImplementedError as e:
            yaz({"jsonrpc": "2.0", "id": m.get("id"), "error": {"code": -32601, "message": "Yöntem yok: %s" % e}})
        except Exception as e:
            yaz({"jsonrpc": "2.0", "id": m.get("id"), "error": {"code": -32603, "message": str(e)}})


# ---------- Claude masaüstü ayarı (tools/claude_ayari.py) ----------
from claude_ayari import (AYAR_ADI, CAKISAN_SUNUCULAR, YOL_GOSTER, _ayar_yolu_arg, _paket_kimligi,  # noqa: E402,F401
                          ayar_adaylari, ayar_dosyalari, ayar_raporu, ayara_yaz, cakisanlar, sunucu_girdisi)


def kur(kaldir=False):
    elle = _ayar_yolu_arg()
    hedefler = [elle] if elle else ayar_dosyalari()
    if not hedefler:
        print(YOL_GOSTER)
        sys.exit(1)
    for yol in hedefler:
        cikan = ayara_yaz(yol, kaldir)
        print(("Kaldırıldı: " if kaldir else "Eklendi (Claude'un okuduğu dosya): ") + yol)
        for ad in cikan:
            print("Eski tahta bağlantısı çıkarıldı: '%s' (aynı araç adlarını kullanıyordu; Claude yanlış tahtayı "
                  "dinleyebilirdi). Eski ayar yedekte: %s.yedek" % (ad, yol))
    if not elle:
        for yol, tur, aciklama in ayar_adaylari():
            if tur == "eski":
                print("Atlandı (eski yer, Claude artık okumuyor): %s" % yol)
    if not kaldir:
        print("\nŞimdi Claude masaüstü uygulamasını TAMAMEN kapatın: saatin yanındaki ^ → Claude simgesi →")
        print("sağ tık → Çık (Mac'te Cmd+Q). Sonra yeniden açın.")
        print("Denetim: Claude'da Ayarlar › Geliştirici ekranında '%s' \"Çalışıyor\" görünmeli." % AD)
        print("Görünmüyorsa: aynı ekranda \"Yapılandırmayı düzenle\"ye basın, açılan dosyanın yolunu")
        import komut
        print("  %s  ile verin." % komut.yazi("tahta-mcp.py", "--kur", "--ayar", '"<yol>"'))
        print("Sonra Claude'a şunu yazın:  Tahtayı aç ve bana Şekil 2'yi anlat.")
        kayit_yeri_hazirla()


def kayit_yeri_hazirla():
    d = depo()
    d.hazirla()
    print("\nÖğrenci kayıtları bu klasörde durur (güncellemede silinmez):\n  " + d.kok)
    if d.tasima_raporu:
        print("Eski kayıtlar buraya kopyalandı (%d dosya); eski dosyalar silinmedi: %s" % (
            d.tasima_raporu["kopyalanan"], d.tasima_raporu["kaynak"]))


def kendini_dene():
    """Kurulumdan sonra hızlı denetim: araç listesi ve ders dosyaları okunuyor mu?"""
    print("KlinikKoç sürümü:", SURUM)
    print("Python:", sys.executable)
    print("Klasör:", KOK)
    print("Dersler:", ", ".join(g["id"] for g in katalog()) or "yok")
    print("Araçlar:", ", ".join(a["name"] for a in ARACLAR))
    print("Kayıt klasörü:", KAYIT_KOK or veri_yeri.kayit_kok())
    d = sunucu_acik()
    print("Yerel sunucu:", "açık, tahta " + ("bağlı" if d and d.get("bagli") else "bağlı değil") if d else "kapalı (Claude açacak)")
    satirlar, uyarilar = ayar_raporu()
    print("Claude ayar dosyaları:")
    for x in satirlar:
        print(x)
    for u in uyarilar:
        print("UYARI: " + u)
    if not uyarilar:
        print("Tamam: Claude'un okuduğu ayar dosyasında %s var." % AD)


if __name__ == "__main__":
    if "--kur" in sys.argv:
        kur()
    elif "--kaldir" in sys.argv:
        kur(kaldir=True)
    elif "--kayit-yeri" in sys.argv:
        kayit_yeri_hazirla()
    elif "--dene" in sys.argv:
        kendini_dene()
    elif "--kural-izi" in sys.argv:
        # Eğitmen metinlerinin güncel parmak izleri (egitmenler/DEGISIKLIKLER.md'ye yazmak için)
        print("KlinikKoç sürümü:", SURUM)
        for _e in list(EGITMENLER) + [NILGUN]:
            print("%s: %s" % (_e, kural_izi(_e)))
    else:
        calis()

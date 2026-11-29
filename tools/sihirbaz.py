#!/usr/bin/env python3
"""KlinikKoç ders hazırlama sihirbazı (öğretmen tarafı).

Öğretmen bir dersi adım adım tanımlar; sihirbaz taslağı saklar, önerileri getirir ve sonunda ders paketini kurar:

  1. Ders kartı: başlık, düzey, eğitmen (İnci: lisans, Mercan: uzmanlık), süre.
  2. Kaynaklar: DOI listesi yapıştırılır; künye, özet ve açık erişim bilgisi herkese açık kaynaklardan
     (Crossref, OpenAlex) gelir. Ana derleme işaretlenir.
  3. Öğretmenin içeriği: Word/PDF/metin ders notu (bölümlere ayrılır), vaka kartları, hazır sorular,
     "eğitimde dikkat edilecek yerler" ve bilinen yanılgılar. Her not, vaka ve soru bir paylaşım
     kademesi taşır: fakulte (yalnız fakülte paketi), acik (herkese açık, CC BY), paylasilmaz (yalnız bu
     bilgisayar).
  4. Öneriler: hedef taslakları, Bloom düzeyleri, terimler ve soru taslakları. Kural tabanlı öneriler her
     zaman çalışır; Claude (eğitmen aracı sihirbaz_oku/sihirbaz_oner) daha iyilerini yazar. Öğretmen her
     birini kabul eder, düzeltir ya da siler; onaylanmamış öneri pakete girmez.
  5. Paketle: dersi bu bilgisayara kurar (lessons/ozel-<ders>, tam hali) ve iki zip üretir:
     <ders>-acik.zip (yalnız açık içerik) ve <ders>-fakulte.zip (açık + fakülte). "paylasilmaz" hiçbir
     pakete girmez. Paketlerde makalelerin yalnız listesi vardır.

Taslaklar program klasörünün dışında, kalıcı veri klasöründe durur (güncellemede silinmez):
  <veri>/sihirbaz/<ders>/taslak.json   ve   <veri>/sihirbaz/<ders>/dosyalar/

Kullanım:
  python tools/sihirbaz.py --liste
  python tools/sihirbaz.py --yeni <ders-kimligi> --baslik "Akut periodontal lezyonlar"
  python tools/sihirbaz.py --doi <ders> 10.1111/jcpe.12941 10.1111/jcpe.12946
  python tools/sihirbaz.py --not <ders> notum.docx --kademe fakulte
  python tools/sihirbaz.py --oner <ders>          kural tabanlı öneriler
  python tools/sihirbaz.py --paketle <ders>
"""
import argparse
import copy
import functools
import glob
import hashlib
import html
import json
import os
import re
import shutil
import sys
import tempfile
import time
import urllib.parse
import uuid
import zipfile
from xml.etree import ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import anlatim_kaydi  # noqa: E402
import depo_json  # noqa: E402
import komut_denetle  # noqa: E402
import makale_bulucu as mb  # noqa: E402
import ortak  # noqa: E402
import veri_yeri  # noqa: E402

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KADEMELER = ("fakulte", "acik", "paylasilmaz")
KADEME_ADI = {"fakulte": "Yalnız fakülte", "acik": "Herkese açık (CC BY)", "paylasilmaz": "Hiç paylaşılmaz"}
BLOOM = ortak.BLOOM
DUZEYLER = ("Lisans", "Uzmanlık")
EGITMENLER = ("inci", "mercan")

# Hedef cümlesindeki fiilden Bloom düzeyi (öneri; öğretmen değiştirir). Sözcük kökleriyle eşlenir.
BLOOM_FIILLERI = [
    ("olustur", ("oluştur", "tasarla", "planla", "geliştir", "kurgula", "plan yap", "plan kur", "tedavi planı")),
    ("degerlendir", ("değerlendir", "savun", "gerekçelendir", "eleştir", "karar ver", "seç", "yargıla", "tartış")),
    ("cozumle", ("ayırt", "ayır", "karşılaştır", "çözümle", "analiz", "ilişkilendir", "ayırıcı tanı", "sorgula")),
    ("uygula", ("uygula", "hesapla", "kullan", "göster", "yorumla", "tanı koy", "muayene")),
    ("anla", ("açıkla", "özetle", "sınıflandır", "örnekle", "betimle", "tarif et", "anlat")),
    ("hatirla", ("tanımla", "say", "listele", "hatırla", "adlandır", "belirt", "sırala")),
]

TIBBI_EKLER = ("itis", "itisi", "oz", "ozis", "emi", "plasti", "ektomi", "patisi", "patiler", "algia", "oma")


# ---------- Dosya yardımcıları ----------
from depo_json import oku as _json_oku  # noqa: E402  (tek okuyucu: dosya yoksa ya da bozuksa varsayılan)
from depo_json import yaz as _json_yaz  # noqa: E402  (tek yazar: atomik)


def kimlik_yap(metin, onek=""):
    tr = str.maketrans("çğıöşüÇĞİÖŞÜâîû", "cgiosuCGIOSUaiu")
    s = re.sub(r"[^a-z0-9]+", "-", (metin or "").translate(tr).lower()).strip("-")[:50].strip("-")
    return (onek + s) if s else ""


def ders_gecerli(ders):
    if not ortak.taslak_kimligi_mi(ders):
        raise ValueError("Ders kimliği küçük harf, rakam ve tireden oluşmalı (ör. akut-periodontal-lezyonlar); "
                         "'ozel-' ile başlamamalı.")
    return ders


def sihirbaz_kok():
    return os.path.join(veri_yeri.veri_kok(), "sihirbaz")


def taslak_klasoru(ders):
    return os.path.join(sihirbaz_kok(), ders_gecerli(ders))


def taslak_yolu(ders):
    return os.path.join(taslak_klasoru(ders), "taslak.json")


def kurulu_dersin_taslagi(ders):
    """Kurulu bir dersin sihirbaz taslağının kimliği; taslağı yoksa None. Sihirbaz dersi lessons/ozel-<ders> olarak
    kurar, taslağı ise <ders> adıyla saklar: 'ozel-' öneki soyulur. Taslak kimliği olamayacak ad için de None."""
    aday = ortak.taslak_adayi(ders)
    try:
        return aday if os.path.exists(taslak_yolu(aday)) else None
    except ValueError:
        return None


def dosya_klasoru(ders):
    return os.path.join(taslak_klasoru(ders), "dosyalar")


def bos_taslak(ders, baslik=""):
    sablon = _json_oku(os.path.join(KOK, "sablonlar", "ders-taslagi-bos.json"), {}) or {}
    t = copy.deepcopy(sablon)
    t.pop("aciklama", None)
    t.update({"surum": 1, "ders": ders, "baslik": baslik or t.get("baslik") or ders,
              "olusturma": time.strftime("%Y-%m-%d %H:%M")})
    for k, v in (("duzey", "Lisans"), ("egitmen", "inci"), ("sure_dk", 20), ("kaynaklar", []), ("notlar", []),
                 ("vakalar", []), ("sorular", []), ("dikkat", []), ("yanilgilar", []), ("hedefler", []),
                 ("terimler", []), ("gorseller", []), ("onemli", []), ("cizimler", []), ("videolar", []),
                 ("oneriler", {})):
        t.setdefault(k, v)
    return t


def taslak_oku(ders):
    t = _json_oku(taslak_yolu(ders))
    if not isinstance(t, dict):
        raise FileNotFoundError("Böyle bir ders taslağı yok: %s" % ders)
    return t


def taslak_yaz(ders, t):
    t["guncelleme"] = time.strftime("%Y-%m-%d %H:%M")
    _json_yaz(taslak_yolu(ders), t)
    return t


def _tek_yazar(f):
    """Taslağı oku–değiştir–yaz yapan işlevler için: işlem taslağın kilidi altında yürür. Taslağa hem sunucu
    (sihirbaz sayfası) hem Claude'un araç süreci (sihirbaz_oner, makale_sekli_ekle) yazar; ikisi aynı anda yazarsa
    birinin değişikliği kaybolmasın. İnternete çıkan işlevler (doi_ekle, kunyeleri_yenile) kilidi uzun tutmamak için
    bu korumanın dışındadır."""
    @functools.wraps(f)
    def kilitli(ders, *a, **k):
        with depo_json.kilit(taslak_yolu(ders)):
            return f(ders, *a, **k)
    return kilitli


def _hazirlik_yeri(klasor):
    """Uzun süren dosya işi (büyük video yazma, not dönüştürme, vaka zip'i açma) için hedefin yanında geçici bir ad.
    İş taslağın kilidi DIŞINDA burada yapılır; kilit altında yalnız yerine taşınır ve taslak güncellenir. (Kilidi
    uzun tutan yazar ötekileri bekletir; bkz. depo_json.kilit.) Hedefle aynı klasörde olduğu için taşıma anlıktır."""
    os.makedirs(klasor, exist_ok=True)
    return os.path.join(klasor, ".ekleniyor-%s" % uuid.uuid4().hex)


def yeni(ders, baslik=""):
    ders_gecerli(ders)
    if os.path.exists(taslak_yolu(ders)):
        raise FileExistsError("Bu kimlikle bir taslak zaten var: %s" % ders)
    return taslak_yaz(ders, bos_taslak(ders, baslik))


def liste():
    out = []
    for yol in sorted(glob.glob(os.path.join(sihirbaz_kok(), "*", "taslak.json"))):
        t = _json_oku(yol) or {}
        out.append({"ders": t.get("ders") or os.path.basename(os.path.dirname(yol)), "baslik": t.get("baslik"),
                    "guncelleme": t.get("guncelleme"), "paket": (t.get("son_paket") or {}).get("tarih")})
    return out


# ---------- Ders kartı ve listeler ----------
ALANLAR = {"baslik": str, "duzey": str, "egitmen": str, "sure_dk": int, "aciklama_ogrenci": str,
           "geri_bildirim_eposta": str}


@_tek_yazar
def kart_guncelle(ders, alanlar):
    t = taslak_oku(ders)
    for k, v in (alanlar or {}).items():
        if k not in ALANLAR:
            continue
        if k == "duzey" and v not in DUZEYLER:
            raise ValueError("Düzey Lisans ya da Uzmanlık olmalı.")
        if k == "egitmen" and v not in EGITMENLER:
            raise ValueError("Eğitmen inci ya da mercan olmalı.")
        if k == "geri_bildirim_eposta" and v and not re.fullmatch(r"[^@\s<>\"]+@[^@\s<>\"]+\.[^@\s<>\"]+", str(v).strip()):
            raise ValueError("Geri bildirim adresi bir e-posta adresi olmalı.")
        if k == "geri_bildirim_eposta" and v:
            v = str(v).strip()
        t[k] = ALANLAR[k](v) if v is not None else None
    return taslak_yaz(ders, t)


LISTELER = {"dikkat", "yanilgilar", "sorular", "hedefler", "terimler", "kaynaklar", "notlar", "vakalar", "gorseller",
            "onemli", "cizimler", "videolar", "bolumler"}
# bolumler (4.1.3): öğretmenin onayladığı hazır anlatım bölümleri (canlı anlatımdan kaydedilen ya da elle yazılmış
#           ders.json'dan bir kez içe alınan). {id, baslik, hedefler [hedef id], kademe, adimlar [{id, say?, board?, ...}],
#           canli {adım id: [yalnız canlı tahtada çalışan özellikler]}, uyarilar, kaynak, onay}. Bu listeye yalnız
#           bolum_kabul ve ders_json_ice_al ekler; oge_kaydet eklemez. Paketle bunlardan ders.json'ı üretir.
# gorseller: makaleden şekiller                {id, baslik?, aciklama?, makaleden {kaynak, sayfa, bolge?}, hedef?}
#           hedef (4.1.3): şeklin bağlı olduğu öğrenme hedefi (çizimlerdeki hedef seçiminin aynısı). Yalnız
#           egitmen.json'a yazılır; şeklin dosyası hiçbir pakete girmez (öğrenci kendi PDF'inden çizer).
# onemli:   dersin önemli noktaları            {id, metin, hedef?}
# cizimler: tahtada kullanılacak hazır çizimler {id, baslik, sablon, varyant, bitis?, sure_sn?, tarif?, hedef?}
#           "bitis" doluysa canlandırmadır: çizim "varyant" durumundan "bitis" durumuna akar (animasyon tarifi = tarif).
#           tur (4.1.3): sablon (varsayılan; yukarıdaki) | serbest | kavram. Serbest ve kavramsal çizim tam bir draw
#           komutu taşır: {id, baslik, tur, komut: {type: "draw", ...}, tarif?, hedef?, onay?}. Öğretmen sihirbazda
#           önizleyip onaylamadan (cizim_onayla) pakete girmez; komut değişirse onay düşer.
CIZIM_TURLERI = ("sablon", "serbest", "kavram")
# videolar: {id, tur: youtube|dosya, adres (YouTube) | dosya (ad), baslik, baslangic?, bitis? (sn), hedef?, kademe}
YOUTUBE_KALIBI = re.compile(r"(?:youtu\.be/|youtube(?:-nocookie)?\.com/(?:watch\?(?:.*&)?v=|embed/|shorts/|live/))([A-Za-z0-9_-]{11})")
VIDEO_UZANTILARI = (".mp4", ".m4v", ".webm", ".ogv", ".mov")


@_tek_yazar
def oge_kaydet(ders, liste_adi, oge):
    """Bir listeye öğe ekler ya da aynı id'li öğeyi günceller (öğretmenin elle yazdığı ya da düzelttiği)."""
    if liste_adi not in LISTELER:
        raise ValueError("Bilinmeyen liste: %s" % liste_adi)
    if liste_adi == "bolumler":
        raise ValueError("Bölüm bu yoldan eklenmez: canlı anlatımdan kaydedilir (anlatimi_kaydet) ve sihirbazda onaylanır.")
    t = taslak_oku(ders)
    lst = t.setdefault(liste_adi, [])
    if liste_adi == "terimler":
        terim = (oge.get("terim") if isinstance(oge, dict) else str(oge)).strip()
        if terim and terim not in [x.get("terim") for x in lst]:
            lst.append({"terim": terim})
        return taslak_yaz(ders, t)
    oge = dict(oge)
    for a in ONAY_ALANLARI:  # onay bilgisi bu yoldan yazılamaz (bkz. not_onayla)
        oge.pop(a, None)
    if "kademe" in oge and oge["kademe"] not in KADEMELER:
        raise ValueError("Kademe fakulte, acik ya da paylasilmaz olmalı.")
    if liste_adi == "notlar" and any(x.get("id") == oge.get("id") and x.get("onay_bekliyor") for x in lst):
        # Claude'un eklediği not onaylanana kadar "Hiç paylaşılmaz"dır; kademesi yalnız onayla birlikte seçilir.
        for a in ("kademe", "izinli"):
            oge.pop(a, None)
    if "bloom" in oge and oge["bloom"] and oge["bloom"] not in BLOOM:
        raise ValueError("Bloom düzeyi şunlardan biri olmalı: " + ", ".join(BLOOM))
    if liste_adi == "videolar" and "adres" in oge:
        oge["adres"] = str(oge.get("adres") or "").strip()
        if oge["adres"] and not youtube_kimligi(oge["adres"]):
            raise ValueError("Bu bir YouTube bağlantısı değil. Örnek: https://www.youtube.com/watch?v=XXXXXXXXXXX")
        oge.setdefault("tur", "youtube")
    if liste_adi == "videolar":
        for a in ("baslangic", "bitis"):
            if a in oge:
                oge[a] = saniye(oge[a])
    if liste_adi == "sorular" and "secenekler" in oge:
        # Seçenekler: seçmeli soruda asıl seçenekler; açık uçlu soruda öğrenci takılınca gösterilecek yedek seçenekler.
        sec = [str(x).strip() for x in (oge.get("secenekler") or []) if str(x).strip()]
        if sec and len(sec) < 2:
            raise ValueError("En az iki seçenek gerekir.")
        oge["secenekler"] = sec[:6]
        if oge.get("dogru") is not None:
            try:
                oge["dogru"] = int(oge["dogru"])
            except (TypeError, ValueError):
                oge["dogru"] = None
            if oge["dogru"] is not None and not 0 <= oge["dogru"] < len(oge["secenekler"]):
                raise ValueError("Doğru seçenek listede yok.")
    if liste_adi == "cizimler":
        onceki = next((x for x in lst if x.get("id") == oge.get("id")), None) if oge.get("id") else None
        tur = oge.get("tur") or (onceki or {}).get("tur") or "sablon"
        if tur not in CIZIM_TURLERI:
            raise ValueError("Çizim türü sablon, serbest ya da kavram olmalı.")
        if tur != "sablon":
            komut = oge.get("komut", (onceki or {}).get("komut"))
            if "komut" in oge and isinstance(komut, dict):
                komut = oge["komut"] = copy.deepcopy(komut)  # kaynağın kısa adı komuta yazılır; çağıranın nesnesi değişmesin
            sorun = cizim_komutu_sorunlari(tur, komut, _makale_adlari(t))
            if sorun and sorun[0][0] == "hata":
                raise ValueError(sorun[0][1])
            oge["tur"] = tur
            oge["uyarilar"] = [m for _, m in sorun]
            if onceki is not None and "komut" in oge and oge["komut"] != onceki.get("komut"):
                onceki.pop("onay", None)  # çizim değişti: öğretmen yeniden önizleyip onaylar
    if liste_adi == "cizimler" and "sure_sn" in oge:
        try:
            oge["sure_sn"] = max(1, min(20, int(float(oge["sure_sn"]))))
        except (TypeError, ValueError):
            oge["sure_sn"] = 3
    if not oge.get("id"):
        onek = {"dikkat": "D", "yanilgilar": "Y", "sorular": "S", "hedefler": "H", "onemli": "N", "cizimler": "C",
                "videolar": "V"}.get(liste_adi, "X")
        var = {x.get("id") for x in lst}
        n = len(lst) + 1
        while "%s%d" % (onek, n) in var:
            n += 1
        oge["id"] = "%s%d" % (onek, n)
    for i, x in enumerate(lst):
        if x.get("id") == oge["id"]:
            yeni_oge = dict(x)
            yeni_oge.update(oge)
            lst[i] = yeni_oge
            break
    else:
        lst.append(oge)
    return taslak_yaz(ders, t)


# ---------- Serbest ve kavramsal çizimler (öğretmen onayıyla) ----------
def _sablon_adlari():
    return set(_json_oku(os.path.join(KOK, "tools", "sablonlar.json"), {}) or {})


def _sablon_adi_uyarisi(c, yer):
    ad = c.get("template")
    if ad and _sablon_adlari() and ad not in _sablon_adlari():
        return ["%s: '%s' adında bir şablon yok" % (yer, ad)]
    return []


def cizim_komutu_sorunlari(tur, komut, makaleler=None):
    """Serbest ya da kavramsal çizimin komutu için [("hata" | "uyari", ileti)]. hata: çizim saklanamaz.
    uyari: komut sözlüğünün uyarısı (çizim istenen gibi görünmeyebilir); uyarısı olan çizim onaylanamaz.
    makaleler ({kimlik: kısa ad}) verilirse kavramsal çizimin veri.kaynak alanı dersin makalelerine bağlanır."""
    if not isinstance(komut, dict) or komut.get("type") != "draw":
        return [("hata", "Serbest ya da kavramsal çizim tam bir draw komutu taşımalı: komut: {type: 'draw', ...}.")]
    sekiller = komut.get("shapes")
    if tur == "serbest":
        if komut.get("template"):
            return [("hata", "Serbest çizimde şablon (template) olmaz; hazır şablon için çizim türünü 'sablon' seçin.")]
        if not isinstance(sekiller, list) or not sekiller:
            return [("hata", "Serbest çizimde en az bir şekil (shapes) olmalı.")]
    if tur == "kavram" and komut_denetle.kavram_sablonu(komut.get("template")) is None:
        return [("hata", "Kavramsal çizim bir kavramsal şablon adı (template) taşımalı: %s."
                 % (", ".join(komut_denetle.kavram_sablonlari()) or "bu sürümde kavramsal şablon yok"))]
    d = anlatim_kaydi.bolum_denetle([{"id": "cizim", "board": [komut]}], sablon_uyarilari=_sablon_adi_uyarisi)
    if d["hatalar"]:
        return [("hata", d["hatalar"][0].replace("Adım cizim: ", ""))]
    uyarilar = list(d["uyarilar"])
    if tur == "kavram" and makaleler is not None:
        # Kaynak kuralı: veri.kaynak dersin bir makalesini göstermeli; kısa adı program yazar (komut yerinde değişir).
        uyarilar += komut_denetle.kavram_kaynagini_bagla(komut, makaleler, sil=False, yer="adım 1")
    return [("uyari", u.replace("adım 1, ", "").replace("adım 1: ", "")) for u in uyarilar]


def _makale_adlari(t):
    """Taslaktaki makaleler: {kimlik: kısa ad} (kavramsal çizimin kaynağı bunlardan biri olmalı)."""
    return {str(k["id"]): k.get("kisa") or k.get("baslik") or str(k["id"])
            for k in (t or {}).get("kaynaklar") or [] if isinstance(k, dict) and k.get("id")}


def cizim_onayli(c):
    """Çizim pakete girebilir mi? Şablon çizimi her zaman (şablonu seçiliyse); serbest ve kavramsal çizim yalnız
    öğretmen önizleyip onayladıysa."""
    if (c.get("tur") or "sablon") == "sablon":
        return bool(c.get("sablon"))
    return bool(c.get("onay")) and isinstance(c.get("komut"), dict)


@_tek_yazar
def cizim_onayla(ders, cid):
    """Öğretmen serbest ya da kavramsal çizimi sihirbazda önizledi ve onayladı. Komut sözlüğünün uyarısı olan çizim
    onaylanmaz (çizim eksik görünür; Claude'dan düzeltmesi istenir)."""
    t = taslak_oku(ders)
    c = next((x for x in t.get("cizimler", []) if x.get("id") == cid), None)
    if not c:
        raise ValueError("Çizim bulunamadı: %s" % cid)
    tur = c.get("tur") or "sablon"
    if tur == "sablon":
        raise ValueError("Şablon çizimleri onay gerektirmez.")
    sorun = cizim_komutu_sorunlari(tur, c.get("komut"), _makale_adlari(t))
    if sorun:
        raise ValueError("Çizim denetimden geçmedi, onaylanamaz: " + "; ".join(m for _, m in sorun[:3]))
    c["uyarilar"] = []
    c["onay"] = {"tarih": time.strftime("%Y-%m-%d %H:%M")}
    taslak_yaz(ders, t)
    return c


def youtube_kimligi(adres):
    m = YOUTUBE_KALIBI.search(str(adres or ""))
    return m.group(1) if m else None


def saniye(deger):
    """'90', '1:30', '01:02:03' → saniye (tam sayı) ya da None."""
    if deger is None or str(deger).strip() == "":
        return None
    try:
        parcalar = [float(x) for x in str(deger).strip().replace(",", ".").split(":")]
    except ValueError:
        raise ValueError("Süre '1:30' ya da '90' biçiminde olmalı.")
    sn = 0
    for x in parcalar:
        sn = sn * 60 + x
    return max(0, int(sn))


def video_ekle(ders, veri, ad, kademe="fakulte"):
    """Öğretmenin kendi video dosyası: taslağa kopyalanır. Büyük olduğu için varsayılan olarak yalnız fakülte paketine girer.
    Dosya (yüzlerce MB olabilir) taslağın kilidi dışında yazılır; kilit altında yalnız yerine konur ve taslak güncellenir."""
    if kademe not in KADEMELER:
        raise ValueError("Kademe fakulte, acik ya da paylasilmaz olmalı.")
    ad = os.path.basename(str(ad or "video.mp4").replace("\\", "/"))
    if not ad.lower().endswith(VIDEO_UZANTILARI):
        raise ValueError("Video dosyası mp4, m4v, webm, ogv ya da mov olmalı.")
    taban, uz = os.path.splitext(ad)
    ad = (kimlik_yap(taban) or "video") + uz.lower()
    taslak_oku(ders)  # taslak yoksa dosya yazılmadan hata
    klasor = os.path.join(dosya_klasoru(ders), "videolar")
    gecici = _hazirlik_yeri(klasor)
    try:
        with open(gecici, "wb") as f:
            f.write(veri)
        with depo_json.kilit(taslak_yolu(ders)):
            depo_json.yerine_koy(gecici, os.path.join(klasor, ad))
            t = taslak_oku(ders)
            var = next((v for v in t.setdefault("videolar", []) if v.get("dosya") == ad), None)
            if var:
                var.update(kademe=kademe, boyut=len(veri))
                taslak_yaz(ders, t)
                return var
            oge_kaydet(ders, "videolar", {"tur": "dosya", "dosya": ad, "baslik": taban, "kademe": kademe, "boyut": len(veri)})
            return taslak_oku(ders)["videolar"][-1]
    finally:
        if os.path.exists(gecici):
            os.remove(gecici)


@_tek_yazar
def oge_sil(ders, liste_adi, kimlik):
    if liste_adi not in LISTELER:
        raise ValueError("Bilinmeyen liste: %s" % liste_adi)
    t = taslak_oku(ders)
    anahtar = "terim" if liste_adi == "terimler" else "id"
    if liste_adi == "videolar":
        for x in t.get("videolar", []):
            if x.get("id") == kimlik and x.get("dosya"):
                try:
                    os.remove(os.path.join(dosya_klasoru(ders), "videolar", os.path.basename(x["dosya"])))
                except OSError:
                    pass
    t[liste_adi] = [x for x in t.get(liste_adi, []) if x.get(anahtar) != kimlik]
    if liste_adi == "notlar":
        shutil.rmtree(os.path.join(dosya_klasoru(ders), "notlar", kimlik), ignore_errors=True)
    if liste_adi == "vakalar":
        shutil.rmtree(os.path.join(dosya_klasoru(ders), "vakalar", kimlik), ignore_errors=True)
    return taslak_yaz(ders, t)


# ---------- Kaynaklar: DOI → künye ----------
def dois_ayikla(metin):
    """Yapıştırılan metinden (DOI listesi, kaynakça, bağlantılar) DOI'leri sırayla, tekrarsız çıkarır."""
    out = []
    for m in mb.DOI_KALIBI.findall(metin or ""):
        d = mb.doi_temizle(m)
        if d and d not in out:
            out.append(d)
    return out


def _yazar_kisaltma(yazar):
    soy = (yazar.get("family") or yazar.get("name") or "").strip()
    ad = (yazar.get("given") or "").strip()
    if re.fullmatch(r"[A-ZÇĞİÖŞÜ]{1,3}", ad):  # zaten baş harfler: "PN"
        bas = ad
    else:
        bas = "".join(p[0] for p in re.split(r"[\s.-]+", ad) if p)
    return (soy + (" " + bas.upper() if bas else "")).strip()


def kisa_ad(soyadlar, yil):
    if not soyadlar:
        return str(yil or "")
    if len(soyadlar) == 1:
        s = soyadlar[0]
    elif len(soyadlar) == 2:
        s = "%s ve %s" % tuple(soyadlar)
    else:
        s = "%s ve ark." % soyadlar[0]
    return ("%s %s" % (s, yil)).strip() if yil else s


def crossref_cevir(m, doi):
    """Crossref 'message' nesnesinden künye kaydı."""
    yazarlar = m.get("author") or []
    adlar = [_yazar_kisaltma(a) for a in yazarlar]
    if len(adlar) > 6:
        adlar = adlar[:6] + ["et al"]
    baslik = html.unescape(re.sub(r"<[^>]+>", "", " ".join(m.get("title") or []))).strip()
    dergi = (m.get("short-container-title") or m.get("container-title") or [""])[0]
    tarih = ((m.get("published-print") or m.get("published-online") or m.get("issued") or {}).get("date-parts") or [[None]])[0]
    yil = tarih[0] if tarih else None
    cilt, sayi, sayfa = m.get("volume"), m.get("issue"), m.get("page")
    atif = "%s. %s. %s." % (", ".join(adlar), baslik.rstrip("."), dergi) if adlar else "%s. %s." % (baslik, dergi)
    if yil:
        atif += " %s" % yil
        if cilt:
            atif += ";%s" % cilt + ("(%s)" % sayi if sayi else "")
        if sayfa:
            atif += ":%s" % sayfa.replace("-", "–")
        atif += "."
    atif += " doi:%s" % doi
    ozet = m.get("abstract")
    if ozet:
        ozet = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", ozet))).strip()
        ozet = re.sub(r"^(Abstract|ABSTRACT)\s*", "", ozet)
    lisans = None
    for lis in m.get("license") or []:
        u = (lis.get("URL") or "").lower()
        if "creativecommons.org/licenses/by/" in u:
            lisans = "CC BY"
        elif "creativecommons.org/licenses/by-nc" in u and not lisans:
            lisans = "CC BY-NC"
    soyadlar = [(a.get("family") or a.get("name") or "").strip() for a in yazarlar if a.get("family") or a.get("name")]
    return {"doi": doi, "baslik": baslik, "dergi": dergi, "yil": yil, "atif": atif,
            "kisa": kisa_ad(soyadlar, yil), "ozet": ozet, "lisans": lisans,
            "tur": m.get("type")}


def openalex_ozet(ters):
    """OpenAlex abstract_inverted_index → düz metin."""
    if not ters:
        return None
    konum = []
    for sozcuk, yerler in ters.items():
        for y in yerler:
            konum.append((y, sozcuk))
    return " ".join(s for _, s in sorted(konum)) or None


def kunye_getir(doi, ag=None):
    """Bir DOI'nin künyesi, özeti ve açık erişim durumu. İnternet yoksa yalnız DOI ile döner."""
    doi = mb.doi_temizle(doi)
    ag = ag or mb.Ag(zaman=20)
    k = {"doi": doi}
    q = urllib.parse.quote(doi, safe="/")
    try:
        cr = ag.json("https://api.crossref.org/works/" + q)
        k.update(crossref_cevir(cr.get("message") or {}, doi))
    except Exception as e:
        k["uyari"] = "Künye alınamadı: %s" % (ag.neden(e) if hasattr(ag, "neden") else
                                               ("internet yok" if not ag.ulasildi else "DOI bulunamadı"))
        k["_hata"] = str(e)[:200]
    try:
        w = ag.json("https://api.openalex.org/works/doi:" + q)
        oa = w.get("open_access") or {}
        k["acik_erisim"] = bool(oa.get("is_oa"))
        k["oa_turu"] = oa.get("oa_status")
        if not k.get("ozet"):
            k["ozet"] = openalex_ozet(w.get("abstract_inverted_index"))
        if not k.get("baslik") and w.get("title"):
            k["baslik"] = w["title"]
            k["yil"] = w.get("publication_year")
    except Exception:
        pass
    k.pop("_hata", None)
    return k


def doi_ekle(ders, metin, ag=None):
    """Yapıştırılan DOI'leri taslağa ekler ve künyelerini getirir. (eklenen, zaten olan) sayıları döner."""
    t = taslak_oku(ders)
    var = {mb.doi_temizle(k.get("doi")) for k in t["kaynaklar"]}
    yeni_dois = [d for d in dois_ayikla(metin) if d not in var]
    ag = ag or mb.Ag(zaman=20)
    kimlikler = {k["id"] for k in t["kaynaklar"]}
    for d in yeni_dois:
        k = kunye_getir(d, ag)
        kid = kimlik_yap(k.get("kisa") or d.replace("/", "-")) or "kaynak"
        n, taban = 2, kid
        while kid in kimlikler:
            kid, n = "%s-%d" % (taban, n), n + 1
        kimlikler.add(kid)
        k["id"] = kid
        k.setdefault("kisa", d)
        if not any(x.get("rol") == "ana" for x in t["kaynaklar"]) and not t["kaynaklar"]:
            k["rol"] = "ana"
        t["kaynaklar"].append(k)
    taslak_yaz(ders, t)
    return {"eklenen": len(yeni_dois), "zaten_vardi": len(dois_ayikla(metin)) - len(yeni_dois),
            "kaynaklar": t["kaynaklar"]}


def kunyeleri_yenile(ders, ag=None):
    """Künyesi eksik kalmış (ör. internet yokken eklenen) kaynakları yeniden sorar."""
    t = taslak_oku(ders)
    ag = ag or mb.Ag(zaman=20)
    for i, k in enumerate(t["kaynaklar"]):
        if k.get("doi") and (k.get("uyari") or not k.get("atif")):
            yeni_k = kunye_getir(k["doi"], ag)
            for alan in ("id", "rol"):
                if k.get(alan):
                    yeni_k[alan] = k[alan]
            t["kaynaklar"][i] = yeni_k
    return taslak_yaz(ders, t)


@_tek_yazar
def ana_kaynak(ders, kid):
    t = taslak_oku(ders)
    for k in t["kaynaklar"]:
        if k["id"] == kid:
            k["rol"] = "ana"
        elif k.get("rol") == "ana":
            k.pop("rol")
    return taslak_yaz(ders, t)


# ---------- Ders notu: Word / PDF / metin → bölümler ----------
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def docx_bolumleri(yol):
    """Word belgesini başlıklara göre bölümlere ayırır: [{baslik, duzey, metin}].
    Başlık: Heading/Başlık biçemli paragraf. Tablolar satır satır metne çevrilir."""
    with zipfile.ZipFile(yol) as z:
        kok = ET.fromstring(z.read("word/document.xml"))
        stiller = {}
        if "word/styles.xml" in z.namelist():
            for s in ET.fromstring(z.read("word/styles.xml")).iter(W + "style"):
                ad = s.find(W + "name")
                stiller[s.get(W + "styleId")] = (ad.get(W + "val") if ad is not None else "") or ""
    govde = kok.find(W + "body")
    bolumler, simdiki = [], {"baslik": "Giriş", "duzey": 1, "satirlar": []}

    def paragraf_metni(p):
        parcalar = []
        for e in p.iter():
            if e.tag == W + "t" and e.text:
                parcalar.append(e.text)
            elif e.tag in (W + "tab",):
                parcalar.append("\t")
            elif e.tag in (W + "br", W + "cr"):
                parcalar.append("\n")
        return "".join(parcalar).strip()

    def baslik_duzeyi(p):
        ppr = p.find(W + "pPr")
        if ppr is None:
            return None
        ol = ppr.find(W + "outlineLvl")
        if ol is not None and ol.get(W + "val", "").isdigit() and int(ol.get(W + "val")) < 3:
            return int(ol.get(W + "val")) + 1
        st = ppr.find(W + "pStyle")
        if st is None:
            return None
        sid = st.get(W + "val") or ""
        ad = (stiller.get(sid) or sid).lower()
        m = re.search(r"(heading|başlık|baslik|title)\s*(\d)?", ad)
        if not m:
            return None
        return int(m.group(2)) if m.group(2) else 1

    for e in list(govde) if govde is not None else []:
        if e.tag == W + "p":
            metin = paragraf_metni(e)
            if not metin:
                continue
            d = baslik_duzeyi(e)
            if d and d <= 2 and len(metin) < 160:
                if simdiki["satirlar"] or simdiki["baslik"] != "Giriş":
                    bolumler.append(simdiki)
                simdiki = {"baslik": metin, "duzey": d, "satirlar": []}
            else:
                simdiki["satirlar"].append(metin)
        elif e.tag == W + "tbl":
            for tr in e.iter(W + "tr"):
                hucreler = [paragraf_metni(tc) for tc in tr.iter(W + "tc")]
                hucreler = [h for h in hucreler if h]
                if hucreler:
                    simdiki["satirlar"].append(" | ".join(hucreler))
    bolumler.append(simdiki)
    return [{"baslik": b["baslik"], "duzey": b["duzey"], "metin": "\n".join(b["satirlar"]).strip()}
            for b in bolumler if b["satirlar"] or b["baslik"] != "Giriş"]


def tr_baslik(s):
    """Türkçe büyük/küçük harf kurallarıyla 'Başlık Biçimi' (TANI ÖLÇÜTLERİ → Tanı Ölçütleri)."""
    kucuk = s.replace("I", "ı").replace("İ", "i").lower()
    return " ".join((w[0].replace("i", "İ").upper() + w[1:]) if w else w for w in kucuk.split(" "))


def metin_bolumleri(metin):
    """Düz metin ya da Markdown: '#' başlıkları ya da tamamı büyük harf kısa satırlar bölüm açar."""
    bolumler, simdiki = [], {"baslik": "Giriş", "duzey": 1, "satirlar": []}
    for satir in metin.splitlines():
        s = satir.strip()
        m = re.match(r"^(#{1,3})\s+(.+)$", s)
        buyuk = len(s) < 80 and len(s.split()) <= 8 and s.upper() == s and re.search(r"[A-ZÇĞİÖŞÜ]{3}", s or "")
        if m or buyuk:
            if simdiki["satirlar"] or simdiki["baslik"] != "Giriş":
                bolumler.append(simdiki)
            simdiki = {"baslik": (m.group(2) if m else tr_baslik(s)), "duzey": len(m.group(1)) if m else 1, "satirlar": []}
        elif s:
            simdiki["satirlar"].append(s)
    bolumler.append(simdiki)
    return [{"baslik": b["baslik"], "duzey": b["duzey"], "metin": "\n".join(b["satirlar"]).strip()}
            for b in bolumler if b["satirlar"] or b["baslik"] != "Giriş"]


def pdf_bolumleri(yol):
    if not mb.pypdf_var():
        raise RuntimeError("PDF okuyucu kurulu değil: python tools/makale_bulucu.py --kur")
    from pypdf import PdfReader
    r = PdfReader(yol)
    du = mb._dizin_uret()
    return [{"baslik": "Sayfa %d" % (i + 1), "duzey": 1, "metin": du.temizle(p.extract_text() or "")}
            for i, p in enumerate(r.pages) if (p.extract_text() or "").strip()]


def notu_donustur(yol):
    uz = os.path.splitext(yol)[1].lower()
    if uz == ".docx":
        return docx_bolumleri(yol)
    if uz == ".pdf":
        return pdf_bolumleri(yol)
    if uz in (".txt", ".md"):
        with open(yol, encoding="utf-8", errors="replace") as f:
            return metin_bolumleri(f.read())
    if uz == ".doc":
        raise ValueError("Eski Word biçimi (.doc) okunamıyor. Word'de 'Farklı kaydet → .docx' ile kaydedip yeniden ekleyin.")
    raise ValueError("Desteklenen not biçimleri: .docx, .pdf, .txt, .md")


YAYIN_IZLERI = (
    (r"\b10\.\d{4,9}/\S+", "DOI numarası"),
    (r"©|\(c\)\s*\d{4}|copyright", "telif notu"),
    (r"all rights reserved|tüm hakları saklıdır|no part of this (article|publication)", "\"tüm hakları saklıdır\" notu"),
    (r"for personal use only|not for (re)?distribution|without (the )?written permission", "\"yalnız kişisel kullanım\" notu"),
    (r"\b(received|submitted)\b[^.]{0,40}\baccepted\b", "dergi geliş/kabul tarihleri"),
    (r"quintessence|elsevier|wiley|springer|taylor & francis|wolters kluwer|thieme|karger|sage publications",
     "yayınevi adı"),
)


def yayin_izi(bolumler, ilk=6000):
    """Not yayımlanmış bir dergi makalesine benziyorsa nedenlerini döner (boş liste: benzemiyor).
    Makalenin kendisi pakete giremez; öğretmene sorulur."""
    metin = " ".join("%s %s" % (b.get("baslik", ""), b.get("metin", "")) for b in bolumler)[:ilk].lower()
    return [ad for desen, ad in YAYIN_IZLERI if re.search(desen, metin)]


def not_girer(n, kademeler):
    """Not bu kademelerden kurulan bir pakete (ya da bu bilgisayardaki derse) girer mi? Claude'un eklediği not,
    öğretmen onaylayana kadar hiçbirine girmez (kademesine bakılmaz)."""
    return not n.get("onay_bekliyor") and n.get("kademe") in kademeler


def not_ekle(ders, veri, ad, kademe="fakulte", ekleyen=None):
    """ekleyen="claude": notu öğretmenin gösterdiği dosyadan Claude'un aracı ekledi. Not "Claude ekledi, öğretmen onayı
    bekliyor" diye işaretlenir, kademesi "Hiç paylaşılmaz" olur (istenen kademe yalnız öneri olarak saklanır) ve öğretmen
    sihirbazda onaylayıp kademesini seçene kadar hiçbir pakete girmez (bkz. not_onayla, not_girer).
    Dosyanın yazılması ve dönüştürülmesi (büyük PDF ya da DOCX uzun sürebilir) taslağın kilidi dışında, geçici bir
    klasörde yapılır; kilit altında yalnız notun kimliği belirlenir, klasör yerine taşınır ve taslak güncellenir."""
    if kademe not in KADEMELER:
        raise ValueError("Kademe fakulte, acik ya da paylasilmaz olmalı.")
    taslak_oku(ders)  # taslak yoksa dosya yazılmadan hata
    notlar = os.path.join(dosya_klasoru(ders), "notlar")
    gecici = _hazirlik_yeri(notlar)
    try:
        os.mkdir(gecici)
        yol = os.path.join(gecici, mb.guvenli_ad(ad, 120))
        with open(yol, "wb") as f:
            f.write(veri)
        bolumler = notu_donustur(yol)
        if not bolumler or sum(len(b["metin"]) for b in bolumler) < 50:
            raise ValueError("Bu dosyadan metin çıkmadı (taranmış PDF ya da boş belge olabilir).")
        _json_yaz(os.path.join(gecici, "bolumler.json"), bolumler)
        izler = yayin_izi(bolumler)
        with depo_json.kilit(taslak_yolu(ders)):
            t = taslak_oku(ders)
            nid = kimlik_yap(os.path.splitext(ad)[0], "not-") or "not-%d" % (len(t["notlar"]) + 1)
            var = {n["id"] for n in t["notlar"]}
            n, taban = 2, nid
            while nid in var:
                nid, n = "%s-%d" % (taban, n), n + 1
            klasor = os.path.join(notlar, nid)
            shutil.rmtree(klasor, ignore_errors=True)  # taslakta olmayan bir kimliğin artık klasörü kalmış olabilir
            depo_json.yerine_koy(gecici, klasor)
            t["notlar"].append({"id": nid, "ad": ad, "kademe": kademe, "bolum_sayisi": len(bolumler),
                                "basliklar": [b["baslik"] for b in bolumler],
                                "sozcuk": sum(len(b["metin"].split()) for b in bolumler)})
            if len(izler) >= 2:  # tek iz (ör. kaynakçadaki bir DOI) kendi notunda da olur
                t["notlar"][-1]["yayin_izi"] = izler
            if ekleyen == "claude":
                t["notlar"][-1].update(kademe="paylasilmaz", ekleyen="claude", onay_bekliyor=True, onerilen_kademe=kademe)
            taslak_yaz(ders, t)
            return t["notlar"][-1]
    finally:
        shutil.rmtree(gecici, ignore_errors=True)


@_tek_yazar
def not_onayla(ders, nid, kademe):
    """Öğretmen, Claude'un eklediği notu sihirbazda onaylar ve paylaşım kademesini seçer. Yalnız sihirbaz sayfasından
    çağrılır (sunucu, araç sürecinden gelen onayı kabul etmez)."""
    if kademe not in KADEMELER:
        raise ValueError("Onaylarken paylaşım kademesini seçin: fakulte, acik ya da paylasilmaz.")
    t = taslak_oku(ders)
    n = next((x for x in t.get("notlar", []) if x.get("id") == nid), None)
    if not n:
        raise ValueError("Not bulunamadı: %s" % nid)
    if not n.get("onay_bekliyor"):
        raise ValueError("Bu not onay beklemiyor.")
    n.pop("onay_bekliyor", None)
    n.pop("onerilen_kademe", None)
    n["kademe"] = kademe
    n["onay"] = {"tarih": time.strftime("%Y-%m-%d %H:%M")}
    taslak_yaz(ders, t)
    return n


def not_bolumleri(ders, nid):
    return _json_oku(os.path.join(dosya_klasoru(ders), "notlar", nid, "bolumler.json"), []) or []


def tum_bolumler(t):
    """Bütün notların bölümleri sırayla, kalıcı sayfa numaralarıyla: [(sayfa, not, bölüm)]. Onay bekleyen not da
    sayılır (onaylanınca hedeflerin sayfa numaraları kaymasın); içeriğinin nereye gireceğine not_girer karar verir."""
    out, sayfa = [], 0
    for n in t.get("notlar", []):
        for b in not_bolumleri(t["ders"], n["id"]):
            sayfa += 1
            out.append((sayfa, n, b))
    return out


# ---------- Vaka kartları ----------
def vaka_ekle(ders, veri, ad, kademe="fakulte"):
    """Vaka kartı JSON'u ya da bir vaka klasörünün zip'i (kart + görseller). Zip'in açılması, kartın denetimi ve
    görsellerin kopyalanması taslağın kilidi dışında, geçici klasörlerde yapılır; kilit altında yalnız vaka klasörü
    yerine taşınır ve taslak güncellenir."""
    if kademe not in KADEMELER:
        raise ValueError("Kademe fakulte, acik ya da paylasilmaz olmalı.")
    import vaka_denetle
    taslak_oku(ders)  # taslak yoksa hiçbir şey yazılmadan hata
    gecici = tempfile.mkdtemp()
    vakalar = os.path.join(dosya_klasoru(ders), "vakalar")
    klasor = _hazirlik_yeri(vakalar)
    try:
        if ad.lower().endswith(".zip"):
            with zipfile.ZipFile(_bayt_dosya(veri, gecici, "v.zip")) as z:
                for i in z.infolist():
                    p = i.filename.replace("\\", "/")
                    if i.is_dir() or ".." in p.split("/") or p.startswith("/") or p.startswith("__MACOSX/"):
                        continue
                    hedef = os.path.join(gecici, "ac", *p.split("/"))
                    os.makedirs(os.path.dirname(hedef), exist_ok=True)
                    with z.open(i) as k, open(hedef, "wb") as f:
                        shutil.copyfileobj(k, f)
            kartlar = glob.glob(os.path.join(gecici, "ac", "**", "*.json"), recursive=True)
            if len(kartlar) != 1:
                raise ValueError("Zip'te tam bir vaka kartı (.json) olmalı; bulunan: %d" % len(kartlar))
            kart_yolu = kartlar[0]
            gorsel_kok = os.path.dirname(kart_yolu)
        else:
            kart_yolu = _bayt_dosya(veri, gecici, "kart.json")
            gorsel_kok = None
        kart = _json_oku(kart_yolu)
        if not isinstance(kart, dict):
            raise ValueError("Vaka kartı okunamadı (geçerli bir JSON değil).")
        vid = kart.get("id") or kimlik_yap(os.path.splitext(ad)[0])
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,60}", vid or ""):
            raise ValueError("Vaka kimliği (id) küçük harf, rakam ve tireden oluşmalı.")
        kart["id"] = vid
        hatalar, uyarilar = [], []
        try:
            denetim_yolu = os.path.join(gecici, "denetim", vid + ".json")
            _json_yaz(denetim_yolu, kart)
            hatalar, uyarilar, _ = vaka_denetle.denetle(denetim_yolu)
            # Ders henüz kurulmadığı için derse bağlı denetimler paketlemede yapılır.
            hatalar = [h for h in hatalar if not any(x in str(h) for x in DERSE_BAGLI)]
            uyarilar = [u for u in uyarilar if not any(x in str(u) for x in DERSE_BAGLI)]
        except Exception as e:  # denetleyicinin arayüzü değişirse kartı yine al, uyar
            uyarilar = ["Vaka denetlenemedi: %s" % e]
        os.mkdir(klasor)
        _json_yaz(os.path.join(klasor, "kart.json"), kart)
        if gorsel_kok:
            for yol in glob.glob(os.path.join(gorsel_kok, "**", "*"), recursive=True):
                if os.path.isfile(yol) and yol.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                    # Düz klasöre: kartın 'gorsel' yolları paketlemede vakalar/<id>/<dosya adı> olur.
                    hedef = os.path.join(klasor, "gorseller", mb.guvenli_ad(os.path.basename(yol), 120))
                    os.makedirs(os.path.dirname(hedef), exist_ok=True)
                    shutil.copy2(yol, hedef)
        with depo_json.kilit(taslak_yolu(ders)):
            shutil.rmtree(os.path.join(vakalar, vid), ignore_errors=True)
            depo_json.yerine_koy(klasor, os.path.join(vakalar, vid))
            t = taslak_oku(ders)
            t["vakalar"] = [v for v in t["vakalar"] if v["id"] != vid] + [{
                "id": vid, "baslik": kart.get("baslik") or vid, "kademe": kademe, "kurgusal": kart.get("kurgusal"),
                "hata": [str(h) for h in hatalar][:10], "uyari": [str(u) for u in uyarilar][:10]}]
            taslak_yaz(ders, t)
            return t["vakalar"][-1]
    finally:
        shutil.rmtree(gecici, ignore_errors=True)
        shutil.rmtree(klasor, ignore_errors=True)


# Ders henüz kurulmadan anlamsız olan denetimler (paketlemeden sonra kurulan derste yeniden denetlenir).
DERSE_BAGLI = ("Ders bulunamadı", "derste yok", "Kart lessons/", "görsel dosyası yok", "dosya adıyla")


def _bayt_dosya(veri, klasor, ad):
    yol = os.path.join(klasor, ad)
    with open(yol, "wb") as f:
        f.write(veri)
    return yol


# ---------- Öneriler ----------
def bloom_oner(cumle):
    s = (cumle or "").lower()
    for duzey, kokler in BLOOM_FIILLERI:
        if any(k in s for k in kokler):
            return duzey
    return "anla"


def bilinen_terimler():
    out = set()
    for yol in [os.path.join(KOK, "ses", "terimler.json")] + glob.glob(os.path.join(KOK, "lessons", "*", "terimler.json")):
        j = _json_oku(yol, {}) or {}
        out.update(t for t in j.get("terimler") or [] if isinstance(t, str))
    return out


@_tek_yazar
def kural_onerileri(ders):
    """İnternetsiz, modelsiz öneriler: not başlıklarından hedef taslakları, fiilden Bloom düzeyi,
    notta geçen bilinen terimler ve sık geçen tıbbi sözcük öbekleri. Bekleyen önerilerin sonuna eklenir."""
    t = taslak_oku(ders)
    bolumler = [x for x in tum_bolumler(t) if not x[1].get("onay_bekliyor")]  # onaysız not öneriye kaynak olmaz
    hedefler = []
    for sayfa, n, b in bolumler:
        bas = b["baslik"].strip()
        if not bas or re.fullmatch(r"(giriş|sayfa \d+|kaynaklar|references)", bas.lower()):
            continue
        hedefler.append({"baslik": bas, "bloom": bloom_oner(bas), "sayfalar": [sayfa],
                         "gerekce": "Not bölümünün başlığından (%s)." % n["ad"]})
    if not hedefler:
        for sayfa, n, b in bolumler[:8]:
            ilk = re.split(r"(?<=[.!?])\s", b["metin"])[0][:120]
            hedefler.append({"baslik": ilk, "bloom": "anla", "sayfalar": [sayfa], "gerekce": "Sayfanın ilk cümlesi."})
    metin = " ".join(b["metin"] for _, _, b in bolumler) + " " + " ".join(k.get("ozet") or "" for k in t["kaynaklar"])
    kucuk = metin.lower()
    terimler = sorted({x for x in bilinen_terimler() if len(x) > 3 and x.lower() in kucuk})
    sayac = {}
    for m in re.finditer(r"\b([a-zçğıöşü]+(?:%s))\b" % "|".join(TIBBI_EKLER), kucuk):
        sayac[m.group(1)] = sayac.get(m.group(1), 0) + 1
    var = {x.lower() for x in terimler} | {x.get("terim", "").lower() for x in t.get("terimler", [])}
    for s, n in sorted(sayac.items(), key=lambda x: -x[1]):
        if n >= 3 and s not in var and len(s) > 5:
            terimler.append(s)
    terimler = [x for x in terimler if x.lower() not in {y.get("terim", "").lower() for y in t.get("terimler", [])}]
    sorular = [{"metin": "%s konusunu kendi sözlerinle açıkla." % h["baslik"], "tur": "acik", "bloom": "anla",
                "hedef_baslik": h["baslik"], "gerekce": "Hedef başına bir açık uçlu soru taslağı."}
               for h in hedefler[:6]]
    return oneri_yaz(ders, {"hedefler": hedefler, "terimler": terimler[:40], "sorular": sorular}, kim="kural")


CIZIM_TUR_ADI = {"sablon": "şablon", "serbest": "serbest çizim", "kavram": "kavramsal çizim"}
ONERI_TURLERI = ("hedefler", "terimler", "sorular", "yanilgilar", "onemli", "cizimler")
# Onay bilgisi taşıyan alanlar: yalnız öğretmenin sihirbazdaki onayıyla yazılır; öneriyle ya da araçla gelirse atılır.
ONAY_ALANLARI = ("onay", "onayla", "onay_bekliyor", "ekleyen", "onerilen_kademe")


def _oneri_ozu(x):
    """Önerinin içeriği (kimlik ve yazan dışında): aynı öneri ikinci kez gelirse tanımak için."""
    return json.dumps({k: v for k, v in x.items() if k not in ("oneri_id", "kim")}, ensure_ascii=False, sort_keys=True)


@_tek_yazar
def oneri_yaz(ders, oneriler, kim="claude"):
    """Önerileri taslağa yazar. Yeni öneriler bekleyenlerin SONUNA eklenir; bekleyen öneri, öğretmen kabul edene ya da
    silene kadar kalır (eskiden aynı türdeki bekleyenlerin hepsi siliniyordu: Claude ikinci kez öneri gönderince ya da
    "Hızlı öneriler"e basılınca öğretmenin henüz bakmadığı öneriler gidiyordu). Bekleyen bir önerinin aynısı yeniden
    eklenmez. Öneri kimlikleri taslakta saklanan sayaçtan gelir ve hiç yeniden kullanılmaz: sayfada eski kalmış bir
    kart başka bir öneriyi kabul edemez. Onaylanmadıkça pakete girmez."""
    t = taslak_oku(ders)
    o = t.setdefault("oneriler", {})
    sayaclar = t.setdefault("oneri_sayaclari", {})
    for tur in ONERI_TURLERI:
        if tur not in oneriler or oneriler[tur] is None:
            continue
        lst = [y for y in o.get(tur) or [] if isinstance(y, dict)]
        var = {_oneri_ozu(y) for y in lst}
        anahtar = "%s-%s" % (kim, tur[0])
        # Sayaç yoksa (eski taslak): bekleyen kimliklerin en büyüğünden sürer.
        n = max([int(sayaclar.get(anahtar) or 0)] + [int(m.group(1)) for m in (
            re.fullmatch(re.escape(anahtar) + r"-(\d+)", str(y.get("oneri_id") or "")) for y in lst) if m])
        for x in oneriler[tur]:
            if tur == "terimler":
                x = {"terim": x} if isinstance(x, str) else dict(x)
                if not x.get("terim"):
                    continue
            else:
                x = dict(x)
                if x.get("bloom") and x["bloom"] not in BLOOM:
                    x["bloom"] = bloom_oner(x.get("bloom"))
            for a in ("oneri_id", "kim") + ONAY_ALANLARI:  # onayı yalnız öğretmen verir; öneriyle gelemez
                x.pop(a, None)
            if tur == "cizimler" and x.get("tur") in ("serbest", "kavram"):
                if isinstance(x.get("komut"), dict):
                    x["komut"] = copy.deepcopy(x["komut"])
                x["uyarilar"] = [m for _, m in cizim_komutu_sorunlari(x["tur"], x.get("komut"), _makale_adlari(t))]
            if _oneri_ozu(x) in var:
                continue
            var.add(_oneri_ozu(x))
            n += 1
            x["oneri_id"] = "%s-%d" % (anahtar, n)
            x["kim"] = kim
            lst.append(x)
        sayaclar[anahtar] = n
        o[tur] = lst
    o["tarih"] = time.strftime("%Y-%m-%d %H:%M")
    o["kim"] = kim
    taslak_yaz(ders, t)
    return o


@_tek_yazar
def oneri_kabul(ders, tur, oneri_id, duzeltme=None):
    """Bir öneriyi (öğretmenin düzelttiği haliyle) asıl listeye taşır. Eklenemezse öneri listede kalır."""
    t = taslak_oku(ders)
    lst = (t.get("oneriler") or {}).get(tur) or []
    x = next((y for y in lst if y.get("oneri_id") == oneri_id), None)
    if not x:
        raise ValueError("Öneri bulunamadı (yenilenmiş olabilir).")
    oge = {k: v for k, v in x.items() if k not in ("oneri_id", "kim", "gerekce") + ONAY_ALANLARI}
    oge.update(duzeltme or {})
    if tur == "sorular":
        oge.setdefault("kademe", "fakulte")
    if tur in ("sorular", "yanilgilar", "onemli", "cizimler"):
        hb = oge.pop("hedef_baslik", None)
        if hb and not oge.get("hedef"):
            h = next((h for h in t.get("hedefler", []) if h.get("baslik") == hb), None)
            if h:
                oge["hedef"] = h["id"]
    # Önce ekle, sonra öneriden sil: ekleme bir denetime takılırsa (ör. tek seçenekli soru) öneri yerinde kalır.
    t = oge_kaydet(ders, tur, oge)
    o = t.get("oneriler") or {}
    o[tur] = [y for y in o.get(tur) or [] if y.get("oneri_id") != oneri_id]
    return taslak_yaz(ders, t)


@_tek_yazar
def oneri_reddet(ders, tur, oneri_id):
    t = taslak_oku(ders)
    o = t.get("oneriler") or {}
    o[tur] = [y for y in o.get(tur) or [] if y.get("oneri_id") != oneri_id]
    return taslak_yaz(ders, t)


def claude_icin_malzeme(ders, en_cok_sozcuk=6000):
    """Eğitmen aracı sihirbaz_oku için: Claude'un öneri yazması gereken her şey, kısaltılmış olarak."""
    t = taslak_oku(ders)
    bekleyen_notlar = [n.get("ad") for n in t.get("notlar", []) if n.get("onay_bekliyor")]
    bolumler = []
    kalan = en_cok_sozcuk
    for sayfa, n, b in tum_bolumler(t):
        if n.get("onay_bekliyor"):
            continue  # öğretmenin henüz onaylamadığı not öneriye kaynak olmaz
        sozler = b["metin"].split()
        al = sozler[:max(0, min(len(sozler), kalan))]
        kalan -= len(al)
        bolumler.append({"sayfa": sayfa, "not": n["ad"], "kademe": n["kademe"], "baslik": b["baslik"],
                         "metin": " ".join(al) + (" …" if len(al) < len(sozler) else "")})
    return {
        "ders": ders, "baslik": t.get("baslik"), "duzey": t.get("duzey"), "egitmen": t.get("egitmen"),
        "sure_dk": t.get("sure_dk"),
        "kaynaklar": [{"id": k["id"], "kisa": k.get("kisa"), "baslik": k.get("baslik"), "rol": k.get("rol"),
                       "ozet": (k.get("ozet") or "")[:1500]} for k in t["kaynaklar"]],
        "not_bolumleri": bolumler,
        "vakalar": [{"id": v["id"], "baslik": v.get("baslik")} for v in t["vakalar"]],
        "ogretmenin_sorulari": t.get("sorular"), "dikkat_edilecekler": t.get("dikkat"),
        "bilinen_yanilgilar": t.get("yanilgilar"),
        "onayli_hedefler": t.get("hedefler"), "onayli_terimler": [x["terim"] for x in t.get("terimler", [])],
        "onemli_noktalar": t.get("onemli"), "cizimler": t.get("cizimler"),
        "videolar": [{"id": v.get("id"), "baslik": v.get("baslik")} for v in t.get("videolar", [])],
        "talimat": ONERI_TALIMAT,
        **({"onay_bekleyen_notlar": bekleyen_notlar} if bekleyen_notlar else {}),
    }


ONERI_TALIMAT = """Öğretmen için ÖNERİ yaz; karar öğretmenindir. sihirbaz_oner aracıyla şunları gönder:
- hedefler: [{baslik, bloom (hatirla|anla|uygula|cozumle|degerlendir|olustur), sayfalar [not sayfa numaraları],
  gerekce (tek cümle)}]. Düzeye ve süreye uygun sayıda (20 dakikalık lisans dersi için 4–8). Başlık, öğrencinin
  yapacağı şeyi söyleyen kısa bir cümle olsun ("Nekrotizan gingivitisi herpetik gingivostomatitten ayırt eder").
  Lisans dersinde ağırlık hatirla/anla/uygula; uzmanlıkta cozumle/degerlendir/olustur. Yalnız notta ve makale
  özetlerinde olan konular. Onaylı hedeflerin aynısını yeniden önerme.
- terimler: [terim] — öğrencinin bilmesi ve konuşma tanımanın doğru yazması gereken alan terimleri (Türkçe; gerekirse
  İngilizcesi ayrı terim olarak).
- sorular: [{metin, tur (secmeli|acik), bloom, hedef_baslik, secenekler [metin], dogru (seçenek sırası, 0'dan),
  ornek_cevap (açıkta), rubrik [{olcut, zorunlu}] (açıkta), gerekce}] — her hedefe en az bir soru;
  vaka/klinik senaryo soruları uygula ve üstü düzeyler için. AÇIK UÇLU SORULARA DA 3–4 seçenek ve doğru yaz: eğitmen
  önce soruyu seçeneksiz sorar (serbest hatırlama), öğrenci takılırsa bu seçenekleri gösterir. Çeldiriciler bilinen
  yanılgılardan ve dikkat edilecekler listesinden gelsin; "hepsi/hiçbiri" kullanma.
- yanilgilar: [{metin, hedef_baslik}] — öğrencilerin bu konuda sık düştüğü yanlışlar (notta ya da dikkat
  edilecekler listesinde dayanağı olanlar).
- onemli: [{metin, hedef_baslik}] — dersin sonunda öğrencinin aklında kalması gereken önemli noktalar; her biri tek,
  kısa bir cümle (20 dakikalık derste 5–8 tane). Notta dayanağı olanlar.
- cizimler: [{baslik, sablon, varyant, bitis?, sure_sn?, tarif, hedef_baslik, gerekce}] — tahtada kullanılacak hazır
  anatomik çizimler. sablon ve varyant adlarını tahta aracının açıklamasındaki şablon listesinden AYNEN al (ör. sablon
  "dis", varyant "saglikli"). Bir değişimi göstermek gerekiyorsa canlandırma öner: "bitis" alanına varılacak durumu yaz
  (ör. varyant "saglikli", bitis "periodontitis", sure_sn 3); tarif = çizim akarken söylenecek bir-iki cümle
  (animasyon tarifi). Konuya uyan şablon yoksa şablonlu çizim önerme (aşağıdaki serbest çizime bak). Her hedefe en çok bir-iki çizim.
- cizimler (serbest çizim): uyan hazır şablon yoksa ve konu çizimle daha iyi anlaşılacaksa serbest çizim önerebilirsin:
  {baslik, tur: "serbest", komut: {type: "draw", shapes: [...]}, tarif, hedef_baslik, gerekce}. komut, tahta aracındaki
  draw komutunun aynısıdır (şablonsuz). Görsel seçerken sıra şudur: önce makalenin kendi şekli; yoksa hazır anatomik
  şablon; o da yoksa serbest çizim. Kaynakta olmayan ölçü (mm) yazma. Serbest çizim, öğretmen sihirbazda önizleyip onaylamadan pakete girmez.
Öğretmenin "dikkat edilecekler" listesine uy. Makale sonuçlarını kesinleştirme; araştırma ayrıntısı verme.
Bitince öğretmene önerilerin sihirbaz sayfasında onay beklediğini söyle."""


# ---------- Hazır anlatım bölümleri: öneri -> öğretmen onayı -> bolumler ----------
ADIM_ALANLARI = ("id", "say", "board", "question", "pauseAfter", "sourceRef", "basis")  # schema/ders.schema.json: step


def taslak_gorselleri(t):
    """Bölümlerin gösterebileceği görsel kimlikleri: taslaktaki makale şekilleri, içe alınmış dersin görselleri ve bu
    bilgisayara kurulu dersin görselleri."""
    out = {g.get("id") for g in t.get("gorseller", []) if g.get("id")}
    out |= set(((t.get("ders_iskeleti") or {}).get("assets") or {}))
    try:
        import ders_modeli
        import ders_paketi
        m = ders_modeli.oku(os.path.join(ders_paketi.KOK, "lessons", ortak.ozel_kimlik(t["ders"])), kati=False)
        out |= set(m.gorseller()) | set(((m.ders_json or {}).get("assets") or {}))
    except Exception:
        pass
    return out


def _adimlari_temizle(adimlar):
    """Yalnız ders şemasının adım alanları kalır; boş adım atılır."""
    out = []
    for a in adimlar or []:
        if not isinstance(a, dict):
            continue
        x = {k: copy.deepcopy(a[k]) for k in ADIM_ALANLARI if a.get(k) not in (None, "", [])}
        if len(x) > 1 or (x and "id" not in x):
            out.append(x)
    return out


def _adim_duzeltmeleri(adimlar, duzeltmeler):
    """Öğretmenin önizlemedeki düzeltmeleri: [{id, say?, sil?}]. Okunan metin değişebilir, adım silinebilir; tahta
    komutları ve sıra değişmez."""
    duz = {d.get("id"): d for d in duzeltmeler or [] if isinstance(d, dict)}
    out = []
    for a in adimlar:
        d = duz.get(a.get("id"))
        if d and d.get("sil"):
            continue
        a = dict(a)
        if d and "say" in d:
            metin = str(d.get("say") or "").strip()
            if metin:
                a["say"] = metin
            else:
                a.pop("say", None)
        if len(a) > 1:
            out.append(a)
    return out


def _bolumu_denetle(t, b):
    """Bölümün denetim bilgilerini (uyarilar, canli) yeniler; bölümün saklanmasını engelleyen hataları döndürür."""
    d = anlatim_kaydi.bolum_denetle(b.get("adimlar"), gorseller=taslak_gorselleri(t), sablon_uyarilari=_sablon_adi_uyarisi)
    b["uyarilar"], b["canli"] = d["uyarilar"], d["canli"]
    hatalar = list(d["hatalar"])
    kisit = bolum_kisiti(t, b) if b.get("kademe", "fakulte") in KADEMELER else None
    # Alıntı taşıyan bölüm onaylanabilir; yalnız bu bilgisayarda ("yerel") ya da yalnız fakülte paketinde
    # ("yalniz_fakulte": tek alıntısı "Yalnız fakülte" bir nottan) kalır; önizlemede bildirilir.
    for alan, paket in (("yerel", "yerel"), ("yalniz_fakulte", "fakulte")):
        if kisit and kisit["paket"] == paket:
            b[alan] = kisit
        else:
            b.pop(alan, None)
    if not str(b.get("baslik") or "").strip():
        hatalar.append("Bölümün başlığı yok.")
    if b.get("kademe", "fakulte") not in KADEMELER:
        hatalar.append("Kademe fakulte, acik ya da paylasilmaz olmalı.")
    return hatalar


def _bolum_alanlari(t, b, alanlar):
    """Öğretmenin düzeltebildiği alanlar: baslik, hedefler, kademe, adimlar (okunan metin, adım silme)."""
    alanlar = alanlar or {}
    if "baslik" in alanlar:
        b["baslik"] = str(alanlar["baslik"] or "").strip()
    if "kademe" in alanlar:
        b["kademe"] = alanlar["kademe"]
    if "hedefler" in alanlar:
        var = {h.get("id") for h in t.get("hedefler", [])}
        b["hedefler"] = [h for h in (alanlar["hedefler"] or []) if h in var]
    if "adimlar" in alanlar:
        b["adimlar"] = _adim_duzeltmeleri(b.get("adimlar") or [], alanlar["adimlar"])


@_tek_yazar
def bolum_onerisi_yaz(ders, baslik, adimlar, hedefler=None, kim="claude", kaynak=None):
    """Canlı anlatımdan çevrilmiş bir bölümü taslağa "bölüm önerisi" olarak yazar (bekleyen önerilere eklenir).
    Öğretmen sihirbazda önizleyip onaylayana kadar bolumler listesine ve pakete girmez. Denetimden geçmeyen bölüm
    yazılmaz (ValueError)."""
    t = taslak_oku(ders)
    var = {h.get("id") for h in t.get("hedefler", [])}
    x = {"baslik": str(baslik or "").strip(), "adimlar": _adimlari_temizle(adimlar),
         "hedefler": [h for h in (hedefler or []) if h in var]}
    hatalar = _bolumu_denetle(t, x)
    if hatalar:
        raise ValueError("Bölüm kaydedilemedi: " + " ".join(hatalar))
    bilinmeyen = [h for h in (hedefler or []) if h not in var]
    if bilinmeyen:
        x["uyarilar"] = x["uyarilar"] + ["Taslakta olmayan hedef çıkarıldı: %s" % ", ".join(map(str, bilinmeyen))]
    if kaynak:
        x["kaynak"] = kaynak
    o = t.setdefault("oneriler", {})
    lst = [y for y in o.get("bolumler") or [] if isinstance(y, dict)]
    ayni = next((y for y in lst if y.get("baslik") == x["baslik"] and y.get("adimlar") == x["adimlar"]), None)
    if ayni:
        return ayni  # aynı bölüm zaten onay bekliyor
    sayaclar = t.setdefault("oneri_sayaclari", {})
    anahtar = "%s-b" % kim
    sayaclar[anahtar] = int(sayaclar.get(anahtar) or 0) + 1
    x.update(oneri_id="%s-%d" % (anahtar, sayaclar[anahtar]), kim=kim, tarih=time.strftime("%Y-%m-%d %H:%M"))
    o["bolumler"] = lst + [x]
    taslak_yaz(ders, t)
    return x


@_tek_yazar
def bolum_kabul(ders, oneri_id, duzeltme=None):
    """Öğretmen bölüm önerisini önizledi ve (düzelttiği hâliyle) onayladı: bolumler listesine geçer. Varsayılan
    paylaşım kademesi "fakulte"dir (öğretmen onaylarken değiştirebilir). Yalnız sihirbaz sayfasından çağrılır."""
    t = taslak_oku(ders)
    lst = (t.get("oneriler") or {}).get("bolumler") or []
    x = next((y for y in lst if y.get("oneri_id") == oneri_id), None)
    if not x:
        raise ValueError("Öneri bulunamadı (yenilenmiş olabilir).")
    b = {"baslik": x.get("baslik"), "hedefler": list(x.get("hedefler") or []), "kademe": "fakulte",
         "adimlar": copy.deepcopy(x.get("adimlar") or [])}
    _bolum_alanlari(t, b, duzeltme)
    if elle_ders_json(ders) and not t.get("ders_iskeleti"):
        raise ValueError(ICE_ALMA_UYARISI)  # yoksa Paketle elle yazılmış dersi yalnız yeni bölümle değiştirirdi
    bolumler = t.setdefault("bolumler", [])
    kullanilan = {y.get("id") for y in bolumler} | {a.get("id") for y in bolumler for a in y.get("adimlar") or []}
    # Kimlik taslaktaki sayaçtan gelir ve yeniden kullanılmaz (silinen bölümün kimliği yeni bölüme verilmez: adım
    # kimlikleri hazır sesin ve öğrenci kaydının anahtarıdır).
    n = max(int(t.get("bolum_sayaci") or 0), len(bolumler)) + 1
    while "B%d" % n in kullanilan or any(str(k).startswith("B%d-" % n) for k in kullanilan):
        n += 1
    t["bolum_sayaci"] = n
    b["id"] = "B%d" % n
    for i, a in enumerate(b["adimlar"], 1):  # adım kimlikleri ders içinde benzersiz ve kalıcıdır
        a["id"] = "%s-a%d" % (b["id"], i)
    hatalar = _bolumu_denetle(t, b)
    if hatalar:
        raise ValueError("Bölüm onaylanamadı: " + " ".join(hatalar))
    b["kaynak"] = "canli"
    b["onay"] = {"tarih": time.strftime("%Y-%m-%d %H:%M")}
    bolumler.append(b)
    t["oneriler"]["bolumler"] = [y for y in lst if y.get("oneri_id") != oneri_id]
    taslak_yaz(ders, t)
    return b


@_tek_yazar
def bolum_guncelle(ders, bid, alanlar):
    """Öğretmen onaylı bir bölümü düzeltir (başlık, hedefler, kademe, okunan metin, adım silme). Düzelten öğretmen
    olduğu için onay kalır. Yalnız sihirbaz sayfasından çağrılır."""
    t = taslak_oku(ders)
    b = next((y for y in t.get("bolumler", []) if y.get("id") == bid), None)
    if not b:
        raise ValueError("Bölüm bulunamadı: %s" % bid)
    yeni = copy.deepcopy(b)
    _bolum_alanlari(t, yeni, alanlar)
    hatalar = _bolumu_denetle(t, yeni)
    if hatalar:
        raise ValueError("Bölüm kaydedilemedi: " + " ".join(hatalar))
    b.clear()
    b.update(yeni)
    taslak_yaz(ders, t)
    return b


def bolum_onayli(b):
    return bool(b.get("onay")) and bool(b.get("adimlar"))


# ---------- ders.json: taslaktan üretme ve elle yazılmış olanı bir kez içe alma ----------
def taslak_tek_kaynak_mi(t):
    """Dersin oynatıcı dosyasının (ders.json) tek kaynağı taslak mı? Onaylı bölümü varsa ya da elle yazılmış ders.json
    taslağa alındıysa evet: o andan sonra ders.json'ı her Paketle taslaktan yeniden üretir."""
    return bool(t.get("ders_iskeleti")) or any(bolum_onayli(b) for b in t.get("bolumler", []))


def _kurulu_klasor(ders):
    import ders_paketi
    return os.path.join(ders_paketi.KOK, "lessons", ortak.ozel_kimlik(ders))


def _paketle_uretti_mi(ders, rel):
    import ders_paketi
    onceki = (_json_oku(os.path.join(_kurulu_klasor(ders), ders_paketi.URETILEN_DOSYASI), {}) or {}).get("dosyalar")
    return isinstance(onceki, list) and rel in onceki


def elle_ders_json(ders):
    """Kurulu derste (lessons/ozel-<ders>) sihirbazın üretmediği, elle yazılmış ders.json'ın yolu; yoksa None."""
    yol = os.path.join(_kurulu_klasor(ders), "ders.json")
    return yol if os.path.isfile(yol) and not _paketle_uretti_mi(ders, "ders.json") else None


ICE_ALMA_UYARISI = ("Bu derste elle yazılmış bir oynatıcı dersi (ders.json) var. Canlı anlatımdan bölüm ekleyebilmek için önce "
                    "onu bir kez taslağa alın (9. adım, 'Taslağa al'); ondan sonra bölümlerin tek kaynağı taslak olur.")


@_tek_yazar
def ders_json_ice_al(ders):
    """Elle yazılmış ders.json'ı BİR KEZ taslağa alır: bölümleri bolumler listesine (onaylı, 'fakulte' kademesinde;
    öteki bölümler gibi kopya denetiminden geçer), geri kalanı (hedefler, görsel listesi, dilimler, ses bildirimi...)
    ders_iskeleti alanına (fakülte paketine kopya denetiminden geçerek girer: bkz. paket_iskeleti). Görsel dosyaları
    öğretmen tek tek onaylayana kadar hiçbir pakete girmez (bkz. ice_alinan_gorseller, gorsel_onayla). Özgün dosyanın bir kopyası taslak klasöründe saklanır. Bundan sonra ders.json'ı Paketle
    taslaktan üretir. İçe alınamayan ders (denetimden geçmeyen bölüm) hiç alınmaz."""
    t = taslak_oku(ders)
    if t.get("ders_iskeleti") or t.get("bolumler"):
        raise ValueError("Bu taslakta zaten bölüm var; elle yazılmış ders.json yalnız bir kez ve bölüm eklenmeden önce içe alınır.")
    yol = elle_ders_json(ders)
    if not yol:
        raise ValueError("Bu bilgisayara kurulu derste elle yazılmış bir ders.json yok.")
    d = depo_json.oku_kati(yol)
    bolumler = []
    for sec in (d.get("sections") if isinstance(d, dict) else None) or []:
        b = {"id": sec.get("id"), "baslik": sec.get("title"), "kademe": "fakulte",
             "adimlar": copy.deepcopy(sec.get("steps") or []), "kaynak": "ders.json"}
        if "goals" in sec:
            b["hedefler"] = list(sec.get("goals") or [])
        fazla = sorted(set(sec) - {"id", "title", "goals", "steps"})
        hatalar = _bolumu_denetle(t, b) + (["tanınmayan alan: " + ", ".join(fazla)] if fazla else [])
        if not isinstance(b["id"], str) or not b["id"]:
            hatalar.append("bölümün kimliği yok")
        if hatalar:
            raise ValueError("ders.json taslağa alınamadı; '%s' bölümü denetimden geçmedi: %s Dosyaya dokunulmadı."
                             % (sec.get("id"), " ".join(hatalar)))
        b["onay"] = {"tarih": time.strftime("%Y-%m-%d %H:%M"), "kaynak": "ders.json"}
        bolumler.append(b)
    if not bolumler:
        raise ValueError("ders.json'da bölüm yok.")
    os.makedirs(dosya_klasoru(ders), exist_ok=True)
    shutil.copy2(yol, os.path.join(dosya_klasoru(ders), "ice-alinan-ders.json"))
    t["bolumler"] = bolumler
    t["ders_iskeleti"] = {k: v for k, v in d.items() if k != "sections"}
    _bolum_bildirimlerini_yenile(t)  # taslağa alınan görseller onay bekler: onları gösteren bölüm yalnız bu bilgisayarda
    taslak_yaz(ders, t)
    return t


def _bolum_bildirimlerini_yenile(t):
    """Bölümlerde saklanan bildirimleri (yerel, yalniz_fakulte, uyarılar) bugünkü taslağa göre yeniler: bölümün paket
    kısıtı bölümün dışındaki bir şeye (ör. taslağa alınan görselin onayı) bağlı olabilir."""
    for b in t.get("bolumler", []):
        _bolumu_denetle(t, b)


# ---------- Taslağa alınan dersin görselleri ve üst bilgisi (son denetim K1, 29 Kasım 2026) ----------
# Elle yazılmış dersten taslağa alınan görsel DOSYALARI (ör. assets/fig2.jpg) kopya denetiminden geçemez: makaleden
# kesilmiş bir şekil olabilir. Öğretmen her birini sihirbazda (9. adım) tek tek onaylayana kadar hiçbir pakete girmez
# ("onayınızı bekliyor"; Claude'un eklediği not ve serbest çizimle aynı düzen). Onaylanan görsel yalnız fakülte paketine
# girer (iskeletin kuralı). Makaleden kesildiği bilinen görsel (tanımında makaleden var, Paketle'nin makaleden çizdiği
# dosya ya da taslaktaki bir makale şeklinin kimliği/yolu) onaylanamaz: her zaman yalnız bu bilgisayarda kalır.
# Onay dosyanın özetine bağlıdır: dosya değişirse onay düşer. Onayı yalnız öğretmen verir (sunucu: gorsel_onayla).
_OZET_ONBELLEK = {}  # dosya yolu -> (değişme zamanı, boyut, sha256)


def _dosya_ozeti(yol):
    try:
        st = os.stat(yol)
    except OSError:
        return None
    o = _OZET_ONBELLEK.get(yol)
    if not o or o[:2] != (st.st_mtime_ns, st.st_size):
        if len(_OZET_ONBELLEK) > 400:
            _OZET_ONBELLEK.clear()
        h = hashlib.sha256()
        with open(yol, "rb") as f:
            for parca in iter(lambda: f.read(1 << 20), b""):
                h.update(parca)
        _OZET_ONBELLEK[yol] = o = (st.st_mtime_ns, st.st_size, h.hexdigest())
    return o[2]


def _guvenli_goreli(src):
    if not isinstance(src, str) or not src.strip() or re.match(r"[a-z][a-z0-9+.-]*:", src, re.I):
        return None
    rel = os.path.normpath(src).replace(os.sep, "/")
    return None if rel.startswith("..") or os.path.isabs(rel) else rel


def ice_alinan_gorseller(t):
    """Taslağa alınan dersin görsel listesindeki, bu bilgisayarda dosyası olan görseller:
    [{"id", "src", "durum": "bekliyor" | "onayli" | "makaleden", "tarih"?}]. "makaleden": makaleden kesildiği bilinen
    görsel (onaylanamaz, hiçbir pakete girmez)."""
    isk = (t.get("ders_iskeleti") or {}).get("assets") or {}
    if not isinstance(isk, dict) or not isk:
        return []
    import ders_paketi
    kurulu = _kurulu_klasor(t["ders"])
    sekiller = {g.get("id") for g in t.get("gorseller", []) if g.get("id")}
    makaleden = ders_paketi.makaleden_gorseller(kurulu) | {"gorseller/%s.png" % x for x in sekiller}
    onaylar = t.get("gorsel_onaylari") or {}
    out = []
    for k, v in isk.items():
        rel = _guvenli_goreli(v.get("src")) if isinstance(v, dict) else None
        if not rel or not os.path.isfile(os.path.join(kurulu, rel)):
            continue
        x = {"id": k, "src": rel}
        o = onaylar.get(k) if isinstance(onaylar.get(k), dict) else None
        if v.get("makaleden") or k in sekiller or rel in makaleden:
            x["durum"] = "makaleden"
        elif o and o.get("src") == rel and o.get("ozet") == _dosya_ozeti(os.path.join(kurulu, rel)):
            x.update(durum="onayli", tarih=o.get("tarih"))
        else:
            x["durum"] = "bekliyor"
        out.append(x)
    return out


def _pakete_girmeyen_tanimlar(t):
    """Taslağa alınan dersin, tanımı da pakete girmeyen görselleri: onay bekleyenler ve makaleden kesildiği bilinen ama
    tanımında makaleden bayrağı olmayanlar (öğrenci onları kendi PDF'inden çizemez). Taslaktaki bir makale şekliyle aynı
    kimliği taşıyan görselin yerine sihirbazın tanımı girer (bkz. ders_gorselleri); o sayılmaz."""
    isk = (t.get("ders_iskeleti") or {}).get("assets") or {}
    sekiller = {g.get("id") for g in _paket_gorselleri(t)}
    return {g["id"] for g in ice_alinan_gorseller(t)
            if g["durum"] == "bekliyor" or (g["durum"] == "makaleden" and g["id"] not in sekiller
                                            and not (isk.get(g["id"]) or {}).get("makaleden"))}


@_tek_yazar
def gorsel_onayla(ders, gid):
    """Öğretmen taslağa alınan bir görseli sihirbazda gördü ve paylaşılabilir olduğunu onayladı: görsel fakülte
    paketine girer. Makaleden kesildiği bilinen görsel onaylanamaz. Yalnız sihirbaz sayfasından çağrılır."""
    t = taslak_oku(ders)
    g = next((x for x in ice_alinan_gorseller(t) if x["id"] == gid), None)
    if not g:
        raise ValueError("Taslağa alınan görsel bulunamadı: %s" % gid)
    if g["durum"] == "makaleden":
        raise ValueError("Bu görsel makaleden kesilmiş; onaylanamaz, yalnız bu bilgisayarda kalır.")
    t.setdefault("gorsel_onaylari", {})[gid] = {
        "src": g["src"], "ozet": _dosya_ozeti(os.path.join(_kurulu_klasor(ders), g["src"])),
        "tarih": time.strftime("%Y-%m-%d %H:%M")}
    _bolum_bildirimlerini_yenile(t)  # görseli gösteren bölümün "yalnız bu bilgisayarda" bildirimi kalkar
    return taslak_yaz(ders, t)


# Taslağa alınan dersin üst bilgisi (ders_iskeleti: künye, hedefler, yanılgılar, dilimler, görsel tanımları...) yalnız
# fakülte paketine girer ve "Yalnız fakülte" içerik gibi kopya denetiminden geçer: makale metninden, "Hiç paylaşılmaz"
# ya da onay bekleyen nottan alıntı taşıyan yazı fakülte paketinde YER_TUTUCU olur (üst bilgi çıkarılmaz: bölümler
# hedeflere ve görsellere kimlikleriyle bağlıdır). Bu bilgisayardaki derste yazı olduğu gibi durur.
_ISKELET_YAPI = frozenset(("id", "schemaVersion", "language", "distribution", "src", "manifest", "index", "goal", "bloom",
                           "sections", "makaleden", "level", "estimatedMinutes", "type", "kind"))


def _iskelet_yazilari(x, yol=""):
    """Üst bilginin okunan yazıları: [(yol, yazı)] (ör. ("goals[0].subgoals[1].text", "...")). Kimlik, dosya yolu, dil,
    Bloom düzeyi gibi yapı alanları alınmaz."""
    out = []
    if isinstance(x, dict):
        for k, v in x.items():
            if k in _ISKELET_YAPI or (not yol and k == "sections"):
                continue
            out += _iskelet_yazilari(v, "%s.%s" % (yol, k) if yol else str(k))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            out += _iskelet_yazilari(v, "%s[%d]" % (yol, i))
    elif isinstance(x, str) and x.strip():
        out.append((yol, x))
    return out


def _iskelet_yapi_yazilari(x, yol="", yapi=False):
    """Üst bilginin yapı alanlarındaki yazılar (kimlik, düzey, dosya yolu...): [(yol, yazı)]. Öğrenciye okunmazlar ama
    ders.json'a aynen girerler: her biri tek başına aranır (bölümlerdeki yapı alanları gibi)."""
    out = []
    if isinstance(x, dict):
        for k, v in x.items():
            if not yol and k == "sections":
                continue
            out += _iskelet_yapi_yazilari(v, "%s.%s" % (yol, k) if yol else str(k), yapi or k in _ISKELET_YAPI)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            out += _iskelet_yapi_yazilari(v, "%s[%d]" % (yol, i), yapi)
    elif yapi and isinstance(x, str) and x.strip():
        out.append((yol, x))
    return out


def _iskelet_sorunlari(t):
    """Üst bilginin alıntı taşıyan yazıları: {yol: [(tür, cümle)]}. Her yazı tek başına; ayrıca bütün yazılar okuma
    sırasıyla birleşince aynen alıntı çıkıyorsa (alıntı alanlara bölünmüş) bütün yazılar."""
    isk = t.get("ders_iskeleti")
    if not isinstance(isk, dict):
        return {}
    yazilar = _iskelet_yazilari(isk)
    out = {}
    for yol, s in yazilar:
        # Künye alanlarında (source) yayın izi aranmaz: DOI, dergi ve yayınevi adı orada olağandır.
        m = {"izsiz": "" if yol.startswith("source") else s, "tam": s, "adimlar": [s], "yapi": []}
        b = icerik_sorunlari(t, m, "fakulte", "Üst bilgi (%s)" % yol, kademesiz=True)
        if b:
            out[yol] = b
    if not out and len(yazilar) > 1:
        tam = " \n".join(s for _, s in yazilar)
        b = icerik_sorunlari(t, {"izsiz": "", "tam": tam, "adimlar": [], "yapi": []}, "fakulte", "Üst bilgi", kademesiz=True)
        if b:
            out = {yol: b for yol, _ in yazilar}
    for yol, s in _iskelet_yapi_yazilari(isk):
        b = icerik_sorunlari(t, {"izsiz": "", "tam": "", "adimlar": [], "yapi": [s]}, "fakulte", "Üst bilgi (%s)" % yol,
                             kademesiz=True)
        if b:
            out[yol] = b
    return out


def _iskelete_yer_tutucu(x, sorunlu, yol=""):
    """Üst bilginin (ya da bir parçasının) kopyası; sorunlu yollardaki yazıların yerinde YER_TUTUCU."""
    if isinstance(x, dict):
        return {k: (v if not yol and k == "sections" else _iskelete_yer_tutucu(v, sorunlu, "%s.%s" % (yol, k) if yol else str(k)))
                for k, v in x.items()}
    if isinstance(x, list):
        return [_iskelete_yer_tutucu(v, sorunlu, "%s[%d]" % (yol, i)) for i, v in enumerate(x)]
    return YER_TUTUCU if isinstance(x, str) and yol in sorunlu else copy.deepcopy(x)


def paket_iskeleti(t, kademeler):
    """Taslağa alınan dersin üst bilgisinin bu kademelerden kurulan pakete giren hâli. Açık pakete hiç girmez (None);
    fakülte paketinde alıntı taşıyan yazılar YER_TUTUCU olur; bu bilgisayardaki derste aynen durur."""
    isk = t.get("ders_iskeleti")
    if not isinstance(isk, dict) or not isk:
        return None
    if "paylasilmaz" in kademeler:
        return copy.deepcopy(isk)
    if "fakulte" not in kademeler:
        return None
    sorunlu = _iskelet_sorunlari(t)
    return _iskelete_yer_tutucu(isk, sorunlu) if sorunlu else copy.deepcopy(isk)


def _gorsel_tanimi(g):
    """Taslaktaki makale şeklinin ders.json'daki karşılığı (canlı tahtanın egitmen.json'dan kurduğu tanımın aynısı)."""
    return {"src": "gorseller/%s.png" % g["id"],
            "caption": (g["baslik"] + ". " if g.get("baslik") else "") + (g.get("aciklama") or ""),
            "alt": g.get("aciklama") or g["id"], "makaleden": g["makaleden"]}


def ders_gorselleri(t, kademeler):
    """Üretilen ders.json'ın görsel listesi. Makale şekillerinin yalnız yeri girer (dosyası pakete girmez). İçe alınmış
    dersin görsel listesi (elle yazılmış tanımlar: alt yazı, açıklama, emeği geçen...) açık pakete girmez; açık pakete
    yalnız sihirbazda tanımlı makale şekilleri girer. Fakülte paketine yalnız tanımı pakete girebilen görseller girer
    (onay bekleyen ve bayraksız makaleden görsel girmez: bkz. _pakete_girmeyen_tanimlar); alıntı taşıyan yazıları yer
    tutucu olur (bkz. paket_iskeleti). Bu bilgisayardaki derste hepsi aynen durur."""
    isk = paket_iskeleti(t, kademeler) or {}
    yerel_mi = "paylasilmaz" in kademeler
    girmeyen = set() if yerel_mi else _pakete_girmeyen_tanimlar(t)
    sekiller = {g["id"] for g in _paket_gorselleri(t)}
    out = {}
    for k, v in (isk.get("assets") or {}).items():
        if not isinstance(v, dict) or k in girmeyen:
            continue  # onay bekleyen görselin tanımı da pakete girmez (gösteren bölüm yalnız bu bilgisayarda kalır)
        if k in sekiller and not v.get("makaleden") and not yerel_mi:
            continue  # makale şekliyle aynı kimlik, bayraksız: pakete sihirbazın (makaleden) tanımı girer
        out[k] = v
    for g in _paket_gorselleri(t):
        # içe alınmış derste aynı kimlik varsa onun tanımı kalır; alıntı taşıyan başlık ve açıklama: bkz. paket_gorseli
        out.setdefault(g["id"], _gorsel_tanimi(paket_gorseli(t, g, kademeler)))
    return out


def ders_json_uret(t, kademeler, ders_adi):
    """Onaylı bölümlerden ders.json (schema/ders.schema.json). Bu kademelerde onaylı bölüm yoksa None: ders.json
    yazılmaz. İçe alınmış ders varsa iskeleti (hedefler, dilimler, ses bildirimi...) fakülte paketinde ve bu
    bilgisayardaki derste aynen korunur. AÇIK pakete iskelet hiç girmez (elle yazılmış ders.json'dan gelen künye,
    hedef, yanılgı, yazar, dilim, ses bildirimi... yalnız fakülte paketine girer): açık paketin
    ders.json'ı yalnız sihirbazın kendi alanlarından (başlık, düzey, süre, hedefler) ve kademesi "Herkese açık" olan
    onaylı bölümlerden kurulur."""
    bolumler = [b for b in t.get("bolumler", []) if bolum_onayli(b) and paket_kademesi(t, b) in kademeler]
    if not bolumler:
        return None
    acik_mi = kademeler == ("acik",)
    d = paket_iskeleti(t, kademeler) or {}  # açık pakete iskelet girmez; fakültede alıntılı yazılar yer tutucu
    if not d:
        notlu = any(not_girer(n, kademeler) for n in t.get("notlar", []))
        d = {"schemaVersion": 1, "title": t.get("baslik") or ders_adi, "language": "tr-TR",
             "source": {"label": "Ders notu" if notlu else "Makale"},
             "goals": [{"id": "G", "title": t.get("baslik") or ders_adi,
                        "subgoals": [{k: v for k, v in (("id", h.get("id")), ("text", h.get("baslik") or ""),
                                                        ("bloom", h.get("bloom"))) if v is not None}
                                     for h in (paket_hedefi(t, x, kademeler) for x in t.get("hedefler", []))]}]}
        if t.get("duzey"):
            d["level"] = t["duzey"]
        if isinstance(t.get("sure_dk"), int):
            d["estimatedMinutes"] = t["sure_dk"]
        d["distribution"] = "open" if acik_mi else "faculty"
    d["id"] = ders_adi
    gorseller = ders_gorselleri(t, kademeler)
    if gorseller:
        d["assets"] = gorseller
    else:
        d.pop("assets", None)
    d["sections"] = []
    for b in bolumler:
        sec = {"id": b["id"], "title": b.get("baslik") or b["id"]}
        if b.get("hedefler") is not None and (b.get("hedefler") or b.get("kaynak") == "ders.json"):
            sec["goals"] = list(b["hedefler"])
        sec["steps"] = [{k: copy.deepcopy(a[k]) for k in ADIM_ALANLARI if k in a} for a in b.get("adimlar") or []]
        d["sections"].append(sec)
    if d.get("sessions"):  # dilimler yalnız pakete giren bölümleri gösterir
        var = {sec["id"] for sec in d["sections"]}
        d["sessions"] = [dict(g, sections=[x for x in g.get("sections") or [] if x in var]) for g in d["sessions"]
                         if isinstance(g, dict) and any(x in var for x in g.get("sections") or [])]
        if not d["sessions"]:
            d.pop("sessions")
    return komut_denetle.surum_damgala(d)  # kutu, ekle, plan... kullanan ders gereken_surum taşır


def _ders_js_yaz(klasor, ders_):
    """Dosyadan doğrudan açma için ders.js (tools/paketle.mjs'nin ürettiğinin aynısı). Her zaman o klasördeki
    ders.json'dan üretilir; eski bir ders.js kopyalanmaz."""
    with open(os.path.join(klasor, "ders.js"), "w", encoding="utf-8") as f:
        f.write("/* Otomatik üretildi: tools/paketle.mjs. Düzenlemeyin; ders.json'u düzenleyin. */\n"
                "AT.registerLesson(%s);\n" % json.dumps(ders_, ensure_ascii=False, separators=(",", ":")))


# ---------- Üretilmiş içeriğin denetimi (kaydedilmiş anlatım bölümü, serbest çizim) ----------
# Hangi kademedeki içerik nereye gider: açık her pakete, fakülte yalnız fakülte paketine, "Hiç paylaşılmaz" yalnız bu
# bilgisayardaki derse. Onay bekleyen not hiçbir yere gitmez.
_ERISIM = {"acik": {"acik", "fakulte", "yerel"}, "fakulte": {"fakulte", "yerel"}, "paylasilmaz": {"yerel"}}
_DIZILER = {}  # dosya yolu -> (değişme zamanı, boyut, sözcük dizileri): denetle sık çağrılır, kaynaklar bir kez okunur


def _not_erisimi(n):
    return set() if n.get("onay_bekliyor") else _ERISIM.get(n.get("kademe"), set())


def _dosya_dizileri(yol, metin_al):
    """Dosyanın metninin sözcük dizileri: (uzun diziler: aynen alıntı için, kısa diziler: parçalı alıntı için)."""
    try:
        st = os.stat(yol)
    except OSError:
        return set(), set()
    onbellek = _DIZILER.get(yol)
    if not onbellek or onbellek[:2] != (st.st_mtime_ns, st.st_size):
        if len(_DIZILER) > 400:
            _DIZILER.clear()
        metin = metin_al(yol)
        _DIZILER[yol] = onbellek = (st.st_mtime_ns, st.st_size, (
            anlatim_kaydi.dizi_kumesi(metin), anlatim_kaydi.dizi_kumesi(metin, anlatim_kaydi.PARCA_SOZCUK)))
    return onbellek[2]


def _metin_dosyasi(yol):
    with open(yol, encoding="utf-8", errors="replace") as f:
        return f.read()


def _kunye_dizileri(t):
    """Taslaktaki makalelerin künyesinin (kısa ad, başlık, atıf) sözcük dizileri (uzun, kısa). Künye pakette zaten
    vardır (kaynaklar.json); makalenin 1. sayfasında da geçtiği için makale metniyle karşılaştırmada sayılmaz."""
    uzun, kisa = set(), set()
    for k in t.get("kaynaklar", []):
        for a in ("kisa", "baslik", "atif"):
            uzun |= anlatim_kaydi.dizi_kumesi(k.get(a))
            kisa |= anlatim_kaydi.dizi_kumesi(k.get(a), anlatim_kaydi.PARCA_SOZCUK)
    return uzun, kisa


def _alinti(m, diziler, haric=(None, None)):
    """m (anlatim_kaydi.denetim_metinleri) bu kaynaktan alıntı taşıyor mu? Döner: ("aynen", parça) | ("parcali", parça,
    sözcük sayısı) | None. Aynen: okunan metnin bütününde (şekillere, maddelere bölünmüş yazılar okuma sırasıyla
    birleşince) ya da tek bir yapı alanında KOPYA_SOZCUK sözcük art arda aynı. Parçalı: bir adımda, en az PARCA_SOZCUK
    sözcüklük aynı parçaların toplamı PARCA_TOPLAM sözcüğe ulaşıyor (sırası karıştırılmış ya da araya yazı girmiş alıntı)."""
    uzun, kisa = diziler
    for metin in [m["tam"]] + list(m["yapi"]):
        parca = anlatim_kaydi.ortak_parca(metin, uzun, haric=haric[0])
        if parca:
            return ("aynen", parca)
    for metin in m["adimlar"]:
        toplam, parca = anlatim_kaydi.parcali_ortusme(metin, kisa, haric=haric[1])
        if toplam >= anlatim_kaydi.PARCA_TOPLAM:
            return ("parcali", parca, toplam)
    return None


def _alinti_sozu(a):
    return "uzun bir parçayı aynen içeriyor (\"%s…\")" % a[1] if a[0] == "aynen" else \
        "parçalara bölünmüş bir alıntı taşıyor (aynı adımda toplam %d sözcük; ör. \"%s…\")" % (a[2], a[1])


def icerik_sorunlari(t, m, kademe, ne, kademesiz=False):
    """Öğretmenin onayladığı üretilmiş içerik (ne: "Bölüm B1" gibi adı) telifli ya da paylaşılmayan metin taşıyor mu?
    Döner: [(tür, cümle)]; tür "makale", "not" ya da "fakulte". İçerik, alıntı yaptığı kaynakların EN KAPALISININ
    kademesini alır (bkz. _kisit): "makale" ya da "not" varsa YALNIZ BU BİLGİSAYARDA kalır (öğretmen kendi dersinde
    kullanır, hiçbir pakete girmez); yalnız "fakulte" varsa (tek alıntı "Yalnız fakülte" bir nottan, içerik ise açık
    pakete de gidecekti) fakülte paketine girer, açık pakete girmez. Bütün kaynaklara bakılır; ilk bulunanda durulmaz.
    m: anlatim_kaydi.denetim_metinleri(...) (düz yazı da verilebilir). kademesiz: içeriğin paylaşım kademesi seçimi yok
    (önemli nokta, dikkat edilecek, yanılgı, çizim...); "neden" cümlesi kademe değiştirmeyi önermez.
    (1) Metin yayımlanmış bir makaleye benziyor mu (not eklerkenki yayın izi denetimi)? Kaynak etiketleri (📄 düğmesi)
    buna girmez: künye, DOI ve yayınevi adı etikette olağandır.
    (2) Kendisinden daha kapalı bir nottan (ör. "Hiç paylaşılmaz" ya da onay bekleyen) alıntı taşıyor mu?
    (3) Bu bilgisayardaki makale metinlerinden alıntı taşıyor mu? Makalenin künyesi (başlığı) sayılmaz.
    Alıntı: bkz. _alinti (aynen ya da parçalara bölünmüş). (2) ve (3)'e öğrenciye görünen her yazı girer: kaynak
    etiketleri de. "Hiç paylaşılmaz" içerik zaten bu bilgisayardan çıkmadığı için denetlenmez."""
    if isinstance(m, str):
        m = {"izsiz": m, "tam": m, "adimlar": [m], "yapi": []}
    erisim = _ERISIM.get(kademe, _ERISIM["acik"])
    if erisim == {"yerel"} or not (m["tam"].strip() or m["yapi"]):
        return []
    out = []
    izler = yayin_izi([{"baslik": "", "metin": m["izsiz"]}], ilk=10 ** 9)
    if len(izler) >= 2:
        out.append(("makale", "%s yayımlanmış bir makalenin metnine benziyor (%s)." % (ne, ", ".join(izler))))
    for n in t.get("notlar", []):
        eksik = erisim - _not_erisimi(n)
        if not eksik:
            continue  # not, bu içeriğin gittiği her yere zaten gidiyor
        yol = os.path.join(dosya_klasoru(t["ders"]), "notlar", n["id"], "bolumler.json")
        a = _alinti(m, _dosya_dizileri(yol, lambda y: " \n".join(
            "%s\n%s" % (b.get("baslik", ""), b.get("metin", "")) for b in (_json_oku(y, []) or []))))
        if a:
            neden = "onayınızı bekleyen" if n.get("onay_bekliyor") else "'%s' kademesindeki" % KADEME_ADI.get(n.get("kademe"), "?")
            # Not yalnız açık pakete girmiyorsa ("Yalnız fakülte" not, açık içerik) içerik fakülte paketine girer.
            tur = "fakulte" if eksik == {"acik"} else "not"
            if not kademesiz:
                son = ("O not bu pakete girmediği için metni de girmez; pakete girmesini isterseniz metni kendi sözlerinizle "
                       "yazın ya da paylaşım kademesini notunkiyle aynı yapın.")
            elif tur == "fakulte":
                son = ("O not herkese açık pakete girmediği için metni de girmez; herkese açık pakete girmesini isterseniz "
                       "metni kendi cümlelerinizle yazın.")
            else:
                son = "O not hiçbir pakete girmediği için metni de girmez; pakete girmesini isterseniz metni kendi cümlelerinizle yazın."
            out.append((tur, "%s, %s \"%s\" notundan %s. %s" % (ne, neden, n.get("ad"), _alinti_sozu(a), son)))
    import ders_paketi
    kunye = _kunye_dizileri(t)
    for yol in sorted(glob.glob(os.path.join(glob.escape(os.path.join(ders_paketi.KOK, "lessons", ortak.ozel_kimlik(t["ders"]),
                                                                      "makale-metin")), "*", "sayfa-*.txt"))):
        a = _alinti(m, _dosya_dizileri(yol, _metin_dosyasi), kunye)
        if a:
            out.append(("makale", "%s, makalenin metninden (%s) %s. Makale metni pakete girmez; pakete girmesini isterseniz "
                                  "metni kendi sözlerinizle yazın." % (ne, os.path.basename(os.path.dirname(yol)), _alinti_sozu(a))))
            break
    return out


# ---------- Yalnız bu bilgisayarda kalan içerik (Kemal, 29 Kasım 2026) ----------
# Makaleye yasal erişimi olan öğretmen, makalenin metnini ve şekillerini KENDİ bilgisayarındaki dersinde serbestçe
# kullanır. Öğrenciye giden pakette telifli hiçbir şey olmaz; yalnız "hazırlık" olur (künye, DOI, sayfa bağlantısı, şekil
# kesme tarifi). Bu yüzden alıntı taşıyan bölüm ya da çizim onaylanabilir ve bu bilgisayara kurulan derste durur; ama
# hiçbir pakete (açık, fakülte) girmez. Kısa künye (sınırın içindeki kaynak etiketi) her yere girer.
YEREL_SONU = "yalnız sizin bilgisayarınızda kullanılır, paketlere girmez"


def _yerel_notu(ne, turler, uzun_etiket=0):
    """Öğretmene gösterilen bildirim. ne: "bölümde" ya da "çizimde"."""
    kaynak = " ve ".join(x for x, var in (("makaleden", "makale" in turler), ("paylaşılmayan nottan", "not" in turler)) if var)
    if kaynak:
        return "Bu %s %s alıntı var; %s." % (ne, kaynak, YEREL_SONU)
    return ("Bu %s kaynak etiketi çok uzun (%d karakter; en çok %d); %s. Etikete yalnız kısa künye yazılır "
            "(ör. 'Su ve ark. 2010, s. 8')." % (ne, uzun_etiket, anlatim_kaydi.EN_UZUN_KAYNAK, YEREL_SONU))


# "Yalnız fakülte" nottan alıntı (Kemal, 29 Kasım 2026): öğretmenin kendi notu, seçtiği kademeyi taşır. Tek alıntısı
# böyle bir nottan olan içerik fakülte paketine girer, açık pakete girmez. Makale metni, "Hiç paylaşılmaz" not, onay
# bekleyen not ya da yayın izi de varsa en kapalısı geçerlidir: içerik yalnız bu bilgisayarda kalır.
FAKULTE_NOTU = "Bu öge 'Yalnız fakülte' notunuzdan alıntı; herkese açık pakete girmez."


def _bekleyen_gorsel_notu(ne, bekleyen):
    return ("Bu %s onayınızı bekleyen bir görsel var (%s); görseli 9. adımda onaylayana kadar %s."
            % (ne, ", ".join(bekleyen), YEREL_SONU))


def _kisit(ne, bulunan, uzun_etiket=0, ek_nedenler=(), bekleyen=()):
    """icerik_sorunlari'nın bulduklarından içeriğin paket kısıtı: None (kısıt yok) ya da
    {"paket": "yerel" | "fakulte", "not": bildirim, "nedenler": [...]}. "yerel": yalnız bu bilgisayardaki derse girer;
    "fakulte": fakülte paketine (ve bu bilgisayara) girer, açık pakete girmez. ne: bildirimdeki yer ("bölümde").
    bekleyen: içeriğin gösterdiği, pakete girmeyen (onay bekleyen) taslağa alınmış görseller: içerik yalnız bu
    bilgisayarda kalır."""
    if not bulunan and not uzun_etiket and not bekleyen:
        return None
    turler = {x for x, _ in bulunan}
    nedenler = [c for _, c in bulunan] + list(ek_nedenler)
    if turler == {"fakulte"} and not uzun_etiket and not bekleyen:
        return {"paket": "fakulte", "not": FAKULTE_NOTU, "nedenler": nedenler}
    notlar = [_yerel_notu(ne, turler, uzun_etiket)] if bulunan or uzun_etiket else []
    if bekleyen:
        notlar.append(_bekleyen_gorsel_notu(ne, bekleyen))
    return {"paket": "yerel", "not": " ".join(notlar), "nedenler": nedenler}


def kisit_girer(kisit, kademeler):
    """Bu kısıtı taşıyan içerik, bu kademelerden kurulan pakete (ya da bu bilgisayardaki derse) girer mi?"""
    if not kisit or "paylasilmaz" in kademeler:  # bu bilgisayara kurulan ders: her şey girer
        return True
    return kisit["paket"] == "fakulte" and "fakulte" in kademeler


def _yerel(kisit):
    return kisit if kisit and kisit["paket"] == "yerel" else None


def bolum_kisiti(t, b):
    """Bölümün paket kısıtı (bkz. _kisit). Kademesi zaten "Hiç paylaşılmaz" olan bölüm için None (o zaten hiçbir
    pakete girmez)."""
    kademe = b.get("kademe", "fakulte")
    if kademe == "paylasilmaz":
        return None
    ad = "Bölüm %s (%s)" % (b.get("id") or "önerisi", b.get("baslik"))
    m = anlatim_kaydi.denetim_metinleri(b.get("adimlar"), b.get("baslik"))
    # Bölümün kimliği ve hedef listesi de ders.json'a aynen girer (taslağa alınan dersten gelebilir): tek tek aranır.
    m["yapi"] += [str(x) for x in [b.get("id")] + list(b.get("hedefler") or []) if isinstance(x, str) and x.strip()]
    bulunan = icerik_sorunlari(t, m, kademe, ad)
    uzun = anlatim_kaydi.uzun_kaynak_etiketi(b.get("adimlar"))
    girmeyen = _pakete_girmeyen_tanimlar(t)
    bekleyen = [g for g in anlatim_kaydi.gorsel_kimlikleri(b.get("adimlar")) if g in girmeyen] if girmeyen else []
    return _kisit("bölümde", bulunan, uzun,
                  ["%s: kaynak etiketi %d karakter (en çok %d)." % (ad, uzun, anlatim_kaydi.EN_UZUN_KAYNAK)] if uzun else (),
                  bekleyen=bekleyen)


def bolum_yereli(t, b):
    """Bölüm yalnız bu bilgisayarda mı kalacak? Kalacaksa {"paket": "yerel", "not": bildirim, "nedenler": [...]},
    değilse None ("Yalnız fakülte" nottan alıntı taşıyan açık bölüm yerel değildir: bkz. bolum_kisiti)."""
    return _yerel(bolum_kisiti(t, b))


def cizim_kisiti(t, c):
    """Onaylı serbest ya da kavramsal çizimin paket kısıtı (bkz. _kisit). Çizimin kademesi yoktur: her pakete girdiği
    için "Herkese açık" gibi denetlenir."""
    bulunan = icerik_sorunlari(t, anlatim_kaydi.denetim_metinleri([{"board": [c.get("komut")]}], c.get("baslik"), c.get("tarif")),
                               "acik", "Çizim %s" % c.get("id"), kademesiz=True)
    return _kisit("çizimde", bulunan)


def cizim_yereli(t, c):
    """Onaylı serbest ya da kavramsal çizim yalnız bu bilgisayarda mı kalacak? (bkz. bolum_yereli)"""
    return _yerel(cizim_kisiti(t, c))


# Öğretmenin yazdığı (ya da Claude'un önerip öğretmenin kabul ettiği) liste ögeleri de aynı denetimden geçer (inceleme
# k5; Kemal, 29 Kasım: "Aynı kural uygulansın"). liste adı -> (adı, bildirimdeki yeri). Önemli nokta, dikkat edilecek ve
# yanılgının kademesi yoktur: her pakete girdikleri için "Herkese açık" gibi denetlenirler (çizimler gibi). Sorunun
# kendi kademesi vardır.
OGE_LISTELERI = {"onemli": ("Önemli nokta", "önemli noktada"), "dikkat": ("Dikkat edilecek", "dikkat edilecek notta"),
                 "yanilgilar": ("Yanılgı", "yanılgıda"), "sorular": ("Soru", "soruda"), "cizimler": ("Çizim", "çizimde"),
                 "hedefler": ("Hedef", "hedef metninde"), "gorseller": ("Makale şekli", "şekil yazısında")}
# Yalnız belirli alanları denetlenen ögeler (ötekilerde "metin"; soruda pakete giden her alan).
_OGE_ALANLARI = {"cizimler": ("baslik", "tarif"), "hedefler": ("baslik", "ogretmenKontrolu"), "gorseller": ("baslik", "aciklama")}
# Paketten ÇIKARILAMAYAN ögeler: hedefe bölümler, sorular, vakalar kimliğiyle bağlıdır; makale şeklini bölümler kimliğiyle
# gösterir. Bunlar pakette kalır (kimlik, Bloom düzeyi, şeklin yeri...); yalnız alıntı taşıyan YAZILARI, giremediği
# pakette YER_TUTUCU ile değişir. Bu bilgisayardaki derste yazı olduğu gibi durur.
YER_TUTUCU = "(metin öğretmenin bilgisayarında)"
_YERINDE_KALAN = {
    "hedefler": "Hedef pakette kalır (bölümler ve sorular ona bağlıdır); giremediği pakette metninin yerinde \"%s\" yazar." % YER_TUTUCU,
    "gorseller": "Şeklin yeri (makale, sayfa, bölge) pakette kalır; giremediği pakette başlığının ve açıklamasının yerinde "
                 "\"%s\" yazar." % YER_TUTUCU}
_ISKELET_YERINDE = ("Üst bilgi fakülte paketinde kalır (bölümler ona bağlıdır); fakülte paketinde bu yazının yerinde \"%s\" "
                    "yazar." % YER_TUTUCU)
_OGE_YAPI = ("id", "oneri_id", "kademe", "kim", "hedef", "bloom", "tur", "sablon", "varyant", "bitis", "onay", "uyarilar")


def _oge_metinleri(liste, x):
    """Ögenin pakete giren yazıları (denetim_metinleri biçiminde). Soruda pakete giden her alan okunur: metin,
    seçenekler, örnek cevap, rubrik, gerekçe ve ileride eklenecek her alan (yalnız kimlik ve seçim alanları dışarıda)."""
    if liste in _OGE_ALANLARI:
        x = {k: x.get(k) for k in _OGE_ALANLARI[liste] if isinstance(x.get(k), str)}
    elif liste != "sorular":
        x = {"metin": x.get("metin")}
    okunan = {k: v for k, v in x.items() if k not in _OGE_YAPI}
    tam = " \n".join(s for s in anlatim_kaydi.okunan_yazilar(okunan) if s.strip())
    # Kimlik ve seçim alanları okunan metne katılmaz ama dosyada durur: her biri tek başına aranır.
    yapi = anlatim_kaydi.yapi_yazilari(okunan) + [s for k in _OGE_YAPI if k in x for s in anlatim_kaydi.okunan_yazilar({"x": x[k]})]
    return {"izsiz": tam, "tam": tam, "adimlar": [tam], "yapi": yapi}


def oge_kisiti(t, liste, x):
    """Önemli nokta, dikkat edilecek, yanılgı, soru ya da şablon çiziminin (başlığı ve tarifi) paket kısıtı (bkz.
    _kisit; bölümlerle aynı denetim, aynı kural). Alıntı taşıyan öge bu bilgisayardaki derste durur; alıntı yaptığı
    kaynakların en kapalısının kademesini alır: makale metni ya da paylaşılmayan not varsa hiçbir pakete girmez, tek
    alıntısı "Yalnız fakülte" bir nottansa fakülte paketine girer, açık pakete girmez."""
    if liste not in OGE_LISTELERI or not isinstance(x, dict):
        return None
    ad, yer = OGE_LISTELERI[liste]
    kademeli = liste == "sorular"  # yalnız sorunun paylaşım kademesi seçimi var
    kademe = x.get("kademe", "fakulte") if kademeli else "acik"
    return _kisit(yer, icerik_sorunlari(t, _oge_metinleri(liste, x), kademe, "%s %s" % (ad, x.get("id") or ""),
                                        kademesiz=not kademeli),
                  ek_nedenler=[_YERINDE_KALAN[liste]] if liste in _YERINDE_KALAN else ())


def aciklama_kisiti(t):
    """Dersin "Öğrenciye kısa açıklama"sının paket kısıtı (bkz. _kisit). Kademesi yoktur; giremediği pakete yazılmaz."""
    metin = t.get("aciklama_ogrenci")
    if not isinstance(metin, str) or not metin.strip():
        return None
    return _kisit("açıklamada", icerik_sorunlari(t, metin, "acik", "Öğrenciye açıklama", kademesiz=True))


def vaka_kisiti(t, v):
    """Vaka kartının paket kısıtı (bkz. _kisit): kartın bütün yazıları (bulgular, sorular, seçenekler, geri bildirimler...)
    bu bilgisayardaki makale metniyle ve vakanın kademesinden daha kapalı notlarla karşılaştırılır. Alıntı taşıyan vaka,
    alıntı yaptığı kaynağın kademesini alır. Yayın izi denetimi yapılmaz (kartta kaynak göstermek olağandır). Her yazı
    alanı ayrı okunur: parçalı alıntı kuralı bir alanın içinde işler."""
    kademe = v.get("kademe", "fakulte")
    if kademe == "paylasilmaz":
        return None
    kart = _json_oku(os.path.join(dosya_klasoru(t["ders"]), "vakalar", str(v.get("id")), "kart.json"), None)
    if not isinstance(kart, dict):
        return None
    import vaka_denetle
    yazilar = [y for _, y in vaka_denetle.metinleri_gez(kart) if len(y.split()) >= anlatim_kaydi.PARCA_SOZCUK]
    if not yazilar:
        return None
    m = {"izsiz": "", "tam": " \n".join(yazilar), "adimlar": yazilar, "yapi": []}
    return _kisit("vakada", icerik_sorunlari(t, m, kademe, "Vaka %s" % v.get("id")))


def _paket_gorselleri(t):
    """Pakete giren makale şekilleri (yalnız yeri girer): kimliği ve bu taslaktaki bir makaleyi gösteren kaynağı olanlar."""
    kids = {k["id"] for k in t.get("kaynaklar", [])}
    return [g for g in t.get("gorseller", []) if g.get("id") and (g.get("makaleden") or {}).get("kaynak") in kids]


def _alan_alan(t, liste, x, kademeler, yer_tutuculu, silinen=()):
    """Ögenin bu kademelerden kurulan pakete giren hâli, ALAN ALAN (Kemal, 29 Kasım): yalnız alıntı taşıyan alan değişir,
    temiz alan (ör. "Şekil 1" başlığı) olduğu gibi kalır. yer_tutuculu alanların yerine YER_TUTUCU yazılır; silinen
    alanlar pakete girmez. Kısıt yoksa ögenin KENDİSİ döner."""
    if "paylasilmaz" in kademeler or kisit_girer(oge_kisiti(t, liste, x), kademeler):
        return x
    y = dict(x)
    degisen = 0
    for alan in _OGE_ALANLARI[liste]:
        if not isinstance(x.get(alan), str) or not x[alan].strip():
            continue
        if kisit_girer(oge_kisiti(t, liste, {"id": x.get("id"), alan: x[alan]}), kademeler):
            continue
        degisen += 1
        if alan in silinen:
            y.pop(alan, None)
        elif alan in yer_tutuculu:
            y[alan] = YER_TUTUCU
    if not degisen:
        # Alıntı alanlara bölünmüş (ör. başlıkta 6, açıklamada 8 sözcük): tek tek temiz görünen alanlar birlikte alıntı
        # taşır. Güvenli taraf: bütün yazı alanları değişir (alan alan kuralından önceki davranış).
        for alan in _OGE_ALANLARI[liste]:
            if alan in silinen:
                y.pop(alan, None)
            elif alan in yer_tutuculu and isinstance(x.get(alan), str) and x[alan].strip():
                y[alan] = YER_TUTUCU
    return y


def paket_hedefi(t, h, kademeler):
    """Hedefin bu kademelerden kurulan pakete giren hâli: alıntı taşıyan başlığı giremediği pakette YER_TUTUCU olur, alıntı
    taşıyan öğretmen kontrolü yazılmaz (hedef çıkarılmaz; bölümler ve sorular ona bağlıdır)."""
    return _alan_alan(t, "hedefler", h, kademeler, yer_tutuculu=("baslik",), silinen=("ogretmenKontrolu",))


def paket_gorseli(t, g, kademeler):
    """Makale şeklinin bu kademelerden kurulan pakete giren hâli: alıntı taşıyan başlığı ya da açıklaması giremediği
    pakette YER_TUTUCU olur; temiz alan kalır (şeklin yeri ve bağlı olduğu hedef de kalır)."""
    return _alan_alan(t, "gorseller", g, kademeler, yer_tutuculu=("baslik", "aciklama"))


def oge_yereli(t, liste, x):
    """Öge yalnız bu bilgisayarda mı kalacak? (bkz. oge_kisiti)"""
    return _yerel(oge_kisiti(t, liste, x))


def _oge_ozeti(liste, x):
    metin = " ".join(str(x.get("baslik" if liste in _OGE_ALANLARI else "metin") or "").split())
    return metin if len(metin) <= 60 else metin[:59].rstrip() + "…"


def paket_kademesi(t, b):
    """Bölümün pakete girerken geçerli kademesi: alıntı yaptığı kaynakların en kapalısınınki. Makale metninden ya da
    paylaşılmayan nottan alıntı taşıyan bölüm "Hiç paylaşılmaz" gibi, tek alıntısı "Yalnız fakülte" bir nottan olan
    açık bölüm "Yalnız fakülte" gibi davranır."""
    k = bolum_kisiti(t, b)
    return {"yerel": "paylasilmaz", "fakulte": "fakulte"}[k["paket"]] if k else b.get("kademe", "fakulte")


def kisitli_kalanlar(t):
    """Alıntı taşıdığı için paketlerin hepsine giremeyen içerik: onaylı bölüm ve çizimler, ardından liste ögeleri
    (önemli nokta, dikkat edilecek, yanılgı, soru, şablon çizimi): [{"paket", "tur", "id", "ad", "not", "nedenler"}].
    paket "yerel": yalnız bu bilgisayarda kalır; "fakulte": fakülte paketine girer, açık pakete girmez. Liste
    ögelerinde tur, listenin adıdır (onemli, dikkat, yanilgilar, sorular, cizimler)."""
    out = []
    for b in t.get("bolumler", []):
        y = bolum_kisiti(t, b) if bolum_onayli(b) else None
        if y:
            out.append(dict(y, tur="bolum", id=b.get("id"), ad="Bölüm %s (%s)" % (b.get("id"), b.get("baslik"))))
    for c in t.get("cizimler", []):
        if (c.get("tur") or "sablon") != "sablon" and cizim_onayli(c):
            y = cizim_kisiti(t, c)
            if y:
                out.append(dict(y, tur="cizim", id=c.get("id"), ad="Çizim %s (%s)" % (c.get("id"), c.get("baslik") or "")))
    for liste in ("onemli", "dikkat", "yanilgilar", "sorular", "cizimler"):
        for x in t.get(liste, []):
            if liste == "cizimler" and ((x.get("tur") or "sablon") != "sablon" or not x.get("sablon")):
                continue  # serbest ve kavramsal çizim yukarıda; şablonu seçilmemiş çizim zaten pakete girmez
            y = oge_kisiti(t, liste, x)
            if y:
                out.append(dict(y, tur=liste, id=x.get("id"),
                                ad="%s %s (%s)" % (OGE_LISTELERI[liste][0], x.get("id"), _oge_ozeti(liste, x))))
    # Çıkarılamayan ögelerin yazıları (hedef metni, makale şeklinin başlığı ve açıklaması), öğrenciye açıklama, vakalar
    for liste, ogeler in (("hedefler", t.get("hedefler", [])), ("gorseller", _paket_gorselleri(t))):
        for x in ogeler:
            y = oge_kisiti(t, liste, x)
            if y:
                out.append(dict(y, tur=liste, id=x.get("id"),
                                ad="%s %s (%s)" % (OGE_LISTELERI[liste][0], x.get("id"), _oge_ozeti(liste, x))))
    for yol, bulunan in _iskelet_sorunlari(t).items():  # taslağa alınan dersin üst bilgisi (yalnız fakülte paketine girer)
        y = _kisit("üst bilgide", bulunan, ek_nedenler=[_ISKELET_YERINDE])
        out.append(dict(y, tur="iskelet", id=yol, ad="Taslağa alınan dersin üst bilgisi (%s)" % yol))
    y = aciklama_kisiti(t)
    if y:
        out.append(dict(y, tur="aciklama", id="", ad="Öğrenciye açıklama"))
    for v in t.get("vakalar", []):
        y = vaka_kisiti(t, v)
        if y:
            out.append(dict(y, tur="vakalar", id=v.get("id"), ad="Vaka %s (%s)" % (v.get("id"), v.get("baslik") or "")))
    return out


def yerel_kalanlar(t):
    """Yalnız bu bilgisayarda kalan, hiçbir pakete girmeyen içerik (bkz. kisitli_kalanlar)."""
    return [y for y in kisitli_kalanlar(t) if y["paket"] == "yerel"]


# ---------- Denetim ve paketleme ----------
def denetle(ders):
    """Paketlemeden önce: eksikler (hata) ve dikkat edilecekler (uyarı)."""
    t = taslak_oku(ders)
    hatalar, uyarilar = [], []
    if not t.get("baslik"):
        hatalar.append("Ders başlığı yok.")
    if not t.get("hedefler"):
        hatalar.append("Onaylanmış hedef yok. Öneriler bölümünden hedefleri kabul edin ya da kendiniz yazın.")
    for h in t.get("hedefler", []):
        if not h.get("bloom"):
            hatalar.append("Hedef %s için Bloom düzeyi seçilmemiş." % h.get("id"))
    if not [n for n in t.get("notlar", []) if not n.get("onay_bekliyor")] and not t.get("kaynaklar"):
        hatalar.append("Ne ders notu ne makale var: eğitmenin dayanacağı bir kaynak yok.")
    for n in t.get("notlar", []):
        if n.get("onay_bekliyor"):
            uyarilar.append("Not \"%s\": Claude ekledi, onayınızı bekliyor. Siz onaylayıp paylaşım kademesini seçene kadar "
                            "hiçbir pakete girmez ve bu bilgisayardaki derse de kurulmaz." % n.get("ad"))
    for n in t.get("notlar", []):
        if n.get("yayin_izi") and n.get("kademe") != "paylasilmaz" and not n.get("izinli"):
            hatalar.append(
                "Not \"%s\" yayımlanmış bir makaleye benziyor (%s). Abonelikli makalenin metni ve şekilleri pakete "
                "giremez: notu 'Hiç paylaşılmaz' yapın ve makaleyi DOI ile Kaynaklar'a ekleyin; her öğrenci kendi "
                "erişimiyle indirir. Metin sizinse, açık lisanslıysa (CC BY) ya da yayıncı izni varsa notun yanındaki "
                "'Paylaşma hakkım var' kutusunu işaretleyin." % (n["ad"], ", ".join(n["yayin_izi"])))
    for k in t.get("kaynaklar", []):
        if k.get("uyari"):
            uyarilar.append("%s: %s" % (k.get("kisa") or k.get("doi"), k["uyari"]))
    for v in t.get("vakalar", []):
        if v.get("hata"):
            hatalar.append("Vaka %s denetimden geçmedi: %s" % (v["id"], "; ".join(v["hata"][:3])))
        if v.get("kademe") == "acik" and not v.get("kurgusal"):
            uyarilar.append("Vaka %s herkese açık işaretli ama kurgusal değil: hasta görselleri açık pakete girer. "
                            "Hastanın eğitim amaçlı onayı ve kimliksizleştirme tamam mı?" % v["id"])
    for s in t.get("sorular", []):
        if s.get("tur") == "acik" and not s.get("ornek_cevap"):
            uyarilar.append("Soru %s: açık uçlu ama örnek cevap yok." % s.get("id"))
        if s.get("tur") == "secmeli" and (s.get("dogru") is None or not s.get("secenekler")):
            hatalar.append("Soru %s: seçmeli ama seçenekleri ya da doğru cevabı eksik." % s.get("id"))
        if s.get("tur") != "secmeli" and s.get("secenekler") and s.get("dogru") is None:
            uyarilar.append("Soru %s: yedek seçenekleri var ama doğrusu işaretli değil." % s.get("id"))
    for c in t.get("cizimler", []):
        tur = c.get("tur") or "sablon"
        if tur == "sablon":
            if not c.get("sablon"):
                hatalar.append("Çizim %s için şablon seçilmemiş." % c.get("id"))
        elif cizim_onayli(c):
            if tur == "kavram":
                # Onaydan sonra değişmiş olabilir (ör. kaynak gösterilen makale taslaktan çıkarıldı): yeniden bakılır.
                hatalar += ["Çizim %s: %s" % (c.get("id"), m) for _, m in
                            cizim_komutu_sorunlari(tur, copy.deepcopy(c.get("komut")), _makale_adlari(t))]
        else:
            uyarilar.append("Çizim %s (%s): onayınızı bekliyor. Önizleyip onaylamadığınız serbest çizim pakete girmez."
                            % (c.get("id"), c.get("baslik") or CIZIM_TUR_ADI.get(tur, tur)))
    for b in t.get("bolumler", []):
        if not bolum_onayli(b):
            continue
        ad = "Bölüm %s (%s)" % (b.get("id"), b.get("baslik"))
        hatalar += ["%s: %s" % (ad, h) for h in _bolumu_denetle(t, copy.deepcopy(b))]
        # Alıntı taşıyan bölüm: hata değil; yalnız bu bilgisayarda ya da yalnız fakülte paketinde kalır (aşağıda bildirilir).
        acik_pakette = paket_kademesi(t, b) == "acik"
        # Bölümün gösterdiği her görsel, üretilecek ders.json'ın görsel listesinde olmalı (yoksa tanımsız görselli ders çıkar).
        gosterilen = anlatim_kaydi.gorsel_kimlikleri(b.get("adimlar"))
        tanimsiz = [g for g in gosterilen if g not in ders_gorselleri(t, KADEMELER)]
        if tanimsiz:
            hatalar.append("%s şu görselleri gösteriyor ama taslakta tanımlı değiller: %s. Görseli taslağa ekleyin (makale şekli "
                           "için Claude'a 'makalenin şeklini derse ekle' deyin) ya da o adımı bölümden çıkarın."
                           % (ad, ", ".join(tanimsiz)))
        elif acik_pakette:
            if t.get("ders_iskeleti"):
                # Açık paketin hedefleri sihirbazın hedefleridir; içe alınmış dersin hedef listesi oraya girmez.
                bagli = list(b.get("hedefler") or []) + [a["question"].get("goal") for a in b.get("adimlar") or []
                                                         if isinstance(a.get("question"), dict)]
                var = {h.get("id") for h in t.get("hedefler", [])}
                yok = list(dict.fromkeys(str(g) for g in bagli if g and g not in var))
                if yok:
                    hatalar.append("%s herkese açık işaretli ama taslağa alınmış dersin şu hedeflerine bağlı: %s. Elle yazılmış "
                                   "dersin hedefleri ve öteki üst bilgisi (künye, yanılgılar, yazarlar...) yalnız fakülte paketine "
                                   "girer; açık pakete sihirbazdaki hedefler girer. Bölümü 'Yalnız fakülte' yapın."
                                   % (ad, ", ".join(yok)))
            acikta_yok = [g for g in gosterilen if g not in ders_gorselleri(t, ("acik",))]
            if acikta_yok:
                hatalar.append("%s herkese açık işaretli ama şu görseller açık pakete girmiyor: %s (taslağa alınan görsel "
                               "onaylansa da yalnız fakülte paketine girer). Bölümü 'Yalnız fakülte' yapın." % (ad, ", ".join(acikta_yok)))
        if b.get("canli"):
            uyarilar.append("%s: %d adımda yalnız canlı tahtada tam çalışan özellik var; oynatıcıda o adımlar eksik "
                            "görünür (bölümün önizlemesinde işaretli)." % (ad, len(b["canli"])))
    for v in t.get("videolar", []):
        if v.get("tur") == "dosya":
            if not os.path.isfile(os.path.join(dosya_klasoru(ders), "videolar", os.path.basename(v.get("dosya") or "-"))):
                hatalar.append("Video %s: dosyası bulunamadı; yeniden ekleyin." % (v.get("baslik") or v.get("id")))
            elif v.get("kademe") == "acik":
                uyarilar.append("Video \"%s\" herkese açık pakete girecek: paylaşma hakkınız olduğundan emin olun "
                                "(başkasının videosu için YouTube bağlantısı kullanın)." % (v.get("baslik") or v.get("id")))
        elif not youtube_kimligi(v.get("adres")):
            hatalar.append("Video %s: YouTube bağlantısı geçerli değil." % (v.get("baslik") or v.get("id")))
        if v.get("baslangic") is not None and v.get("bitis") is not None and v["bitis"] <= v["baslangic"]:
            hatalar.append("Video %s: bitiş süresi başlangıçtan sonra olmalı." % (v.get("baslik") or v.get("id")))
    if not t.get("onemli"):
        uyarilar.append("Dersin önemli noktaları yazılmamış; eğitmen ders sonu özetini kendi çıkarır.")
    bekleyen = sum(len(v or []) for k, v in (t.get("oneriler") or {}).items() if isinstance(v, list))
    if bekleyen:
        uyarilar.append("%d öneri onay bekliyor; onaylanmayanlar pakete girmez." % bekleyen)
    if not any(not_girer(n, ("acik",)) for n in t.get("notlar", [])) and t.get("notlar"):
        uyarilar.append("Açık pakette ders notu olmayacak (hiçbir not herkese açık değil); başka üniversite "
                        "öğrencileri yalnız makale listesi, açık sorular ve açık vakalarla çalışır.")
    sonuc = {"hatalar": hatalar, "uyarilar": uyarilar}
    kisitli = kisitli_kalanlar(t)
    for alan, paket in (("yerel_kalanlar", "yerel"), ("fakulte_kalanlar", "fakulte")):
        if any(y["paket"] == paket for y in kisitli):
            sonuc[alan] = [y for y in kisitli if y["paket"] == paket]
    uyarilar += [("%s: %s %s" % (y["ad"], y["not"], " ".join(y["nedenler"]))).rstrip() for y in kisitli]
    if elle_ders_json(ders) and not t.get("ders_iskeleti"):
        if any(bolum_onayli(b) for b in t.get("bolumler", [])):
            hatalar.append(ICE_ALMA_UYARISI)
        sonuc["elle_ders_json"] = True  # sihirbaz "Taslağa al" düğmesini gösterir
    ice = ice_alinan_gorseller(t)
    if ice:  # taslağa alınan görseller: 9. adımda tek tek onaylanır (onaylanmayan hiçbir pakete girmez)
        sonuc["ice_alinan_gorseller"] = ice
    elle = elle_kalanlar(ders, t)
    if elle:  # kurulu derste kalan, hiçbir pakete girmeyen elle eklenmiş dosyalar (9. adımda listelenir)
        sonuc["elle_kalanlar"] = {"not": ELLE_NOTU, "dosyalar": elle}
    return sonuc


# ---------- Ögelere bölünmüş alıntı: ders düzeyinde toplam (son denetim Ö1) ----------
# Kopya denetimi her ögeyi (önemli nokta, soru, bölüm, vaka...) tek başına yapar. Bir alıntı birçok ögeye kısa parçalar
# hâlinde bölünürse (ör. 9'ar sözcük) her öge tek başına temiz görünür. Paketle, her pakete giren BÜTÜN yazıya bakar:
# bir kaynağın (makale metni ya da paketten daha kapalı bir not) en az PARCA_SOZCUK sözcüklük aynı parçaları ögeler
# boyunca toplam BOLUNMUS_ALINTI sözcüğe ulaşırsa uyarır ve ögeleri listeler. Paketleme durmaz (yalnız uyarı). Toplamda
# parçaların bütün sözcükleri sayılır (öge düzeyindeki parçalı alıntı kuralı kısa sözcükleri ve sayıları saymaz).
BOLUNMUS_ALINTI = 40
_PAKET_ADI = {"acik": "Herkese açık pakette", "fakulte": "Fakülte paketinde"}


def _paketteki_yazilar(klasor):
    """Paket klasörüne giren öğrenciye görünen yazılar, öge öge: [(öge adı, yazı)]. Not sayfaları (kaynak/) ve künye
    (kaynaklar.json) sayılmaz: notun kendisi o pakete zaten girer, künye alıntı değildir."""
    out = []

    def ekle(ad, x):
        yazi = " \n".join(y for y in anlatim_kaydi.okunan_yazilar(x) if y.strip()) if not isinstance(x, str) else x
        if yazi.strip():
            out.append((ad, yazi))
    eg = _json_oku(os.path.join(klasor, "egitmen.json"), {}) or {}
    for h in eg.get("hedefler") or []:
        ekle("Hedef %s" % h.get("id"), {k: h.get(k) for k in ("baslik", "ogretmenKontrolu") if h.get(k)})
    for liste, ad, alan in (("ogretmenNotlari", "Dikkat edilecek", "kural"), ("yanilgilar", "Yanılgı", "metin"),
                            ("onemliNoktalar", "Önemli nokta", "metin")):
        for x in eg.get(liste) or []:
            ekle("%s %s" % (ad, x.get("id")), str(x.get(alan) or ""))
    for x in eg.get("soruBankasi") or []:
        ekle("Soru %s" % x.get("id"), {k: v for k, v in x.items() if k not in _OGE_YAPI})
    for x in eg.get("cizimler") or []:
        ekle("Çizim %s" % x.get("id"), {k: x.get(k) for k in ("baslik", "tarif", "komut") if x.get(k)})
    for k, x in (eg.get("gorseller") or {}).items():
        ekle("Makale şekli %s" % k, {a: x.get(a) for a in ("baslik", "aciklama") if x.get(a)})
    if eg.get("aciklama"):
        ekle("Öğrenciye açıklama", str(eg["aciklama"]))
    dj = _json_oku(os.path.join(klasor, "ders.json"), None)
    if isinstance(dj, dict):
        for sec in dj.get("sections") or []:
            if isinstance(sec, dict):
                ekle("Bölüm %s (%s)" % (sec.get("id"), sec.get("title")),
                     anlatim_kaydi.denetim_metinleri(sec.get("steps"), sec.get("title"))["tam"])
        for yol, yazi in _iskelet_yazilari(dj):  # üst bilgi (taslağa alınan dersten) ve görsel tanımları
            ekle("Üst bilgi (%s)" % yol, yazi)
    for kart in sorted(glob.glob(os.path.join(glob.escape(klasor), "vakalar", "*.json"))):
        import vaka_denetle
        k = _json_oku(kart, {}) or {}
        ekle("Vaka %s" % os.path.basename(kart)[:-5], " \n".join(y for _, y in vaka_denetle.metinleri_gez(k)
                                                                 if isinstance(y, str) and y.strip()))
    tekil, gorulen = [], set()
    for ad, yazi in out:  # aynı yazı (ör. hedef hem egitmen.json'da hem ders.json'da) bir kez sayılır
        anahtar = tuple(anlatim_kaydi._sozcukler(yazi))
        if anahtar and anahtar not in gorulen:
            gorulen.add(anahtar)
            tekil.append((ad, yazi))
    return tekil


def bolunmus_alintilar(t, klasor, paket):
    """Pakete giren yazıda ögelere bölünmüş alıntı: [{"paket", "kaynak", "toplam", "ogeler", "uyari"}] (bkz.
    BOLUNMUS_ALINTI). Kaynaklar: bu bilgisayardaki makale metinleri (künyesi sayılmaz) ve bu paketten daha kapalı notlar
    ("Hiç paylaşılmaz", onay bekleyen; açık paket için "Yalnız fakülte" de)."""
    import ders_paketi
    yazilar = _paketteki_yazilar(klasor)
    if not yazilar:
        return []
    kaynaklar = []
    for n in t.get("notlar", []):
        if paket in _not_erisimi(n):
            continue  # not bu pakete zaten giriyor
        yol = os.path.join(dosya_klasoru(t["ders"]), "notlar", n["id"], "bolumler.json")
        kisa = _dosya_dizileri(yol, lambda y: " \n".join(
            "%s\n%s" % (b.get("baslik", ""), b.get("metin", "")) for b in (_json_oku(y, []) or [])))[1]
        neden = "onayınızı bekleyen" if n.get("onay_bekliyor") else "'%s' kademesindeki" % KADEME_ADI.get(n.get("kademe"), "?")
        kaynaklar.append(("%s \"%s\" notundan" % (neden, n.get("ad")), kisa, None))
    kunye = _kunye_dizileri(t)[1]
    makale = os.path.join(ders_paketi.KOK, "lessons", ortak.ozel_kimlik(t["ders"]), "makale-metin")
    for k in sorted(glob.glob(os.path.join(glob.escape(makale), "*"))):
        kisa = set()
        for yol in sorted(glob.glob(os.path.join(glob.escape(k), "sayfa-*.txt"))):
            kisa |= _dosya_dizileri(yol, _metin_dosyasi)[1]
        if kisa:
            kaynaklar.append(("makalenin metninden (%s)" % os.path.basename(k), kisa, kunye))
    out = []
    for kaynak_adi, kisa, haric in kaynaklar:
        ogeler, toplam = [], 0
        for ad, yazi in yazilar:
            n, _ = anlatim_kaydi.parcali_ortusme(yazi, kisa, haric=haric, hepsi=True)
            if n:
                ogeler.append(ad)
                toplam += n
        if toplam >= BOLUNMUS_ALINTI:
            out.append({"paket": paket, "kaynak": kaynak_adi, "toplam": toplam, "ogeler": ogeler, "uyari": (
                "%s %s birden çok ögeye bölünmüş bir alıntı olabilir: ögelerdeki kaynakla aynı parçalar toplam %d sözcük "
                "(%s). Her öge tek başına denetimden geçti ve paketleme durmadı; bu ögeleri kendi cümlelerinizle yazmanız "
                "önerilir." % (_PAKET_ADI.get(paket, paket), kaynak_adi, toplam, ", ".join(ogeler)))})
    return out


def _ders_klasoru_yaz(t, hedef, kademeler, ders_adi):
    """Taslaktan bir ders klasörü yazar; yalnız verilen kademelerdeki not, vaka ve sorular girer.
    ders_adi: paketteki ders kimliği (açık pakette <ders>, fakültede ozel-<ders>)."""
    ders = t["ders"]
    os.makedirs(os.path.join(hedef, "kaynak"), exist_ok=True)
    sayfa_sayisi = 0
    girmeyen_sayfalar = []
    for sayfa, n, b in tum_bolumler(t):
        sayfa_sayisi = sayfa
        if not_girer(n, kademeler):
            with open(os.path.join(hedef, "kaynak", "sayfa-%02d.txt" % sayfa), "w", encoding="utf-8") as f:
                f.write("%s\n\n%s\n" % (b["baslik"], b["metin"]))
        else:
            girmeyen_sayfalar.append(sayfa)
    acik_mi = kademeler == ("acik",)
    yerel_mi = "paylasilmaz" in kademeler  # bu bilgisayara kurulan ders (bütün kademeler)

    def girer(liste, x):  # alıntı taşıyan öge, alıntı yaptığı kaynağın gidebildiği pakete girer (bkz. oge_kisiti)
        return yerel_mi or kisit_girer(oge_kisiti(t, liste, x), kademeler)
    notlar = [n for n in t.get("notlar", []) if not_girer(n, kademeler)]
    ana = next((k for k in t["kaynaklar"] if k.get("rol") == "ana"), None)
    kaynak = {"baslik": ", ".join(n["ad"] for n in notlar) or (ana or {}).get("atif") or t.get("baslik"),
              "tur": "ders notu" if notlar else "makale listesi", "sayfaSayisi": sayfa_sayisi,
              "sayfaMetni": "kaynak/sayfa-{nn}.txt"}
    if girmeyen_sayfalar and sayfa_sayisi:
        kaynak["okumaNotu"] = ("Bu pakette notun bazı sayfaları yok (%s). O sayfalara dayanan bir şeyi okunmuş sayma; "
                               "'bu kısmı bu pakette okuyamıyorum' de." % ", ".join(map(str, girmeyen_sayfalar)))
    if ana and ana.get("doi") and not notlar:
        kaynak["doi"] = ana["doi"]
    hedefler = []
    for h in t.get("hedefler", []):
        h = paket_hedefi(t, h, kademeler)  # alıntı taşıyan metin giremediği pakette yer tutucu olur; hedef çıkarılmaz
        x = {"id": h["id"], "baslik": h.get("baslik"), "bloom": h.get("bloom")}
        if h.get("sayfalar"):
            x["sayfalar"] = h["sayfalar"]
            x["kaynak"] = "Not bölüm " + ", ".join(map(str, h["sayfalar"]))
        if h.get("ogretmenKontrolu"):
            x["ogretmenKontrolu"] = h["ogretmenKontrolu"]
        hedefler.append(x)
    # Bu pakete giren vaka kartları (aşağıda yazılır). Kart, dersin bir yanılgısını ya da bölümünü kimliğiyle gösterebilir;
    # o yanılgı ya da bölüm bu pakete girmiyorsa öğrencinin bilgisayarında vaka denetimi (vaka_denetle: "yanılgı tanımlı
    # değil", "takilirsa.bolum derste yok") kartı kullanılamaz sayardı. Bu yüzden: kartın gösterdiği, pakete girmeyen
    # yanılgı YER_TUTUCU metniyle pakette kalır (kimliği ve hedefi durur; metni girmez); pakete girmeyen bölümü gösteren
    # "takilirsa.bolum" paketteki kart kopyasından çıkarılır. Öğretmenin kendi kartına ve bu bilgisayardaki derse dokunulmaz.
    vaka_kartlari = []
    for v in t.get("vakalar", []):
        if v["kademe"] not in kademeler or not (yerel_mi or kisit_girer(vaka_kisiti(t, v), kademeler)):
            continue  # alıntı taşıyan vaka, alıntı yaptığı kaynağın gidebildiği pakete girer (bkz. vaka_kisiti)
        kart = _json_oku(os.path.join(dosya_klasoru(ders), "vakalar", v["id"], "kart.json"), {}) or {}
        vaka_kartlari.append((v, kart))
    vakanin_gosterdigi = set()
    if not yerel_mi:
        girmeyen_bolumler = {b.get("id") for b in t.get("bolumler", [])
                             if not (bolum_onayli(b) and paket_kademesi(t, b) in kademeler)}
        for _, kart in vaka_kartlari:
            kendi = {y.get("id") for y in kart.get("yanilgilar") or [] if isinstance(y, dict)}
            for dugum in kart.get("dugumler") or []:
                if not isinstance(dugum, dict):
                    continue
                vakanin_gosterdigi |= {x.get("yanilgi") for x in dugum.get("secenekler") or []
                                       if isinstance(x, dict) and x.get("yanilgi")} - kendi
                tk = dugum.get("takilirsa")
                if isinstance(tk, dict) and tk.get("bolum") in girmeyen_bolumler:
                    del tk["bolum"]
    sorular = []
    for s in t.get("sorular", []):
        if s.get("kademe", "fakulte") not in kademeler or not girer("sorular", s):
            continue
        sorular.append({k: v for k, v in s.items() if k not in ("kademe", "kim")})
    yanilgilar = []
    for y in t.get("yanilgilar", []):
        tam = girer("yanilgilar", y)
        if tam or y["id"] in vakanin_gosterdigi:  # pakete girmeyen ama bir vakanın gösterdiği yanılgı: yer tutucuyla
            yanilgilar.append({"id": y["id"], "hedef": y.get("hedef"), "metin": y.get("metin") if tam else YER_TUTUCU})
    eg = {
        "surum": 1, "baslik": t.get("baslik"), "duzey": t.get("duzey"),
        "dagitim": "acik" if acik_mi else "fakulte",
        "egitmen": t.get("egitmen"), "izinliEgitmenler": [t.get("egitmen")],
        "sure_dk": t.get("sure_dk"), "kaynak": kaynak, "hedefler": hedefler,
        "ogretmenNotlari": [{"id": d["id"], "kural": d.get("metin")} for d in t.get("dikkat", []) if d.get("metin") and girer("dikkat", d)],
        "yanilgilar": yanilgilar,
        "soruBankasi": sorular,
        "hazirlayan": "KlinikKoç ders hazırlama sihirbazı", "hazirlama": time.strftime("%Y-%m-%d"),
    }
    if t.get("aciklama_ogrenci") and (yerel_mi or kisit_girer(aciklama_kisiti(t), kademeler)):
        eg["aciklama"] = t["aciklama_ogrenci"]
    if t.get("geri_bildirim_eposta"):
        eg["geriBildirim"] = {"eposta": t["geri_bildirim_eposta"]}
    gorseller = {}
    for g in _paket_gorselleri(t):  # yalnız yeri: öğrenci kendi PDF'inden çizer
        m = g.get("makaleden") or {}
        g = paket_gorseli(t, g, kademeler)  # alıntı taşıyan başlık ve açıklama giremediği pakette yer tutucu olur
        gorseller[g["id"]] = {k: v for k, v in (("src", "gorseller/%s.png" % g["id"]), ("baslik", g.get("baslik")),
                                               ("aciklama", g.get("aciklama")), ("makaleden", m),
                                               ("hedef", g.get("hedef"))) if v}
    if gorseller:
        eg["gorseller"] = gorseller
    onemli = [{k: v for k, v in (("id", n.get("id")), ("metin", n.get("metin")), ("hedef", n.get("hedef"))) if v}
              for n in t.get("onemli", []) if n.get("metin") and girer("onemli", n)]
    if onemli:
        eg["onemliNoktalar"] = onemli
    cizimler = []
    for c in t.get("cizimler", []):
        if (c.get("tur") or "sablon") == "sablon":
            if c.get("sablon") and girer("cizimler", c):
                cizimler.append({k: c[k] for k in ("id", "baslik", "sablon", "varyant", "bitis", "sure_sn", "tarif", "hedef")
                                 if c.get(k)})
        elif cizim_onayli(c) and (yerel_mi or kisit_girer(cizim_kisiti(t, c), kademeler)):
            # serbest / kavramsal: yalnız öğretmenin onayladığı; alıntı taşıyan çizim, alıntı yaptığı kaynağın gidebildiği
            # pakete girer (makale metni: yalnız bu bilgisayardaki ders; "Yalnız fakülte" not: fakülte paketi)
            cizimler.append({k: c[k] for k in ("id", "baslik", "tur", "komut", "tarif", "hedef") if c.get(k)})
    if cizimler:
        eg["cizimler"] = cizimler
        gereken = komut_denetle.gereken_surum([c["komut"] for c in cizimler if c.get("komut")])
        if gereken:
            eg["gereken_surum"] = gereken
    videolar, dosya_bilgisi = {}, {}
    for v in t.get("videolar", []):
        if v.get("kademe", "acik" if v.get("tur") != "dosya" else "fakulte") not in kademeler:
            continue
        bilgi = {k: v[k] for k in ("baslik", "baslangic", "bitis", "hedef") if v.get(k) not in (None, "")}
        if v.get("tur") == "dosya":
            kaynak_dosya = os.path.join(dosya_klasoru(ders), "videolar", os.path.basename(v.get("dosya") or "-"))
            if os.path.isfile(kaynak_dosya):
                os.makedirs(os.path.join(hedef, "videolar"), exist_ok=True)
                shutil.copy2(kaynak_dosya, os.path.join(hedef, "videolar", os.path.basename(kaynak_dosya)))
                dosya_bilgisi[os.path.basename(kaynak_dosya)] = bilgi
        elif youtube_kimligi(v.get("adres")):
            videolar[v["id"]] = dict(bilgi, youtube=v["adres"])
    if videolar:
        eg["videolar"] = videolar
    if dosya_bilgisi:
        _json_yaz(os.path.join(hedef, "videolar", "videolar.json"), dosya_bilgisi)
    _json_yaz(os.path.join(hedef, "egitmen.json"), eg)
    oynatici = ders_json_uret(t, kademeler, ders_adi)
    if oynatici:  # onaylı bölüm yoksa ders.json yazılmaz (eski dersler ve bölümsüz taslaklar eskisi gibi)
        with open(os.path.join(hedef, "ders.json"), "w", encoding="utf-8") as f:
            json.dump(oynatici, f, ensure_ascii=False, indent=2)
            f.write("\n")
        _ders_js_yaz(hedef, oynatici)
    kaynaklar = []
    for k in t["kaynaklar"]:
        x = {a: k[a] for a in ("id", "doi", "kisa", "baslik", "atif", "rol", "lisans") if k.get(a)}
        kaynaklar.append(x)
    _json_yaz(os.path.join(hedef, "kaynaklar", "kaynaklar.json"), {"kaynaklar": kaynaklar})
    if t.get("terimler"):
        _json_yaz(os.path.join(hedef, "terimler.json"), {"terimler": [x["terim"] for x in t["terimler"]]})
    for v, kart in vaka_kartlari:
        kaynak_klasor = os.path.join(dosya_klasoru(ders), "vakalar", v["id"])
        vid = v["id"] if acik_mi or v["id"].startswith(ortak.OZEL_ONEKI) else ortak.ozel_kimlik(v["id"])
        kart["id"] = vid
        kart["ders"] = ders_adi
        kart["dagitim"] = "acik" if acik_mi else "fakulte"
        gor = os.path.join(kaynak_klasor, "gorseller")
        if os.path.isdir(gor):
            shutil.copytree(gor, os.path.join(hedef, "vakalar", vid), dirs_exist_ok=True)
            _gorsel_yollarini_duzelt(kart, vid)
        _json_yaz(os.path.join(hedef, "vakalar", vid + ".json"), kart)
    return eg


def _gorsel_yollarini_duzelt(x, vid):
    """Vaka kartındaki 'gorsel' yollarını paketteki yere (vakalar/<vid>/<dosya>) çevirir."""
    if isinstance(x, dict):
        for k, v in list(x.items()):
            if k == "gorsel" and isinstance(v, str) and v:
                x[k] = "vakalar/%s/%s" % (vid, v.replace("\\", "/").split("/")[-1])
            else:
                _gorsel_yollarini_duzelt(v, vid)
    elif isinstance(x, list):
        for v in x:
            _gorsel_yollarini_duzelt(v, vid)


def _zip_yaz(klasor, ust_ad, zip_yolu):
    with zipfile.ZipFile(zip_yolu, "w", zipfile.ZIP_DEFLATED) as z:
        for yol in sorted(glob.glob(os.path.join(klasor, "**", "*"), recursive=True)):
            if os.path.isfile(yol):
                z.write(yol, "%s/%s" % (ust_ad, os.path.relpath(yol, klasor).replace(os.sep, "/")))


# Elle eklenen dosyalar (Kemal, 29 Kasım 2026: "Yalnız benim bilgisayarımda kalsın"). Kurulu derse elle konan oynatıcı
# dersi (ders.json) ve sihirbazın üretmediği yan dosyaları (ders.js, kaynak dizini, vaka paketi, görseller) yeniden
# kurulumda yerinde kalır (bkz. _koruyucu) ama HİÇBİR pakete (açık, fakülte) girmez: kopya denetiminden geçmezler,
# makaleden kesilmiş şekil ya da makale cümlesi taşıyabilirler. Paylaşmak için ders.json sihirbazda taslağa alınır.
ELLE_NOTU = "Elle eklenen dosyalar yalnız bu bilgisayarda kalır; paylaşmak için sihirbazda 'taslağa al' deyin."
_ELLE_ADLAR = ("ders.json", "ders.js")
_GORSEL_UZANTILARI = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".tif", ".tiff", ".avif")


def _elle_dosyasi_mi(rel):
    ad = rel.rsplit("/", 1)[-1]
    return (rel in _ELLE_ADLAR or re.fullmatch(r"(kaynak-dizini|vaka-paketi)\.[A-Za-z0-9]+", rel) is not None
            or ad.lower().endswith(_GORSEL_UZANTILARI))


def elle_kalanlar(ders, t=None):
    """Kurulu derste (lessons/ozel-<ders>) sihirbazın üretmediği, elle eklenmiş dosyalar: elle yazılmış ders.json,
    ders.js, kaynak dizini, vaka paketi ve sihirbazın üretmediği görseller (makaleden kesilenler hariç: onlar türetilmiş
    dosyadır). Bunlar yeniden kurulumda yerinde kalır (bkz. _koruyucu), hiçbir pakete girmez (bkz. ELLE_NOTU).
    Döner: sıralı göreli yollar."""
    kurulu = _kurulu_klasor(ders)
    if not os.path.isdir(kurulu):
        return []
    t = t if t is not None else taslak_oku(ders)
    koru = _koruyucu(ders, t, None)
    onayli_liste = {g["src"] for g in ice_alinan_gorseller(t)}  # taslağa alınan görseller: kendi onay listeleri var
    return sorted(rel for rel in _klasordeki_dosyalar(kurulu)
                  if koru(rel) and _elle_dosyasi_mi(rel) and rel not in onayli_liste)


def _onayli_gorselleri_koy(t, klasor):
    """Taslağa alınan dersin, öğretmenin sihirbazda onayladığı görsel dosyaları (yalnız fakülte paketine; bkz.
    gorsel_onayla). Onay bekleyen ve makaleden kesildiği bilinen görsel hiçbir pakete girmez. Paketin üretilmiş bir
    dosyasının üstüne yazılmaz."""
    kurulu = _kurulu_klasor(t["ders"])
    for g in ice_alinan_gorseller(t):
        hedef = os.path.join(klasor, g["src"])
        if g["durum"] != "onayli" or os.path.exists(hedef):
            continue
        os.makedirs(os.path.dirname(hedef), exist_ok=True)
        shutil.copy2(os.path.join(kurulu, g["src"]), hedef)


def _klasordeki_dosyalar(klasor):
    return {os.path.relpath(y, klasor).replace(os.sep, "/")
            for y in glob.glob(os.path.join(glob.escape(klasor), "**", "*"), recursive=True) if os.path.isfile(y)}


def _eski_usul_uretilen_mi(rel, t):
    """Üretilenler listesi olmayan (4.1.2 ve öncesiyle kurulmuş) derste: sihirbazın ürettiği bilinen adlar."""
    if rel in ("egitmen.json", "kaynaklar/kaynaklar.json", "terimler.json", "videolar/videolar.json"):
        return True
    if re.fullmatch(r"kaynak/sayfa-\d+\.txt", rel) or rel.startswith("vakalar/"):
        return True
    videolar = {os.path.basename(v.get("dosya") or "") for v in t.get("videolar", []) if v.get("tur") == "dosya"}
    return rel.startswith("videolar/") and rel.split("/", 1)[1] in videolar


def _koruyucu(ders, t, yeni_klasor):
    """Paketle'nin kuralı: yalnız kendi ürettiği dosyaları yeniler ya da siler. Dönen işlev, kurulu dersteki bir
    dosyanın (göreli yol) yeniden kurulumda yerinde kalıp kalmayacağını söyler: Paketle'nin daha önce üretmediği her
    dosya kalır (ders.json, ders.js, kaynak dizini, vaka paketi, listede olmayan görseller, sesler, makale metinleri).
    Tek ayrık makaleden kesilen görsellerdir: türetilmiş dosyalardır, kurulumdan sonra öğretmenin PDF'inden yeniden
    çizilir; tanımı kalkmış bir şeklin dosyası derste kalıp başka bir pakete ya da arşive sızmasın."""
    import ders_paketi
    kurulu = os.path.join(ders_paketi.KOK, "lessons", ortak.ozel_kimlik(ders))
    onceki = (_json_oku(os.path.join(kurulu, ders_paketi.URETILEN_DOSYASI), {}) or {}).get("dosyalar")
    onceki = set(onceki) if isinstance(onceki, list) else None
    makaleden = ders_paketi.makaleden_gorseller(kurulu)
    if yeni_klasor:
        makaleden |= ders_paketi.makaleden_gorseller(yeni_klasor)

    tek = taslak_tek_kaynak_mi(t)

    def koru(rel):
        if rel == ders_paketi.URETILEN_DOSYASI or rel in makaleden:
            return False
        if tek and rel in ("ders.json", "ders.js"):
            return False  # tek kaynak taslak: eski (elle yazılmış ya da önceki üretim) oynatıcı dosyası derste kalmaz
        return rel not in onceki if onceki is not None else not _eski_usul_uretilen_mi(rel, t)
    return koru


def paketle(ders, cikis=None, kur=True):
    """Dersi bu bilgisayara kurar (lessons/ozel-<ders>, bütün kademeler) ve açık + fakülte zip'lerini üretir.
    Kurulu derste Paketle'nin üretmediği dosyalar (elle eklenenler) yeniden kurulumda yerinde kalır (bkz. _koruyucu);
    Paketle ürettiği dosyaların listesini derse bırakır (ders_paketi.URETILEN_DOSYASI). Elle eklenen dosyalar (elle
    yazılmış ders.json ve yan dosyaları, sihirbazın üretmediği görseller) HİÇBİR pakete girmez; sonuçta
    "elle_kalanlar" altında ELLE_NOTU ile listelenir (bkz. elle_kalanlar)."""
    d = denetle(ders)
    if d["hatalar"]:
        raise ValueError("Paketlenemedi:\n- " + "\n- ".join(d["hatalar"]))
    t = taslak_oku(ders)
    cikis = cikis or os.path.join(veri_yeri.belgeler(), "KlinikKoç Ders Paketleri")
    os.makedirs(cikis, exist_ok=True)
    gecici = tempfile.mkdtemp()
    sonuc = {"uyarilar": d["uyarilar"], "paketler": {}}
    if d.get("yerel_kalanlar"):
        # Paketlere GİRMEYEN, yalnız bu bilgisayardaki derse kurulan bölüm, çizim ve liste ögeleri (alıntı taşıyanlar).
        sonuc["yerel_kalanlar"] = ["%s: %s" % (y["ad"], y["not"]) for y in d["yerel_kalanlar"]]
    if d.get("fakulte_kalanlar"):
        # Fakülte paketine giren, AÇIK pakete girmeyen ögeler (tek alıntısı "Yalnız fakülte" bir nottan olanlar).
        sonuc["fakulte_kalanlar"] = ["%s: %s" % (y["ad"], y["not"]) for y in d["fakulte_kalanlar"]]
    if d.get("elle_kalanlar"):
        # Kurulu derste kalan, hiçbir pakete girmeyen elle eklenmiş dosyalar (bkz. ELLE_NOTU).
        sonuc["elle_kalanlar"] = d["elle_kalanlar"]
    try:
        for ad, kademeler, ust in (("acik", ("acik",), ders), ("fakulte", ("acik", "fakulte"), ortak.ozel_kimlik(ders))):
            klasor = os.path.join(gecici, ad)
            _ders_klasoru_yaz(t, klasor, kademeler, ust)
            if ad == "fakulte":
                _onayli_gorselleri_koy(t, klasor)
            for b in bolunmus_alintilar(t, klasor, ad):  # ögelere bölünmüş alıntı: yalnız uyarı (Ö1)
                sonuc.setdefault("bolunmus_alintilar", []).append(b)
                sonuc["uyarilar"].append(b["uyari"])
            zip_yolu = os.path.join(cikis, "%s-%s.zip" % (ders, ad))
            _zip_yaz(klasor, ust, zip_yolu)
            sonuc["paketler"][ad] = {"dosya": zip_yolu, "boyut_kb": round(os.path.getsize(zip_yolu) / 1024, 1),
                                     "icerik": _paket_ozeti(klasor)}
        if kur:
            yerel = os.path.join(gecici, "yerel")
            _ders_klasoru_yaz(t, yerel, KADEMELER, ortak.ozel_kimlik(ders))
            import ders_paketi
            koru = _koruyucu(ders, t, yerel)
            uretilen = sorted(_klasordeki_dosyalar(yerel))
            yerel_zip = os.path.join(gecici, "yerel.zip")
            _zip_yaz(yerel, ortak.ozel_kimlik(ders), yerel_zip)
            # Sürüm denetimi yok: dersi bu program üretti, kullandığı her şekli çizebilir.
            r = ders_paketi.yukle(yerel_zip, uzerine=True, koru=koru, surum_denetimi=False)
            sonuc["kuruldu"] = r["ders"]
            _json_yaz(os.path.join(r["yer"], ders_paketi.URETILEN_DOSYASI),
                      {"aciklama": "Bu dersin dosyalarından sihirbazın Paketle'sinin ürettikleri. Yeniden paketlemede "
                                   "yalnız bunlar yenilenir ya da silinir; öteki dosyalara dokunulmaz.",
                       "dosyalar": uretilen})
            mb.sekilleri_cikar(r["ders"])  # makaleden şekiller: öğretmenin bu bilgisayardaki PDF'lerinden hemen çizilir
            import vaka_denetle
            for kart in sorted(glob.glob(os.path.join(ders_paketi.KOK, "lessons", r["ders"], "vakalar", "*.json"))):
                h, _, _ = vaka_denetle.denetle(kart)
                for x in h:
                    sonuc["uyarilar"].append("Vaka %s: %s" % (os.path.basename(kart)[:-5], x))
    finally:
        shutil.rmtree(gecici, ignore_errors=True)
    with depo_json.kilit(taslak_yolu(ders)):  # paketleme sürerken taslağa yazılmış olabilir: güncelini oku
        t = taslak_oku(ders)
        t["son_paket"] = {"tarih": time.strftime("%Y-%m-%d %H:%M"), "klasor": cikis}
        taslak_yaz(ders, t)
    sonuc["klasor"] = cikis
    return sonuc


def _paket_ozeti(klasor):
    eg = _json_oku(os.path.join(klasor, "egitmen.json"), {}) or {}
    return {"not_sayfasi": len(glob.glob(os.path.join(klasor, "kaynak", "sayfa-*.txt"))),
            "vaka": len(glob.glob(os.path.join(klasor, "vakalar", "*.json"))),
            "soru": len(eg.get("soruBankasi") or []), "hedef": len(eg.get("hedefler") or []),
            "onemli": len(eg.get("onemliNoktalar") or []), "cizim": len(eg.get("cizimler") or []),
            "video": len(eg.get("videolar") or {}) + len([f for f in glob.glob(os.path.join(klasor, "videolar", "*"))
                                                          if f.lower().endswith(VIDEO_UZANTILARI)]),
            "makale": len((_json_oku(os.path.join(klasor, "kaynaklar", "kaynaklar.json"), {}) or {}).get("kaynaklar") or [])}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--liste", action="store_true")
    ap.add_argument("--yeni", metavar="DERS")
    ap.add_argument("--baslik")
    ap.add_argument("--doi", nargs="+", metavar=("DERS", "DOI"))
    ap.add_argument("--not", dest="not_", nargs=2, metavar=("DERS", "DOSYA"))
    ap.add_argument("--kademe", default="fakulte", choices=KADEMELER)
    ap.add_argument("--oner", metavar="DERS")
    ap.add_argument("--denetle", metavar="DERS")
    ap.add_argument("--paketle", metavar="DERS")
    a = ap.parse_args()
    if a.liste:
        print(json.dumps(liste(), ensure_ascii=False, indent=1))
    elif a.yeni:
        yeni(a.yeni, a.baslik or "")
        print("Taslak açıldı:", taslak_yolu(a.yeni))
    elif a.doi:
        r = doi_ekle(a.doi[0], " ".join(a.doi[1:]))
        print("%d eklendi, %d zaten vardı." % (r["eklenen"], r["zaten_vardi"]))
    elif a.not_:
        with open(a.not_[1], "rb") as f:
            n = not_ekle(a.not_[0], f.read(), os.path.basename(a.not_[1]), a.kademe)
        print("Not eklendi: %d bölüm, %d sözcük." % (n["bolum_sayisi"], n["sozcuk"]))
    elif a.oner:
        o = kural_onerileri(a.oner)
        print("%d hedef, %d terim, %d soru önerisi." % (len(o.get("hedefler", [])), len(o.get("terimler", [])),
                                                       len(o.get("sorular", []))))
    elif a.denetle:
        print(json.dumps(denetle(a.denetle), ensure_ascii=False, indent=1))
    elif a.paketle:
        print(json.dumps(paketle(a.paketle), ensure_ascii=False, indent=1))
    else:
        ap.print_help()
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

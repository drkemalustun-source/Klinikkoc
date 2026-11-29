"""Tahta komutlarının tek denetleyicisi (4.1.3, Aşama 3).

Kaynak: schema/tahta-komutlari.json (komut sözlüğü). Bu modül yalnız UYARIR: hiçbir komutu durdurmaz, değiştirmez.
Sözlük okunamazsa uyarı üretmez (araç süreci çalışmayı sürdürür).

  cizim_uyarilari(adimlar, sablon_uyarilari)  draw komutları: şekiller, şablon adları, ekle/sil
  komut_uyarilari(adimlar)                    öteki komutlar: bilinmeyen tür, eksik zorunlu alan, yanlış türde alan
  kavram_uyarilari(c, yer)                    kavramsal şablonlu draw (ör. orman-grafigi): veri alanının denetimi
  kavram_kaynagini_bagla(c, makaleler)        veri.kaynak'ı dersin makale listesine bağlar (kaynak kuralı)
  gereken_surum(komutlar)                     bu komutları çizebilen en eski program sürümü (yoksa None)
  ders_gereken_surumu(ders)                   bir dersin bütün adımları için aynısı
  ders_semasi_komutu()                        schema/ders.schema.json içindeki $defs/command'ın sözlükten üretilmiş hâli

Komut satırı:  python tools/komut_denetle.py <ders.json>             dersin tahta komutlarını denetler, gereken sürümü söyler
               python tools/komut_denetle.py --damgala <ders.json>   gereken_surum alanını dosyaya yazar (gerekmiyorsa kaldırır)
"""
import json
import math
import os
import sys

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOZLUK_YOLU = os.path.join(KOK, "schema", "tahta-komutlari.json")

_SOZLUK = None


def sozluk():
    """Komut sözlüğü; okunamazsa boş sözlük (denetim sessizce kapanır)."""
    global _SOZLUK
    if _SOZLUK is None:
        try:
            with open(SOZLUK_YOLU, encoding="utf-8") as f:
                _SOZLUK = json.load(f)
            if not isinstance(_SOZLUK, dict):
                _SOZLUK = {}
        except Exception:
            _SOZLUK = {}
    return _SOZLUK


def komut_adlari():
    return list((sozluk().get("komutlar") or {}).keys())


def sekil_adlari():
    return list((sozluk().get("sekiller") or {}).keys())


def sekil_alanlari(tur):
    """(zorunlu, isteğe bağlı) alan kümeleri; şekil türü bilinmiyorsa None."""
    s = (sozluk().get("sekiller") or {}).get(tur)
    if not s:
        return None
    al = s.get("alanlar") or {}
    return ({k for k, v in al.items() if v.get("zorunlu")}, {k for k, v in al.items() if not v.get("zorunlu")})


def sekil_ortak():
    return set((sozluk().get("sekil_ortak") or {}).keys())


# ---- Tür denetimi (gevşek: bugün çalışan değer uyarı almaz; ör. "12" sayı yerine geçer) ----
def _sayi_mi(v):
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return True
    if isinstance(v, str):
        try:
            float(v)
            return True
        except ValueError:
            return False
    return False


_TUR = {
    "metin": lambda v: isinstance(v, (str, int, float)) and not isinstance(v, bool),
    "sayi": _sayi_mi,
    "mantik": lambda v: isinstance(v, (bool, int)) or v in ("true", "false"),
    "dizi": lambda v: isinstance(v, list),
    "nesne": lambda v: isinstance(v, dict),
    "herhangi": lambda v: True,
}
_TUR_ADI = {"metin": "yazı", "sayi": "sayı", "mantik": "true/false", "dizi": "liste", "nesne": "nesne"}


def _tur_uyar(v, tanim):
    """Değer tanımdaki türe uymuyorsa beklenen türün adı; uyuyorsa None."""
    if v is None:
        return None
    turler = tanim.get("tur") or "herhangi"
    turler = turler if isinstance(turler, list) else [turler]
    if any(_TUR.get(t, _TUR["herhangi"])(v) for t in turler):
        return None
    return " ya da ".join(_TUR_ADI.get(t, t) for t in turler)


def _alan_uyarilari(nesne, alanlar, yer, ad):
    """Türü yanlış ya da seçenek dışı değerler (yalnız sözlükte tanımlı alanlar için)."""
    out = []
    for k, tanim in alanlar.items():
        if k not in nesne:
            continue
        v = nesne[k]
        bek = _tur_uyar(v, tanim)
        if bek:
            out.append("%s: %s alanı %s olmalı" % (yer, k, bek) if not ad else "%s: %s için %s alanı %s olmalı" % (yer, ad, k, bek))
        elif tanim.get("secenekler") and isinstance(v, str) and v not in tanim["secenekler"]:
            out.append("%s: %s '%s' tanınmıyor (geçerli: %s)" % (yer, k, v, "|".join(tanim["secenekler"])))
    return out


def _komut_denetle(c, yer):
    """draw dışındaki tek bir komut için uyarılar."""
    komutlar = sozluk().get("komutlar") or {}
    if not komutlar:
        return []
    if not isinstance(c, dict):
        return ["%s: komut bir nesne olmalı ({type: ...}); tahta bunu yok saydı" % yer]
    tur = c.get("type")
    if tur not in komutlar:
        return ["%s: bilinmeyen komut %r (%s); tahta bunu yok saydı" % (yer, tur, "|".join(komutlar))]
    tanim = komutlar[tur]
    alanlar = tanim.get("alanlar") or {}
    out = []
    eksik = [k for k, v in alanlar.items() if v.get("zorunlu") and c.get(k) is None]
    if eksik:
        out.append("%s: %s için eksik alan %s" % (yer, tur, ", ".join(eksik)))
    out += _alan_uyarilari(c, alanlar, yer, tur)
    if tur == "plan":
        out += _plan_uyarilari(c, yer)
    return out


def bolum_gosterimi_mi(v):
    """Bölüm gösteren değer (plan.aktif, tahta aracının bolum alanı): tam sayı = 1'den başlayan sıra, yazı = id."""
    if isinstance(v, bool):
        return False
    return (isinstance(v, int) and v >= 1) or (isinstance(v, str) and bool(v.strip()))


def plan_bolumu_bul(bolumler, bolum):
    """Bölümün 0'dan başlayan sırası; yoksa -1 (js/bolum-plani.js'teki 'bul' ile aynı kural)."""
    liste = [b for b in bolumler if isinstance(b, (dict, str))] if isinstance(bolumler, list) else []
    if isinstance(bolum, bool) or bolum is None:
        return -1
    if isinstance(bolum, int):
        return bolum - 1 if 1 <= bolum <= len(liste) else -1
    ad = str(bolum).strip()
    idler = [str(b.get("id")).strip() if isinstance(b, dict) and b.get("id") is not None else None for b in liste]
    for esit in (lambda a, b: a == b, lambda a, b: a.lower() == b.lower()):
        for i, kimlik in enumerate(idler):
            if kimlik and esit(kimlik, ad):
                return i
    return plan_bolumu_bul(liste, int(ad)) if ad.isdigit() else -1


def _plan_uyarilari(c, yer):
    """plan komutunun bölümleri: başlıksız bölüm, yinelenen id, planda olmayan aktif."""
    out = []
    bolumler = c.get("bolumler")
    if not isinstance(bolumler, list):
        return out
    gecerli, idler = [], []
    for i, b in enumerate(bolumler, 1):
        baslik = b.get("baslik") if isinstance(b, dict) else b
        if not isinstance(baslik, (str, int, float)) or isinstance(baslik, bool) or not str(baslik).strip():
            out.append("%s: plan için %d. bölümde baslik yok; bölüm plana alınmadı" % (yer, i))
            continue
        gecerli.append(b)
        if isinstance(b, dict) and b.get("id") is not None:
            kimlik = str(b["id"]).strip()
            if kimlik in idler:
                out.append("%s: plan için id %r iki bölümde kullanılmış; bolum ile gösterince ilki seçilir" % (yer, kimlik))
            idler.append(kimlik)
    aktif = c.get("aktif")
    if aktif is not None and gecerli and plan_bolumu_bul(gecerli, aktif) < 0:
        out.append("%s: plan için aktif %r planda yok (tam sayı: 1'den başlayan sıra; yazı: bölümün id'si); "
                   "etkin bölüm seçilmedi" % (yer, aktif))
    return out


# ---- Kavramsal şablonlar (veriyle beslenen; js/kavram.js) ----
def kavram_sablonlari():
    """Kavramsal şablonlar: ad → {ad, surum, aciklama, veri: {alan: tanım}, ...} (sözlükteki kavram_sablonlari)."""
    k = sozluk().get("kavram_sablonlari")
    return k if isinstance(k, dict) else {}


def kavram_sablonu(ad):
    return kavram_sablonlari().get(ad) if isinstance(ad, str) else None


def _sayi(v):
    """Sonlu sayı ya da None (js/kavram.js'teki 'sayi' ile aynı kural: sayı ya da sayı yazılmış metin; true/false değil)."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    if isinstance(v, str) and v.strip():
        try:
            n = float(v)
        except ValueError:
            return None
        return n if math.isfinite(n) else None
    return None


def _sema_uyarilari(nesne, alanlar, yer, tursuz=()):
    """Şemadaki alanlara göre: tanınmayan alan ('alan') ve yanlış türde değer ('tur'). [(kod, ileti)]
    tursuz: türü ayrıca (daha açıklayıcı bir iletiyle) denetlenen alanlar."""
    out = []
    fazla = sorted(set(nesne) - set(alanlar))
    if fazla:
        out.append(("alan", "%s: bu alanlar tanınmıyor, yok sayıldı: %s (geçerli: %s)" % (yer, ", ".join(fazla), ", ".join(alanlar))))
    for k, tanim in alanlar.items():
        v = nesne.get(k)
        if v is None or k in tursuz:
            continue
        bek = _tur_uyar(v, tanim)
        if bek:
            out.append(("tur", "%s: %s alanı %s olmalı" % (yer, k, bek)))
    return out


def orman_grafigi_kodlari(veri, tanim=None):
    """Orman grafiği verisinin sorunları: [(kod, ileti)]. Kurallar ve kodlar js/kavram.js'teki 'hazirla' ile aynıdır
    (tools/testler/test_kavram.py ikisini aynı örneklerle karşılaştırır); 'alan' ve 'tur' kodları yalnız buradadır
    (tahta tanımadığı alanı sessizce yok sayar)."""
    tanim = tanim or kavram_sablonu("orman-grafigi") or {}
    sema = tanim.get("veri") or {}
    out = []
    if not isinstance(veri, dict):
        return [("veri-yok", "veri alanı yok; orman grafiği çizilemedi. Alanlar için sablon_bilgisi(template: 'orman-grafigi')")]
    out += _sema_uyarilari(veri, sema, "veri", tursuz=("olcu", "calismalar", "ozet", "etkisizlik", "kaynak"))
    oranlar = tanim.get("oran_olculeri") or []
    olculer = (sema.get("olcu") or {}).get("secenekler") or []
    olcu = str(veri.get("olcu") or "").strip().upper()
    if olcu not in olculer:
        out.append(("olcu", "veri.olcu %s olmalı" % "|".join(olculer)))
        olcu = ""
    oran = olcu in oranlar
    log = veri["log_olcek"] if isinstance(veri.get("log_olcek"), bool) else oran
    etkisizlik = _sayi(veri.get("etkisizlik"))
    if veri.get("etkisizlik") is not None and etkisizlik is None:
        out.append(("etkisizlik", "veri.etkisizlik sayı olmalı"))
    if etkisizlik is None:
        etkisizlik = 1.0 if (oran or (not olcu and log)) else 0.0
    if log and etkisizlik <= 0:
        out.append(("etkisizlik", "logaritmik eksende etkisizlik sıfırdan büyük olmalı; 1 alındı"))

    def uclu(x, yer):
        etki, alt, ust = _sayi(x.get("etki")), _sayi(x.get("alt")), _sayi(x.get("ust"))
        if etki is None or alt is None or ust is None:
            out.append(("sayi", "%s: etki, alt ve ust sayı olmalı (ondalık nokta ile, ör. 0.75); satır çizilmedi" % yer))
            return False
        if log and (etki <= 0 or alt <= 0 or ust <= 0):
            out.append(("log", "%s: logaritmik eksende değerler sıfırdan büyük olmalı; satır çizilmedi" % yer))
            return False
        if not alt <= etki <= ust:
            out.append(("sira", "%s: alt ≤ etki ≤ ust olmalı (alt %s, etki %s, ust %s); satır çizilmedi" % (yer, alt, etki, ust)))
            return False
        return True

    calismalar = veri.get("calismalar")
    oge = (sema.get("calismalar") or {}).get("oge") or {}
    gecerli, agirlikli = 0, 0
    if not isinstance(calismalar, list):
        out.append(("calisma-yok", "veri.calismalar bir liste olmalı: [{ad, etki, alt, ust, agirlik?}]"))
        calismalar = None
    for i, x in enumerate(calismalar or [], 1):
        yer = "%d. çalışma" % i
        if not isinstance(x, dict):
            out.append(("calisma", "%s: {ad, etki, alt, ust} olmalı; satır çizilmedi" % yer))
            continue
        out += [(k, m) for k, m in _sema_uyarilari(x, oge, yer) if k == "alan"]
        if not str(x.get("ad") if x.get("ad") is not None else "").strip():
            out.append(("ad", "%s: ad yok" % yer))
        if not uclu(x, yer):
            continue
        gecerli += 1
        if x.get("agirlik") is not None:
            a = _sayi(x.get("agirlik"))
            if a is None or a <= 0:
                out.append(("agirlik", "%s: agirlik sıfırdan büyük bir sayı olmalı" % yer))
            else:
                agirlikli += 1
    if calismalar is not None and not gecerli:
        out.append(("calisma-yok", "çizilecek çalışma yok; orman grafiği boş çizildi"))
    en_cok = tanim.get("en_cok_calisma") or 15
    if gecerli > en_cok:
        out.append(("cok-calisma", "%d çalışma var; %d'ten çoğu okunaklı çizilemez (satırlar sıkışır). Çalışmaları alt gruplara böl "
                    "ya da en önemlilerini göster" % (gecerli, en_cok)))
    if 0 < agirlikli < gecerli:
        out.append(("agirlik-eksik", "agirlik bazı çalışmalarda yok; kareler eşit çizildi (ya hepsine yaz ya hiçbirine)"))
    ozet = veri.get("ozet")
    if ozet is not None:
        if not isinstance(ozet, dict):
            out.append(("ozet", "veri.ozet {etki, alt, ust, etiket?} olmalı; elmas çizilmedi"))
        else:
            out += [(k, m) for k, m in _sema_uyarilari(ozet, (sema.get("ozet") or {}).get("alanlar") or {}, "ozet") if k == "alan"]
            uclu(ozet, "ozet")
    kaynak = veri.get("kaynak")
    if kaynak is not None:
        k = kaynak if isinstance(kaynak, dict) else {}
        out += [(kod, m) for kod, m in _sema_uyarilari(k, (sema.get("kaynak") or {}).get("alanlar") or {}, "kaynak") if kod == "alan"]
        sayfa = _sayi(k.get("sayfa"))
        makale = str(k.get("makale") if k.get("makale") is not None else "").strip()
        if not (makale and sayfa is not None and sayfa >= 1 and sayfa == int(sayfa)):
            out.append(("kaynak", "veri.kaynak {makale, sayfa} olmalı (sayfa 1 ya da büyük tam sayı); grafik taslak notuyla çizildi"))
    return out


_KAVRAM_DENETCILERI = {"orman-grafigi": orman_grafigi_kodlari}
# Kavramsal şablonda anlamı olmayan draw alanları (anatomik şablonun alanları).
_ANATOMIK_ALANLAR = ("variant", "labels", "highlight", "probe", "isaretle", "etiket_surukle")


def kavram_uyarilari(c, yer):
    """Kavramsal şablonlu draw komutunun uyarıları (şablon kavramsal değilse boş liste)."""
    ad = c.get("template")
    tanim = kavram_sablonu(ad)
    if tanim is None:
        return []
    out = ["%s: %s: %s" % (yer, ad, m) for _, m in _KAVRAM_DENETCILERI.get(ad, lambda v, t: [])(c.get("veri"), tanim)]
    fazla = [k for k in _ANATOMIK_ALANLAR if c.get(k) not in (None, False)]
    if fazla:
        out.append("%s: %s kavramsal şablondur; bu alanlar yalnız anatomik şablonda çalışır, yok sayıldı: %s"
                   % (yer, ad, ", ".join(fazla)))
    return out


def kavram_kaynagini_bagla(c, makaleler, sil=True, yer="çizim"):
    """Kaynak kuralı (program hâli): kavramsal şablonun veri.kaynak.makale değeri dersin makale listesinde aranır.
    makaleler: {makale kimliği: kısa ad}. Bulunursa veri.kaynak.ad dersin listesindeki kısa adla DOLDURULUR (elle
    yazılan ad geçersizdir: tahtadaki "Kaynak:" satırı yalnız dersin gerçek bir makalesini gösterebilir). Bulunmazsa
    uyarı döner; sil=True ise kaynak komuttan çıkarılır, böylece grafik taslak notuyla çizilir. Komutu yerinde
    değiştirir (tahta aracındaki video kimliği çözümü gibi). Döner: uyarılar."""
    if not isinstance(c, dict) or c.get("type") != "draw" or kavram_sablonu(c.get("template")) is None:
        return []
    veri = c.get("veri")
    k = veri.get("kaynak") if isinstance(veri, dict) else None
    if not isinstance(k, dict):
        return []
    makale = str(k.get("makale") if k.get("makale") is not None else "").strip()
    if not makale:
        return []  # eksik kaynak: şema denetimi zaten uyarır, tahta taslak notu yazar
    adlar = {str(i): ad for i, ad in (makaleler or {}).items()}
    if makale in adlar:
        k["ad"] = str(adlar[makale] or makale)
        return []
    if sil:
        veri.pop("kaynak", None)
    else:
        k.pop("ad", None)
    return ["%s: %s: kaynak.makale '%s' bu dersin makaleleri arasında yok (%s)%s" % (
        yer, c.get("template"), makale, "dersin makaleleri: " + ", ".join(sorted(adlar)) if adlar else "derste tanımlı makale yok",
        "; grafik taslak notuyla çizildi" if sil else "")]


def _cizim_denetle(c, yer, sablon_uyarilari=None):
    """Tek bir draw komutu için uyarılar: şablon adları, şekiller, ekle/sil."""
    out = []
    if kavram_sablonu(c.get("template")) is not None:
        out += kavram_uyarilari(c, yer)  # kavramsal şablon: adı tools/sablonlar.json'da aranmaz
    else:
        if sablon_uyarilari:
            out += sablon_uyarilari(c, yer)
        if c.get("veri") is not None:
            out.append("%s: veri yalnız kavramsal şablonda çalışır (%s); yok sayıldı"
                       % (yer, "|".join(kavram_sablonlari()) or "bu sürümde yok"))
    sekiller = sozluk().get("sekiller") or {}
    if not sekiller:
        return out
    ortak = sekil_ortak()
    ortak_tanim = sozluk().get("sekil_ortak") or {}
    sh_liste = c.get("shapes")
    for j, sh in enumerate(sh_liste if isinstance(sh_liste, list) else [], 1):
        if not isinstance(sh, dict):
            continue
        syer = "%s, şekil %d%s" % (yer, j, " (id %s)" % sh["id"] if sh.get("id") else "")
        tur = sh.get("kind")
        if not isinstance(tur, str) or tur not in sekiller:
            out.append("%s: bilinmeyen kind %r (%s); şekil çizilmedi" % (syer, tur, "|".join(sekiller)))
            continue
        gerekli, istege = sekil_alanlari(tur)
        eksik = sorted(gerekli - set(sh))
        fazla = sorted(set(sh) - gerekli - istege - ortak)
        if eksik:
            out.append("%s: %s için eksik alan %s" % (syer, tur, ", ".join(eksik)))
        if fazla:
            out.append("%s: %s bu alanları tanımıyor, yok sayıldı: %s (geçerli: %s)" % (
                syer, tur, ", ".join(fazla), ", ".join(sorted(gerekli | istege | ortak))))
        tanimlar = dict(ortak_tanim)
        tanimlar.update(sekiller[tur].get("alanlar") or {})
        out += _alan_uyarilari(sh, tanimlar, syer, tur)
    # draw'ın kendi alanları
    tanim = (sozluk().get("komutlar") or {}).get("draw") or {}
    out += _alan_uyarilari(c, tanim.get("alanlar") or {}, yer, "draw")
    biri = tanim.get("zorunlu_biri") or []
    if biri and not any(c.get(k) is not None for k in biri):
        out.append("%s: draw için %s alanlarından biri gerekli; boş çizim açıldı" % (yer, ", ".join(biri)))
    if c.get("sil") is not None and not c.get("ekle"):
        out.append("%s: sil yalnız ekle:true ile çalışır; yok sayıldı" % yer)
    if c.get("ekle") and c.get("template"):
        out.append("%s: ekle, template'li draw'da çalışmaz; çizim baştan kuruldu. Şablonun üstüne şekil eklemek için "
                   "ekle:true komutunu template yazmadan gönder" % yer)
    return out


def _komutlar(adim):
    k = (adim or {}).get("komutlar") if isinstance(adim, dict) else None
    return k if isinstance(k, list) else []


def cizim_uyarilari(adimlar, sablon_uyarilari=None):
    """draw komutlarında: şekillerde bilinmeyen tür/alan ya da eksik zorunlu alan; şablonlarda bilinmeyen ad.
    sablon_uyarilari(c, yer): şablon adlarını denetleyen işlev (tools/sablonlar.json'ı tahta-mcp.py okur)."""
    out = []
    try:
        for i, adim in enumerate(adimlar or [], 1):
            for c in _komutlar(adim):
                if isinstance(c, dict) and c.get("type") == "draw":
                    out += _cizim_denetle(c, "adım %d" % i, sablon_uyarilari)
    except Exception as e:  # denetleyici hiçbir zaman komutu düşürmez
        out.append("Çizim denetlenemedi: %s" % e)
    return out


def komut_uyarilari(adimlar):
    """draw dışındaki komutlarda: bilinmeyen komut, eksik zorunlu alan, yanlış türde alan."""
    out = []
    try:
        for i, adim in enumerate(adimlar or [], 1):
            for j, c in enumerate(_komutlar(adim), 1):
                if isinstance(c, dict) and c.get("type") == "draw":
                    continue
                out += _komut_denetle(c, "adım %d, komut %d" % (i, j))
    except Exception as e:
        out.append("Komutlar denetlenemedi: %s" % e)
    return out


# ---- Gereken sürüm ----
def _surum_anahtari(s):
    return tuple(int(x) if x.isdigit() else 0 for x in str(s).split("."))


def gereken_surum(komutlar):
    """Bu komutları eksiksiz çizebilen en eski program sürümü (ör. '4.1.3'); özel bir şey yoksa None.
    Sözlükte 'surum' taşıyan öge (şekil türü, komut alanı, komut, kavramsal şablon) kullanılmışsa o sürüm gerekir."""
    s = sozluk()
    kom, sek = s.get("komutlar") or {}, s.get("sekiller") or {}
    bulunan = []
    for c in komutlar or []:
        if not isinstance(c, dict):
            continue
        t = kom.get(c.get("type")) or {}
        if t.get("surum"):
            bulunan.append(t["surum"])
        for k, v in (t.get("alanlar") or {}).items():
            if v.get("surum") and c.get(k) not in (None, False):
                bulunan.append(v["surum"])
        kv = kavram_sablonu(c.get("template")) if c.get("type") == "draw" else None
        if kv and kv.get("surum"):
            bulunan.append(kv["surum"])
        for sh in c.get("shapes") if isinstance(c.get("shapes"), list) else []:
            st = sek.get(sh.get("kind")) if isinstance(sh, dict) and isinstance(sh.get("kind"), str) else None
            if st and st.get("surum"):
                bulunan.append(st["surum"])
    return max(bulunan, key=_surum_anahtari) if bulunan else None


def ders_komutlari(ders):
    """Ders dosyasındaki (schema/ders.schema.json) bütün tahta komutları."""
    for b in (ders or {}).get("sections") or []:
        for a in (b or {}).get("steps") or []:
            for c in (a or {}).get("board") or []:
                yield c


def ders_gereken_surumu(ders):
    return gereken_surum(ders_komutlari(ders))


def surum_damgala(ders):
    """Ders yeni şekil ya da alan kullanıyorsa gereken_surum alanını yazar, kullanmıyorsa kaldırır; dersi döndürür.
    Tahta komutu saklayan her üretici (sihirbaz, paketleme) kaydetmeden önce bunu çağırmalıdır."""
    g = ders_gereken_surumu(ders)
    if g:
        ders["gereken_surum"] = g
    else:
        ders.pop("gereken_surum", None)
    return ders


# ---- Ders şeması ----
def ders_semasi_komutu():
    """schema/ders.schema.json içindeki $defs/command tanımı, sözlükten üretilmiş hâliyle."""
    s = sozluk()
    ds = s.get("ders_semasi") or {}
    props = {"type": {"enum": komut_adlari()}}
    props.update(ds.get("ortak") or {})
    kosullar = []
    for ad, t in (s.get("komutlar") or {}).items():
        zorunlu = [k for k, v in (t.get("alanlar") or {}).items() if v.get("zorunlu")]
        kosul = {"if": {"properties": {"type": {"const": ad}}}}
        if zorunlu:
            kosul["then"] = {"required": zorunlu}
        elif t.get("zorunlu_biri"):
            kosul["then"] = {"anyOf": [{"required": [k]} for k in t["zorunlu_biri"]]}
        else:
            continue
        kosullar.append(kosul)
    return {"type": "object", "required": ["type"], "description": ds.get("description"),
            "properties": props, "allOf": kosullar}


def main(argv):
    damgala = "--damgala" in argv
    yollar = [a for a in argv[1:] if not a.startswith("--")]
    if len(yollar) != 1:
        print(__doc__)
        return 2
    with open(yollar[0], encoding="utf-8") as f:
        ders = json.load(f)
    adimlar = [{"komutlar": a.get("board") or []} for b in ders.get("sections") or [] for a in b.get("steps") or []]
    uyarilar = cizim_uyarilari(adimlar) + komut_uyarilari(adimlar)
    for u in uyarilar:
        print(u)
    gereken = ders_gereken_surumu(ders)
    print("%d uyarı. Gereken sürüm: %s" % (len(uyarilar), gereken or "yok (her sürüm)"))
    if ders.get("gereken_surum") != gereken:
        if damgala:
            surum_damgala(ders)
            with open(yollar[0], "w", encoding="utf-8") as f:
                json.dump(ders, f, ensure_ascii=False, indent=2)
                f.write("\n")
            print("gereken_surum alanı güncellendi.")
        else:
            print("Dosyadaki gereken_surum: %s. Düzeltmek için: python tools/komut_denetle.py --damgala %s"
                  % (ders.get("gereken_surum") or "yok", yollar[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

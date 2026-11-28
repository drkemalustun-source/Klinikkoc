"""Tahta komutlarının tek denetleyicisi (4.1.3, Aşama 3).

Kaynak: schema/tahta-komutlari.json (komut sözlüğü). Bu modül yalnız UYARIR: hiçbir komutu durdurmaz, değiştirmez.
Sözlük okunamazsa uyarı üretmez (araç süreci çalışmayı sürdürür).

  cizim_uyarilari(adimlar, sablon_uyarilari)  draw komutları: şekiller, şablon adları, ekle/sil
  komut_uyarilari(adimlar)                    öteki komutlar: bilinmeyen tür, eksik zorunlu alan, yanlış türde alan
  gereken_surum(komutlar)                     bu komutları çizebilen en eski program sürümü (yoksa None)
  ders_gereken_surumu(ders)                   bir dersin bütün adımları için aynısı
  ders_semasi_komutu()                        schema/ders.schema.json içindeki $defs/command'ın sözlükten üretilmiş hâli

Komut satırı:  python tools/komut_denetle.py <ders.json>             dersin tahta komutlarını denetler, gereken sürümü söyler
               python tools/komut_denetle.py --damgala <ders.json>   gereken_surum alanını dosyaya yazar (gerekmiyorsa kaldırır)
"""
import json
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


def _cizim_denetle(c, yer, sablon_uyarilari=None):
    """Tek bir draw komutu için uyarılar: şablon adları, şekiller, ekle/sil."""
    out = []
    if sablon_uyarilari:
        out += sablon_uyarilari(c, yer)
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
    Sözlükte 'surum' taşıyan öge (şekil türü, komut alanı, komut) kullanılmışsa o sürüm gerekir."""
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

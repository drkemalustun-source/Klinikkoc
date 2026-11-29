"""Canlı anlatımı ders bölümü olarak kaydetme (4.1.3, Aşama 5). Yalnız öğretmen sürümünde bulunur.

  1. Anlatım günlüğü: araç süreci (tools/tahta-mcp.py), tahtada BAŞARIYLA BİTEN her `tahta` çağrısını buraya yazar
     (adımlar, hedef, ders, bölüm). Günlük veri klasöründe durur:  <veri>/anlatim-gunlugu/<ders>.json
     Hiçbir pakete, arşive ya da depoya girmez; öğrencinin sözünü içermez (yalnız eğitmenin tahtaya gönderdikleri).
  2. Çeviri: seçilen çağrılar bir ders bölümüne çevrilir (anlat -> say, komutlar -> board).
  3. Denetim: komutlar komut sözlüğünden geçer; görsel kimlikleri derste tanımlı olmalıdır; bölümde gömülü görsel
     verisi ya da bu bilgisayara özgü dosya yolu olamaz; oynatıcının yapamadığı canlı tahta özellikleri adım adım
     "yalnız canlı" diye işaretlenir (öğretmen önizlemede görür).
  4. Kopya denetimi: bölümün metni, paylaşılmayan bir nottan ya da makalenin metninden uzun bir parçayı aynen
     içeriyorsa bulunur (paketlemeyi sihirbaz durdurur).

Bölümü taslağa yazan ve pakete koyan tools/sihirbaz.py'dir (öneri -> öğretmen onayı -> bolumler -> ders.json).
Kaydedilen bölümün hazır sesi yoktur; oynatıcı tarayıcı sesiyle okur. Yalnız Python'un kendi kitaplığını kullanır.
"""
import copy
import os
import re
import time

import depo_json
import komut_denetle
import veri_yeri

SURUM = 1
EN_COK_KAYIT = 200          # ders başına günlükte tutulan en çok çağrı (eskiler düşer)
OMUR_SN = 30 * 24 * 3600    # bundan eski çağrılar günlükten düşer
DERSSIZ = "_derssiz"
KOPYA_SOZCUK = 10           # bu kadar sözcük art arda aynıysa "aynen alınmış" sayılır
EN_UZUN_YAZI = 6000         # tek bir yazı alanı bundan uzunsa (gömülü veri olabilir) bölüm kabul edilmez
EN_UZUN_KAYNAK = 120        # kaynak etiketi (📄 düğmesinin yazısı) kısa bir künyedir; bundan uzunu kabul edilmez


# ---------- 1. Anlatım günlüğü ----------
def gunluk_klasoru():
    return os.path.join(veri_yeri.veri_kok(), "anlatim-gunlugu")


def _dosya_adi(ders):
    ders = str(ders or "")
    return ders if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}", ders) else DERSSIZ


def gunluk_yolu(ders):
    return os.path.join(gunluk_klasoru(), _dosya_adi(ders) + ".json")


def gunluge_yaz(ders, adimlar, hedef=None, bolum=None, araya_girdi=False):
    """Tahtada biten bir tahta çağrısını günlüğe ekler; kaydın sıra numarasını döndürür."""
    simdi = time.time()
    sira = []

    def ekle(g):
        g = g if isinstance(g, dict) else {}
        kayitlar = [k for k in g.get("kayitlar") or [] if isinstance(k, dict) and simdi - float(k.get("t") or 0) <= OMUR_SN]
        n = int(g.get("sayac") or 0) + 1
        kayit = {"sira": n, "t": simdi, "saat": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(simdi)),
                 "ders": ders or None, "adimlar": copy.deepcopy(adimlar)}
        if hedef:
            kayit["hedef"] = list(hedef)
        if bolum is not None:
            kayit["bolum"] = bolum
        if araya_girdi:
            kayit["araya_girdi"] = True  # öğrencinin sorusuna araya giren cevap (dersin akışından değil)
        kayitlar.append(kayit)
        sira.append(n)
        return {"surum": SURUM, "sayac": n, "kayitlar": kayitlar[-EN_COK_KAYIT:]}

    depo_json.guncelle(gunluk_yolu(ders), ekle, varsayilan={})
    return sira[0]


def gunluk(ders):
    """Dersin günlüğündeki çağrılar (eskiden yeniye)."""
    g = depo_json.oku(gunluk_yolu(ders), {}) or {}
    return [k for k in (g.get("kayitlar") or []) if isinstance(k, dict)] if isinstance(g, dict) else []


def gunluk_ozeti(kayitlar):
    """Seçim için kısa döküm: her çağrının sırası, saati, bölümü, hedefi, adım sayısı ve ilk cümlesi."""
    out = []
    for k in kayitlar:
        adimlar = [a for a in k.get("adimlar") or [] if isinstance(a, dict)]
        ilk = next((str(a.get("anlat")).strip() for a in adimlar if a.get("anlat")), "")
        o = {"sira": k.get("sira"), "saat": k.get("saat"), "adim": len(adimlar), "ilk_cumle": ilk[:120]}
        for a in ("bolum", "hedef", "araya_girdi"):
            if k.get(a):
                o[a] = k[a]
        out.append(o)
    return out


# ---------- 2. Çeviri: canlı adım -> bölüm adımı ----------
def _komutlar(adim):
    k = adim.get("komutlar") if isinstance(adim, dict) else None
    return [c for c in k if isinstance(c, dict)] if isinstance(k, list) else []


def cevir(kayitlar):
    """Günlük kayıtlarını (seçilen sırayla) bölüm adımlarına çevirir: anlat -> say, komutlar -> board, bekle -> pauseAfter.
    plan komutu (tahtadaki bölüm sayacı) bir görünüm bilgisidir, bölüme girmez. Adım kimlikleri a1, a2, ... olur."""
    adimlar = []
    for k in kayitlar:
        for a in k.get("adimlar") or []:
            if not isinstance(a, dict):
                continue
            adim = {"id": "a%d" % (len(adimlar) + 1)}
            if isinstance(a.get("anlat"), str) and a["anlat"].strip():
                adim["say"] = a["anlat"].strip()
            board = [copy.deepcopy(c) for c in _komutlar(a) if c.get("type") != "plan"]
            if board:
                adim["board"] = board
            if not adim.get("say") and isinstance(a.get("bekle"), (int, float)) and not isinstance(a.get("bekle"), bool):
                adim["pauseAfter"] = max(0, min(15, a["bekle"]))
            if len(adim) > 1:
                adimlar.append(adim)
    return adimlar


# ---------- 3. Denetim ----------
def canli_ozellikleri(adim):
    """Adımda oynatıcının yapamadığı canlı tahta özellikleri (boş liste: yok). Öğretmen önizlemede görür."""
    out = []
    for c in adim.get("board") or []:
        if not isinstance(c, dict):
            continue
        tur = c.get("type")
        if tur == "draw":
            if c.get("gecis"):
                out.append("Çizim canlandırması (gecis): oynatıcı canlandırmanın bitmesini beklemeden sürer.")
            if c.get("isaretle"):
                out.append("Çizimde işaretleme sorusu (isaretle): oynatıcıda cevaplanamaz, çizim soru olmadan görünür.")
            if c.get("etiket_surukle"):
                out.append("Etiket sürükleme (etiket_surukle): oynatıcıda çalışmaz, çizim etkinlik olmadan görünür.")
        elif tur == "table":
            hucreler = [h for satir in (c.get("rows") or []) if isinstance(satir, list) for h in satir]
            if any(str(h).strip() == "?" for h in hucreler):
                out.append("Tabloda '?' hücresi: oynatıcıda hücrenin cevabı açılmaz.")
        elif tur == "video" and c.get("oynat") is not False and c.get("bekle") is not False:
            out.append("Video bitince anlatım: oynatıcı videonun bitmesini beklemez, anlatım videonun üstüne başlar.")
    return list(dict.fromkeys(out))


def _yazilar(x, kaynaksiz=False):
    """Bir adımdaki (ya da komuttaki) bütün yazı değerleri. kaynaksiz: 'kaynak' komutlarının yazıları alınmaz
    (künye ve DOI bölümde olabilir; kopya ve yayın izi denetimine girmez)."""
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        if kaynaksiz and x.get("type") == "kaynak":
            return
        for v in x.values():
            yield from _yazilar(v, kaynaksiz)
    elif isinstance(x, list):
        for v in x:
            yield from _yazilar(v, kaynaksiz)


def bolum_metni(adimlar, kaynaksiz=True):
    """Bölümün öğrenciye görünen ya da okunan bütün metni (say, tahta yazıları, şekil yazıları), tek yazı olarak."""
    return " \n".join(s for a in adimlar or [] if isinstance(a, dict)
                      for s in _yazilar({k: a.get(k) for k in ("say", "board", "question", "sourceRef")}, kaynaksiz))


def kaynak_etiketleri(adimlar):
    """Bölümdeki 'kaynak' komutlarının yazıları (📄 düğmesinin öğrenciye görünen etiketi ve komutun öteki yazı
    alanları), sırasıyla. Etiket künyedir ama öğrenciye göründüğü için kopya denetimine ayrıca girer."""
    return [s for a in adimlar or [] if isinstance(a, dict) for c in a.get("board") or []
            if isinstance(c, dict) and c.get("type") == "kaynak"
            for k, v in c.items() if k != "type" for s in _yazilar(v)]


def gorsel_kimlikleri(adimlar):
    """Bölümün gösterdiği görsellerin kimlikleri (image, compare sütunları), ilk geçiş sırasıyla."""
    out = []
    for a in adimlar or []:
        for c in (a.get("board") or []) if isinstance(a, dict) else []:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "image" and c.get("asset"):
                out.append(str(c["asset"]))
            if c.get("type") == "compare":
                out += [str(col["asset"]) for col in c.get("columns") or [] if isinstance(col, dict) and col.get("asset")]
    return list(dict.fromkeys(out))


def bolum_denetle(adimlar, gorseller=None, sablon_uyarilari=None):
    """Bölüm adımlarını denetler. Döner: {"hatalar": [...], "uyarilar": [...], "canli": {adım kimliği: [neden]}}.
    hatalar: bölüm bu hâliyle kaydedilemez / pakete giremez. uyarilar: komut sözlüğünün uyarıları (çizim eksik
    görünebilir). gorseller: derste tanımlı görsel kimlikleri (None: denetlenmez)."""
    hatalar, canli = [], {}
    adimlar = [a for a in adimlar or [] if isinstance(a, dict)]
    if not adimlar:
        hatalar.append("Bölümde adım yok.")
    idler = [a.get("id") for a in adimlar]
    if len(set(idler)) != len(idler) or not all(isinstance(i, str) and i for i in idler):
        hatalar.append("Adım kimlikleri eksik ya da yineleniyor.")
    for a in adimlar:
        ozellik = canli_ozellikleri(a)
        if ozellik:
            canli[a.get("id")] = ozellik
        for c in a.get("board") or []:
            if isinstance(c, dict) and c.get("type") == "video" and c.get("src") and not re.match(r"https?://", str(c["src"])):
                hatalar.append("Adım %s: video bu bilgisayardaki bir dosya yolunu taşıyor; ders videosunu kimliğiyle "
                               "(video) ya da YouTube bağlantısıyla gösterin." % a.get("id"))
        uzun = [s for s in kaynak_etiketleri([a]) if len(s) > EN_UZUN_KAYNAK]
        if uzun:
            hatalar.append("Adım %s: kaynak etiketi çok uzun (%d karakter; en çok %d). Etikete yalnız kısa künye yazılır "
                           "(ör. 'Su ve ark. 2010, s. 8'); makalenin ya da notun cümlesi etikete yazılmaz."
                           % (a.get("id"), max(len(s) for s in uzun), EN_UZUN_KAYNAK))
        for s in _yazilar({k: a.get(k) for k in ("say", "board")}):
            if s.lstrip().lower().startswith("data:") or len(s) > EN_UZUN_YAZI:
                hatalar.append("Adım %s: gömülü veri ya da çok uzun bir yazı var; bölümde görselin kendisi değil, yalnız "
                               "kimliği bulunur." % a.get("id"))
                break
    if gorseller is not None:
        yok = [g for g in gorsel_kimlikleri(adimlar) if g not in gorseller]
        if yok:
            hatalar.append("Bu görseller derste tanımlı değil: %s. Önce görseli derse ekleyin (makale şekli için "
                           "makale_sekli_ekle)." % ", ".join(yok))
    canli_adimlar = [{"komutlar": a.get("board") or []} for a in adimlar]
    uyarilar = komut_denetle.cizim_uyarilari(canli_adimlar, sablon_uyarilari) + komut_denetle.komut_uyarilari(canli_adimlar)
    return {"hatalar": hatalar, "uyarilar": uyarilar, "canli": canli}


# ---------- 4. Kopya denetimi ----------
def _sozcukler(metin):
    return re.findall(r"[^\W_]+", str(metin or "").lower())


def dizi_kumesi(metin, n=KOPYA_SOZCUK):
    """Kaynak metnin n sözcüklük bütün dizileri (kopya aramak için)."""
    s = _sozcukler(metin)
    return {tuple(s[i:i + n]) for i in range(len(s) - n + 1)}


def ortak_parca(metin, kaynak_dizileri, n=KOPYA_SOZCUK, haric=None):
    """metin, kaynağın n sözcüklük bir dizisini aynen içeriyorsa o parça (yazı); içermiyorsa None.
    haric: sayılmayacak diziler (ör. makalenin künyesi: başlığı pakette zaten vardır)."""
    if not kaynak_dizileri:
        return None
    s = _sozcukler(metin)
    for i in range(len(s) - n + 1):
        d = tuple(s[i:i + n])
        if d in kaynak_dizileri and not (haric and d in haric):
            return " ".join(d)
    return None

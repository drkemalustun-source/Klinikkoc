"""Canlı anlatımı ders bölümü olarak kaydetme (4.1.3, Aşama 5). Yalnız öğretmen sürümünde bulunur.

  1. Anlatım günlüğü: araç süreci (tools/tahta-mcp.py), tahtada BAŞARIYLA BİTEN her `tahta` çağrısını buraya yazar
     (adımlar, hedef, ders, bölüm). Günlük veri klasöründe durur:  <veri>/anlatim-gunlugu/<ders>.json
     Hiçbir pakete, arşive ya da depoya girmez; öğrencinin sözünü içermez (yalnız eğitmenin tahtaya gönderdikleri).
  2. Çeviri: seçilen çağrılar bir ders bölümüne çevrilir (anlat -> say, komutlar -> board).
  3. Denetim: komutlar komut sözlüğünden geçer; görsel kimlikleri derste tanımlı olmalıdır; bölümde gömülü görsel
     verisi ya da bu bilgisayara özgü dosya yolu olamaz; oynatıcının yapamadığı canlı tahta özellikleri adım adım
     "yalnız canlı" diye işaretlenir (öğretmen önizlemede görür).
  4. Kopya denetimi: bölümün metni, paylaşılmayan bir nottan ya da makalenin metninden uzun bir parçayı aynen
     içeriyorsa bulunur. Öğretmen böyle bir bölümü kendi bilgisayarında kullanır; sihirbaz onu hiçbir pakete koymaz.

Bölümü taslağa yazan ve pakete koyan tools/sihirbaz.py'dir (öneri -> öğretmen onayı -> bolumler -> ders.json).
Kaydedilen bölümün hazır sesi yoktur; oynatıcı tarayıcı sesiyle okur. Yalnız Python'un kendi kitaplığını kullanır.
"""
import copy
import os
import re
import time
import unicodedata

import depo_json
import komut_denetle
import veri_yeri

SURUM = 1
EN_COK_KAYIT = 200          # ders başına günlükte tutulan en çok çağrı (eskiler düşer)
OMUR_SN = 30 * 24 * 3600    # bundan eski çağrılar günlükten düşer
DERSSIZ = "_derssiz"
KOPYA_SOZCUK = 10           # bu kadar sözcük art arda aynıysa "aynen alınmış" sayılır
PARCA_SOZCUK = 5            # parçalı alıntı: en az bu kadar sözcük art arda aynı olan parçalar sayılır
PARCA_TOPLAM = 20           # bir adımda bu parçaların kapladığı sözcük sayısı buna ulaşırsa "parçalı alıntı" sayılır
EN_UZUN_YAZI = 6000         # tek bir yazı alanı bundan uzunsa (gömülü veri olabilir) bölüm kabul edilmez
EN_UZUN_KAYNAK = 120        # kaynak etiketi (📄 düğmesinin yazısı) kısa bir künyedir; bundan uzunu pakete girmez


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


def _yazilar(x):
    """Bir adımdaki (ya da komuttaki) bütün yazı değerleri, alan ayırt etmeden (gömülü veri ve uzunluk taraması için)."""
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _yazilar(v)
    elif isinstance(x, list):
        for v in x:
            yield from _yazilar(v)


# Komutların ve soruların YAPI alanları: tahtada yazı olarak okunmazlar (tür, kimlik, renk, şablon ve parça adı,
# dosya ve bağlantı, hedef kimliği...). Bu listede OLMAYAN her alan okunan yazı sayılır: yeni bir alan eklenip burada
# sınıflanmazsa denetimden kaçmaz, yalnız okunan metne katılır (tools/testler: sözlükteki her alan sınıflanmış olmalı).
YAPI_ALANLARI = frozenset((
    "type", "kind", "id", "cue", "anchor", "align", "color", "fill", "stroke", "style", "shape", "direction", "state",
    "parent", "path", "template", "variant", "asset", "viewBox", "d", "labels", "highlight", "region", "sil", "video",
    "src", "youtube", "eylem", "makale", "olcu", "aktif", "goal", "goals", "bloom", "basis", "misconception", "targets"))
# Okunan yazı alanları (belge niteliğinde; sınıflama testi bu iki listeyi birlikte kullanır).
OKUNAN_ALANLAR = frozenset((
    "say", "text", "subtitle", "title", "items", "term", "definition", "caption", "label", "headers", "rows", "secenekler",
    "sutun_secenekleri", "dogru", "nodes", "columns", "credit", "bolumler", "baslik", "ad", "etiket", "sol_etiket",
    "sag_etiket", "prompt", "options", "explanation", "why", "scenario", "hints", "rubric", "criterion", "modelAnswer",
    "review", "sourceRef", "isaretle", "etiket_surukle", "shapes", "veri", "calismalar", "ozet", "kaynak", "board",
    "question"))


# Anatomik şablonun etiketleri (draw.labels): parça adı ("kron") ya da {part, text, side, color}. Tahta etiketin yazısını
# (text; yoksa parçanın kendi adını) öğrenciye gösterir (js/anatomi.js: lab.text || pr.ad): text okunan yazıdır; parça
# adı, yan ve renk yapı alanıdır (son denetim Ö2).
_ETIKET_OKUNAN = frozenset(("text",))


def _ayir(x, okunan, yapi, kaynaksiz, alan=None):
    if alan == "labels" and isinstance(x, (dict, list)):
        for v in (x if isinstance(x, list) else [x]):
            if isinstance(v, dict):
                for k, y in v.items():
                    if k in _ETIKET_OKUNAN:
                        _ayir(y, okunan, yapi, kaynaksiz, k)
                    else:
                        yapi.extend(_yazilar(y))
            else:
                yapi.extend(_yazilar(v))
        return
    if isinstance(x, str):
        (yapi if alan in YAPI_ALANLARI else okunan).append(x)
    elif isinstance(x, (int, float)) and not isinstance(x, bool):
        if alan == "text":  # şekil yazısı sayı olabilir (ör. bir alıntının içindeki "40")
            okunan.append(str(x))
    elif isinstance(x, dict):
        if alan in YAPI_ALANLARI:
            yapi.extend(_yazilar(x))
            return
        kaynak_mi = x.get("type") == "kaynak"
        for k, v in x.items():
            if kaynak_mi and kaynaksiz and k not in YAPI_ALANLARI:
                continue
            _ayir(v, okunan, yapi, kaynaksiz, k)
    elif isinstance(x, list):
        for v in x:
            _ayir(v, okunan, yapi, kaynaksiz, alan)


def okunan_yazilar(x, kaynaksiz=False):
    """Bir adımın (ya da komutun) öğrenciye görünen ya da okunan yazıları, OKUMA SIRASIYLA ve ayrı ayrı: say, tahta
    yazıları, şekil ve kutu yazıları, etiketler, başlıklar, maddeler, tablo hücreleri, kavramsal şablonun veri
    etiketleri, soru metinleri. Yapı alanları (type, kind, id, renk, şablon adı...) alınmaz: araya girip art arda gelen
    yazı parçalarını birbirinden koparmasınlar. kaynaksiz: 'kaynak' komutunun etiketi alınmaz."""
    okunan = []
    _ayir(x, okunan, [], kaynaksiz)
    return okunan


def yapi_yazilari(x):
    """Yapı alanlarındaki yazılar (kimlik, şablon adı...). Öğrenciye görünmezler ama dosyada dururlar: her biri kopya
    denetiminden tek başına geçer."""
    yapi = []
    _ayir(x, [], yapi, False)
    return yapi


_OZET_ALANLARI = ("say", "board", "question", "sourceRef")


def _adim_ozeti(a):
    return {k: a.get(k) for k in _OZET_ALANLARI}


def bolum_metni(adimlar, kaynaksiz=True):
    """Bölümün öğrenciye görünen ya da okunan bütün metni (say, tahta yazıları, şekil yazıları), okuma sırasıyla tek
    yazı olarak. kaynaksiz: 'kaynak' komutlarının etiketi alınmaz (künye, DOI ve yayınevi adı etikette olağandır; yayın
    izi denetimi bu metinle yapılır)."""
    return " \n".join(s for a in adimlar or [] if isinstance(a, dict) for s in okunan_yazilar(_adim_ozeti(a), kaynaksiz))


def denetim_metinleri(adimlar, *ekler):
    """Kopya denetiminin baktığı metinler. ekler: bölümün ya da çizimin başlığı, tarifi gibi ek okunan yazılar.
      izsiz    kaynak etiketleri dışındaki okunan metin (yayın izi denetimi)
      tam      okunan bütün metin, okuma sırasıyla tek yazı (şekillere, maddelere bölünmüş alıntı yeniden birleşir)
      adimlar  her adımın okunan metni (parçalı alıntı adım adım sayılır)
      yapi     yapı alanlarındaki yazılar (her biri tek başına aranır)"""
    adimlar = [a for a in adimlar or [] if isinstance(a, dict)]
    ek = [str(e) for e in ekler if str(e or "").strip()]
    adim_metinleri = [" \n".join(okunan_yazilar(_adim_ozeti(a))) for a in adimlar]
    # Adımın öteki alanları (kimlik, basis, pauseAfter...) pakete aynen girer: her yazısı tek başına aranır (son denetim
    # S10: elle yazılmış dersin "basis" alanında not cümlesi).
    oteki = [s for a in adimlar for k, v in a.items() if k not in _OZET_ALANLARI for s in _yazilar(v)]
    return {"izsiz": " \n".join(ek + [bolum_metni(adimlar)]), "tam": " \n".join(ek + adim_metinleri),
            "adimlar": ek + adim_metinleri, "yapi": [s for a in adimlar for s in yapi_yazilari(_adim_ozeti(a))] + oteki}


def kaynak_etiketleri(adimlar):
    """Bölümdeki 'kaynak' komutlarının yazıları (📄 düğmesinin öğrenciye görünen etiketi ve komutun öteki yazı
    alanları), sırasıyla. Etiket künyedir ama öğrenciye göründüğü için kopya denetimine ayrıca girer."""
    return [s for a in adimlar or [] if isinstance(a, dict) for c in a.get("board") or []
            if isinstance(c, dict) and c.get("type") == "kaynak"
            for k, v in c.items() if k != "type" for s in _yazilar(v)]


def uzun_kaynak_etiketi(adimlar):
    """Bölümdeki en uzun kaynak etiketinin karakter sayısı, EN_UZUN_KAYNAK'ı aşıyorsa; aşmıyorsa 0. Kısa künye her
    pakete girer; daha uzun etiketli bölüm yalnız öğretmenin bilgisayarında kalır (tools/sihirbaz.py)."""
    en = max((len(s) for s in kaynak_etiketleri(adimlar)), default=0)
    return en if en > EN_UZUN_KAYNAK else 0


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
def _hafif_bicim(metin):
    """NFKC (ayrışık harf birleşir, ﬁ/ﬂ açılır), biçim karakterleri (yumuşak tire, sıfır genişlikli boşluk ve
    birleştirici) silinir, küçük harf ("İ" -> "i"), tek başına kalan birleşen işaret (ör. "i" + U+0307) silinir."""
    s = unicodedata.normalize("NFKC", str(metin or ""))
    if s.isascii():
        return s.lower()
    s = "".join(c for c in s if unicodedata.category(c) != "Cf").replace("İ", "i").lower()
    return "".join(c for c in s if not unicodedata.combining(c))


def _katla(sozcuk):
    """Türkçe I/İ/ı/i tek harfe ("i") iner, sonra casefold (sözcük _hafif_bicim'den geçmiş olmalı)."""
    return sozcuk.replace("ı", "i").casefold()


def _sozcuk_ciftleri(metin):
    """[(karşılaştırılan biçim, gösterilen biçim)]: kopya denetiminde iki taraf (kaynak ve denetlenen yazı) aynı biçime
    indirilir (son denetim Ö3): Unicode NFKC, biçim karakterleri silinir, Türkçe I/İ/ı/i tek harfe iner, casefold. Böylece
    Türkçe kuralıyla da Python'un upper()'ıyla da büyük harfe çevrilmiş yazı, ayrışık harfli (NFD) kaynak ya da kopya,
    İngilizce büyük harfli yazı ("IMPLANT") kaynakla eşleşir. Boşluk ve noktalama sözcüklere ayırırken düşer.
    Gösterilen biçim (öğretmene bildirimde) yazının küçük harfli hâlidir."""
    return [(_katla(w), w) for w in re.findall(r"[^\W_]+", _hafif_bicim(metin))]


def _sozcukler(metin):
    return [k for k, _ in _sozcuk_ciftleri(metin)]


def dizi_kumesi(metin, n=KOPYA_SOZCUK):
    """Kaynak metnin n sözcüklük bütün dizileri (kopya aramak için)."""
    s = _sozcukler(metin)
    return {tuple(s[i:i + n]) for i in range(len(s) - n + 1)}


def ortak_parca(metin, kaynak_dizileri, n=KOPYA_SOZCUK, haric=None):
    """metin, kaynağın n sözcüklük bir dizisini aynen içeriyorsa o parça (yazı); içermiyorsa None.
    haric: sayılmayacak diziler (ör. makalenin künyesi: başlığı pakette zaten vardır)."""
    if not kaynak_dizileri:
        return None
    c = _sozcuk_ciftleri(metin)
    s = [k for k, _ in c]
    for i in range(len(s) - n + 1):
        d = tuple(s[i:i + n])
        if d in kaynak_dizileri and not (haric and d in haric):
            return " ".join(g for _, g in c[i:i + n])
    return None


def parcali_ortusme(metin, kaynak_dizileri, n=PARCA_SOZCUK, haric=None, hepsi=False):
    """Metnin, kaynakla en az n sözcük art arda aynı olan parçalarının kapladığı toplam sözcük sayısı ve ilk parça.
    Alıntı şekillere bölünüp sırası karıştırılsa ya da araya başka yazı girse de parçalar tek tek bulunur.
    Toplamda yalnız en az üç harfli sözcükler sayılır: sayı ve kısaltma dizileri (ör. "IL-1β, IL-6, IL-12", "PD 5 mm")
    kaynakla aynı diye alıntı sayılmasın. Döner: (toplam sözcük, ilk parça ya da None)."""
    if not kaynak_dizileri:
        return 0, None
    c = _sozcuk_ciftleri(metin)
    s = [k for k, _ in c]
    kapli = [False] * len(s)
    ilk = None
    for i in range(len(s) - n + 1):
        d = tuple(s[i:i + n])
        if d in kaynak_dizileri and not (haric and d in haric):
            if ilk is None:
                ilk = " ".join(g for _, g in c[i:i + n])
            kapli[i:i + n] = [True] * n
    if hepsi:  # bütün sözcükler (ders düzeyindeki toplam için: bkz. sihirbaz.bolunmus_alintilar)
        return sum(kapli), ilk
    return sum(1 for k, w in zip(kapli, s) if k and len(w) >= 3 and not w.isdigit()), ilk

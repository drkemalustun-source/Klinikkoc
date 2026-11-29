#!/usr/bin/env python3
"""Açık depoya yüklemeden önce güvenlik denetimi: özel içerik yanlışlıkla yayımlanmasın.

  python tools/yayin_denetimi.py          denetler; sorun varsa çıkış kodu 1
  python tools/yayin_denetimi.py --kanca  bu depoya git "pre-commit" kancası kurar: her commit'ten
                                          önce denetim kendiliğinden çalışır, sorun varsa commit durur

Engellenenler:
  - fakülteye özel dersler (ders.json "distribution": "faculty" ya da egitmen.json "dagitim": "fakulte")
  - fakülteye özel ya da denetimden geçmeyen vaka kartları
  - öğrenci kayıtları (kayitlar/), özel klasör (ozel/), arama dizini ve modeller
  - makale bulucunun öğrenci bilgisayarında ürettiği makale metinleri (lessons/<ders>/makale-metin/)
  - lisansı belirtilmemiş ders ve kaynak bilgisi olmayan ders görselleri
  - ders hazırlamanın bu bilgisayarda kalan verisi: sihirbaz taslakları, anlatım günlüğü, sihirbazın kurduğu ders
  - makaleden kesilen görsel dosyaları ve ders dosyasına gömülmüş görsel verisi
  - 20 MB'tan büyük dosyalar
Git yoksa klasördeki bütün dosyalara, git varsa yalnız depoya girecek dosyalara bakılır.
"""
import fnmatch
import glob
import re
import os
import subprocess
import sys

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KOK, "tools"))
import vaka_denetle  # noqa: E402


def _metin_yaz(yol, metin, **ek):
    with open(yol, "w", encoding="utf-8", **ek) as f:
        f.write(metin)


def _metin_oku(yol):
    """Dosyayı okuyup hemen kapatır (açık kalan dosya Windows'ta kilitlenmeye yol açar)."""
    with open(yol, encoding="utf-8") as f:
        return f.read()


from depo_json import oku_kati as _json_oku  # noqa: E402  (tek okuyucu: dosya yoksa ya da bozuksa hata)


YASAK_KLASORLER = ("kayitlar/", "ozel/", ".dizin/", ".modeller/", ".ses-ortami/", ".python/", "tools/.sesler/")
EN_BUYUK = 20 * 1024 * 1024


def _gitignore_kurallari():
    """.gitignore satırlarını basit kurallara çevirir (git yokken, ör. zip ile dağıtılan kopyada kullanılır)."""
    kurallar = []
    try:
        with open(os.path.join(KOK, ".gitignore"), encoding="utf-8") as f:
            satirlar = f.read().splitlines()
    except OSError:
        return kurallar
    for x in satirlar:
        x = x.strip()
        if not x or x.startswith("#") or x.startswith("!"):
            continue
        klasor = x.endswith("/")
        x = x.rstrip("/")
        kurallar.append((x.lstrip("/"), klasor, "/" in x))
    return kurallar


def yok_sayilir_mi(yol, kurallar):
    """yol: depo köküne göre, '/' ayraçlı dosya yolu. Git'in yok sayma kurallarının sade bir karşılığı:
    '/' içermeyen kural her düzeydeki ada, içeren kural kökten yola uyar; '/' ile biten kural klasöre uyar."""
    parcalar = yol.split("/")
    for kural, klasor, kokten in kurallar:
        for i in range(1, len(parcalar) + 1):
            if klasor and i == len(parcalar):
                break  # klasör kuralı dosyanın kendisine değil, üst klasörlerine uyar
            aday = "/".join(parcalar[:i]) if kokten else parcalar[i - 1]
            if fnmatch.fnmatchcase(aday, kural):
                return True
    return False


def depo_dosyalari():
    """Commit'e girecek dosyalar: izlenen + eklenmiş, git'in yok saydıkları hariç."""
    try:
        r = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=KOK,
                           capture_output=True, text=True, check=True)
        return [x for x in r.stdout.splitlines() if x and os.path.exists(os.path.join(KOK, x))]
    except (OSError, subprocess.CalledProcessError):
        # Git yok (ör. zip ile kurulan fakülte kopyası): .gitignore kurallarını kendimiz uygularız; yoksa
        # lessons/ozel-* gibi hiçbir zaman depoya girmeyecek klasörler yanlışlıkla hata verir.
        kurallar = _gitignore_kurallari()
        out = []
        for kok, klasorler, dosyalar in os.walk(KOK):
            klasorler[:] = [k for k in klasorler if k not in (".git", "__pycache__", "node_modules")]
            for d in dosyalar:
                rel = os.path.relpath(os.path.join(kok, d), KOK).replace(os.sep, "/")
                if not yok_sayilir_mi(rel, kurallar):
                    out.append(rel)
        return out


def hazirlik_verisi_mi(d):
    """Ders hazırlamanın yalnız öğretmenin bilgisayarında kalması gereken verisi mi? (Veri klasörü olağan durumda
    program klasörünün dışındadır; taşınabilir kurulumda ya da elle kopyalamada depoya karışabilir.)
    Döner: açıklama ya da None."""
    parcalar = d.split("/")
    ad = parcalar[-1]
    if "anlatim-gunlugu" in parcalar[:-1]:
        return "Anlatım günlüğü (canlı anlatımın kaydı)"
    if "sihirbaz" in parcalar[:-1] and (ad == "taslak.json" or "dosyalar" in parcalar[:-1]):
        return "Sihirbaz taslağı (öğretmenin notları, onay bekleyen bölüm ve çizimler)"
    if ad == "ice-alinan-ders.json":
        return "Taslağa alınmış ders dosyasının kopyası"
    if ad == ".paketle-uretilen.json":
        return "Sihirbazın bu bilgisayara kurduğu ders"
    return None


def _gomulu_veri_var(x):
    """Ders dosyasında gömülü görsel verisi (data:...) taşıyan bir yazı var mı?"""
    if isinstance(x, str):
        return x.lstrip().lower().startswith("data:")
    if isinstance(x, dict):
        return any(_gomulu_veri_var(v) for v in x.values())
    if isinstance(x, list):
        return any(_gomulu_veri_var(v) for v in x)
    return False


def ders_icerik_sorunlari(d, e, on, kume):
    """Depoya giren bir dersin (d: ders.json, e: egitmen.json; on: 'lessons/<ders>/') kaydedilmiş bölüm ve çizimleri:
    makaleden kesilen görselin dosyası ve gömülü görsel verisi depoya giremez."""
    H = []
    for k, a in list((d.get("assets") or {}).items()) + list((e.get("gorseller") or {}).items()):
        if isinstance(a, dict) and a.get("makaleden") and a.get("src") and on + str(a["src"]).replace("\\", "/") in kume:
            H.append("Makaleden kesilen görsel depoya giriyor: %s%s (yalnız yeri paylaşılır; dosyayı depodan çıkarın)" % (on, a["src"]))
    komutlar = [st.get("board") for sec in d.get("sections") or [] if isinstance(sec, dict)
                for st in sec.get("steps") or [] if isinstance(st, dict)]
    komutlar += [c.get("komut") for c in e.get("cizimler") or [] if isinstance(c, dict)]
    if _gomulu_veri_var(komutlar):
        H.append("%s: tahta komutlarında gömülü görsel verisi (data:...) var; bölümde görselin kendisi değil, kimliği bulunur" % on)
    return H


def denetle():
    H, U = [], []
    dosyalar = depo_dosyalari()
    kume = set(dosyalar)
    for d in dosyalar:
        if d.startswith(YASAK_KLASORLER):
            H.append("Depoya girmemeli: %s" % d)
        if hazirlik_verisi_mi(d):
            H.append("Depoya girmemeli: %s. %s yalnız öğretmenin bilgisayarında kalır." % (d, hazirlik_verisi_mi(d)))
        if "/makale-metin/" in d:
            H.append("Makale metni depoya girmemeli: %s (öğrencinin bilgisayarında indirilen makalelerden üretilir; "
                     "abonelikli makale olabilir)" % d)
        if d.lower().endswith((".mp4", ".m4v", ".webm", ".ogv", ".mov", ".avi", ".mkv")) or "/videolar/" in d:
            H.append("Video dosyası depoya girmemeli: %s (videolar yalnız ders klasöründe kalır; açık video için "
                     "YouTube bağlantısı kullanın)" % d)
        try:
            if os.path.getsize(os.path.join(KOK, d)) > EN_BUYUK:
                H.append("20 MB'tan büyük dosya: %s" % d)
        except OSError:
            pass

    for klasor in sorted(glob.glob(os.path.join(KOK, "lessons", "*", "")) +
                         glob.glob(os.path.join(KOK, "ornek-dersler", "*", ""))):
        ders = os.path.basename(os.path.dirname(klasor))
        on = os.path.relpath(klasor, KOK).replace(os.sep, "/").rstrip("/") + "/"
        if not any(x.startswith(on) for x in kume):
            continue  # derse ait hiçbir dosya depoya girmiyor (ör. .gitignore ile dışarıda)
        dj = os.path.join(klasor, "ders.json")
        ej = os.path.join(klasor, "egitmen.json")
        d = _json_oku(dj) if os.path.exists(dj) else {}
        e = _json_oku(ej) if os.path.exists(ej) else {}
        if d.get("distribution") == "faculty" or e.get("dagitim") == "fakulte":
            H.append("Fakülteye özel ders depoya giriyor: %s (klasörün adını ozel-... ile başlatın; o zaman depoya hiç girmez)" % on)
            continue
        H += ders_icerik_sorunlari(d, e, on, kume)
        if d and not (d.get("source") or {}).get("license"):
            H.append("%sders.json: source.license (içerik lisansı) yazılmamış" % on)
        for k, a in (d.get("assets") or {}).items():
            if not a.get("credit"):
                U.append("%s görsel %s: credit (kaynak ve lisans) yazılmamış" % (on, k))
        for v in sorted(glob.glob(os.path.join(klasor, "vakalar", "*.json"))):
            rel = os.path.relpath(v, KOK).replace(os.sep, "/")
            if rel not in kume:
                continue
            hatalar, _, kart = vaka_denetle.denetle(v)
            if hatalar:
                H.append("Vaka kartı denetimden geçmiyor: %s (python tools/vaka_denetle.py %s)" % (rel, rel))
            if kart and kart.get("dagitim") != "acik":
                H.append("Fakülteye özel vaka depoya giriyor: %s (dosya adını ozel-... ile başlatın)" % rel)
            if kart and kart.get("kurgusal") is not True:
                U.append("Gerçek hastadan uyarlanmış vaka açık depoda: %s — öğretmen onayı ve anonimlik kaydını "
                         "yeniden gözden geçirin" % rel)
        # Oynatıcının vaka paketi (paketle.mjs üretir): --fakulte sonrası özel kart içermemeli
        for paket in ("vaka-paketi.json", "vaka-paketi.js"):
            rel = on + paket
            yol = os.path.join(klasor, paket)
            if rel not in kume or not os.path.exists(yol):
                continue
            metin = _metin_oku(yol)
            if re.search(r'"dagitim"\s*:\s*"fakulte"', metin) or re.search(r'"id"\s*:\s*"ozel-', metin):
                H.append("%s fakülteye özel vaka içeriyor: 'node tools/paketle.mjs' (--fakulte olmadan) çalıştırın" % rel)
        # Vaka görselleri yalnız denetimden geçmiş bir karta bağlıysa yayımlanabilir
        bagli = set()
        for v in glob.glob(os.path.join(klasor, "vakalar", "*.json")):
            try:
                kart = _json_oku(v)
            except ValueError:
                continue
            bagli |= {b.get("gorsel") for b in kart.get("bulgular") or [] if b.get("gorsel")}
        for x in kume:
            if x.startswith(on + "vakalar/") and not x.endswith(".json"):
                if x[len(on):] not in bagli:
                    H.append("Hiçbir vaka kartına bağlı olmayan vaka görseli: %s" % x)
    # Katalog ve önbellek listesi, depoya girmeyen bir dersin adını ya da dosyasını içermemeli
    # (ör. fakülte bilgisayarında "paketle --fakulte" çalıştırıldıktan sonra).
    for liste in ("lessons/katalog.json", "lessons/katalog.js", "onbellek-listesi.json"):
        yol = os.path.join(KOK, liste)
        if liste not in kume or not os.path.exists(yol):
            continue
        metin = _metin_oku(yol)
        for klasor in glob.glob(os.path.join(KOK, "lessons", "*", "")):
            ders = os.path.basename(os.path.dirname(klasor))
            if not any(x.startswith("lessons/%s/" % ders) for x in kume) and ('"%s"' % ders in metin or "lessons/%s/" % ders in metin):
                H.append("%s depoya girmeyen '%s' dersini anıyor: 'node tools/paketle.mjs' (--fakulte olmadan) çalıştırın" % (liste, ders))
    return H, U


KANCA = """#!/bin/sh
# KlinikKoç: açık depoya özel içerik girmesin (tools/yayin_denetimi.py --kanca ile kuruldu)
PY=python3
command -v $PY >/dev/null 2>&1 || PY=python
exec $PY tools/yayin_denetimi.py
"""


def kanca_kur():
    git = os.path.join(KOK, ".git")
    if not os.path.isdir(git):
        sys.exit("Bu klasör bir git deposu değil.")
    yol = os.path.join(git, "hooks", "pre-commit")
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    _metin_yaz(yol, KANCA, newline="\n")
    os.chmod(yol, 0o755)
    print("Kuruldu: %s\nArtık her commit'ten önce yayın denetimi çalışır." % os.path.relpath(yol, KOK))


def main():
    if "--kanca" in sys.argv:
        kanca_kur()
        return 0
    H, U = denetle()
    for u in U:
        print("uyarı: " + u)
    for h in H:
        print("HATA:  " + h)
    print("Yayın denetimi: %s (%d hata, %d uyarı)" % ("geçti" if not H else "GEÇMEDİ", len(H), len(U)))
    return 1 if H else 0


if __name__ == "__main__":
    sys.exit(main())

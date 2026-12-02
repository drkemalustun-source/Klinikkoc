"""Programın (KlinikKoc.exe / KlinikKoc.app) kendi güncellemesi: her açılışta GitHub Releases'a bakar.

İki katman vardır; bu modül yalnız ikincisini yapar:
1. KlinikKoç'un dosyaları (dersler hariç her şey): programın kendi güncellemesi (tools/surum.py). Ana ekranda
   "Güncelle" düğmesi çıkar; dersler, kayıtlar, modeller korunur. Exe'de de aynen çalışır.
2. Programın kendisi (gömülü Python, başlatıcı, pencere): bu modül. Açılışta arka planda en son "release"e bakar
   (en çok 4 sn; internet yoksa sessizce geçer, açılışı bekletmez). Daha yeni sürüm ve bu sürüme/sisteme uygun dosya
   varsa sorar; "Evet" denirse indirir, SHA-256'sını (GitHub verdiyse) doğrular ve kurulu programı değiştirir.
   Yalnız KlinikKoç klasöründeki KlinikKoc.exe (Mac: KlinikKoc.app) değişir; dersler, kayıtlar, indirilen
   modeller ve ses ortamı olduğu gibi kalır. Yeni program bir sonraki açılışta kullanılır. "Hayır" denen sürüm
   bir daha sorulmaz (daha yenisi çıkınca sorulur).

Ayarlar (ortam değişkeni): KLINIK_KOC_DEPO (vars. drkemalustun-source/klinikkoc; tools/surum.py ile aynı),
KLINIK_KOC_GUNCELLEME_ADRESI (deneme için "latest release" JSON adresi), KLINIK_KOC_GUNCELLEME=0 (kapalı),
KLINIK_KOC_GUNCELLEME_YANIT=evet|hayir (deneme: sormadan yanıtla).
Dosya adları CI ile aynıdır (.github/workflows/kurulum-derle.yml):
  KlinikKoc-<Ogretmen|Ogrenci>-Windows.exe, KlinikKoc-<…>-Mac-AppleSilicon.zip, KlinikKoc-<…>-Mac-Intel.zip
"""
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request

WIN = os.name == "nt"
MAC = sys.platform == "darwin"
DEPO = os.environ.get("KLINIK_KOC_DEPO") or "drkemalustun-source/klinikkoc"
EN_BUYUK = 400 * 1024 * 1024


def _sayilar(s):
    out = []
    for p in str(s).strip().lstrip("vV").split("."):
        rakam = "".join(c for c in p if c.isdigit())
        out.append(int(rakam) if rakam else 0)
    return tuple(out + [0] * (3 - len(out)))


def dosya_adi(tur):
    """Bu sürümün ve sistemin release dosyası. tur: 'ogretmen' | 'ogrenci'."""
    t = "Ogrenci" if tur == "ogrenci" else "Ogretmen"
    if WIN and kurulu():
        return "KlinikKoc-Kurulum.exe"  # sihirbazla kurulduysa yeni kurulum sihirbazı (iki sürüm tek dosyada)
    if WIN:
        return "KlinikKoc-%s-Windows.exe" % t
    if MAC:
        return "KlinikKoc-%s-Mac-%s.zip" % (t, "AppleSilicon" if platform.machine() == "arm64" else "Intel")
    return None


def kurulu():
    """Program kurulum sihirbazıyla mı kuruldu (Program Files; kurulum/klinikkoc.py KLINIK_KOC_KURULU=1 yapar)."""
    return os.environ.get("KLINIK_KOC_KURULU") == "1"


def son_surum(zaman=4):
    """GitHub'daki en son release: {"surum", "dosyalar": {ad: {"adres", "boyut", "sha256"}}} ya da None."""
    adres = (os.environ.get("KLINIK_KOC_GUNCELLEME_ADRESI")
             or "https://api.github.com/repos/%s/releases/latest" % DEPO)
    istek = urllib.request.Request(adres, headers={"User-Agent": "KlinikKoc-guncelleme",
                                                   "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(istek, timeout=zaman) as y:  # noqa: S310
            r = json.loads(y.read(2_000_000).decode("utf-8"))
    except Exception:
        return None  # internet yok, release yok (404), sınır aşıldı: sessizce geç
    dosyalar = {}
    for a in r.get("assets") or []:
        ozet = str(a.get("digest") or "")
        dosyalar[a.get("name")] = {"adres": a.get("browser_download_url"), "boyut": a.get("size") or 0,
                                   "sha256": ozet.split(":", 1)[1] if ozet.startswith("sha256:") else None}
    return {"surum": str(r.get("tag_name") or "").lstrip("vV"), "dosyalar": dosyalar}


def _surum_yolu(kok):
    return os.path.join(kok, ".python", "program-surumu.txt")


def program_surumu(kok):
    """KlinikKoç klasöründeki programın (KlinikKoc.exe / .app) sürümü; bilinmiyorsa ''."""
    try:
        with open(_surum_yolu(kok), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def program_surumu_yaz(kok, surum):
    if not surum:
        return
    try:
        os.makedirs(os.path.dirname(_surum_yolu(kok)), exist_ok=True)
        with open(_surum_yolu(kok), "w", encoding="utf-8") as f:
            f.write(surum + "\n")
    except OSError:
        pass


def _durum_yolu(kok):
    return os.path.join(kok, ".pencere", "program-guncelleme.json")


def _durum(kok):
    try:
        with open(_durum_yolu(kok), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _durum_yaz(kok, d):
    try:
        os.makedirs(os.path.dirname(_durum_yolu(kok)), exist_ok=True)
        with open(_durum_yolu(kok), "w", encoding="utf-8") as f:
            json.dump(d, f)
    except OSError:
        pass


def _sor(metin):
    yanit = os.environ.get("KLINIK_KOC_GUNCELLEME_YANIT")
    if yanit:
        return yanit.lower().startswith("e")
    if WIN:
        import ctypes
        return ctypes.windll.user32.MessageBoxW(None, metin, "KlinikKoç güncellemesi", 0x4 | 0x20 | 0x40000) == 6
    if MAC:
        betik = ('button returned of (display dialog (system attribute "KK_METIN") with title "KlinikKoç güncellemesi" '
                 'buttons {"Hayır", "Güncelle"} default button "Güncelle")')
        r = subprocess.run(["osascript", "-e", betik], env=dict(os.environ, KK_METIN=metin), capture_output=True, text=True)
        return r.stdout.strip() == "Güncelle"
    return False


def _bildir(metin):
    if os.environ.get("KLINIK_KOC_GUNCELLEME_YANIT") or os.environ.get("KLINIK_KOC_SESSIZ"):
        print(metin)
        return
    if WIN:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, metin, "KlinikKoç güncellemesi", 0x40 | 0x40000)
    elif MAC:
        subprocess.call(["osascript", "-e", 'display dialog (system attribute "KK_METIN") buttons {"Tamam"}'],
                        env=dict(os.environ, KK_METIN=metin))


def _indir(adres, hedef, boyut, sha256):
    h = hashlib.sha256()
    toplam = 0
    istek = urllib.request.Request(adres, headers={"User-Agent": "KlinikKoc-guncelleme"})
    with urllib.request.urlopen(istek, timeout=30) as y, open(hedef, "wb") as f:  # noqa: S310
        while True:
            parca = y.read(1 << 20)
            if not parca:
                break
            toplam += len(parca)
            if toplam > EN_BUYUK:
                raise ValueError("dosya beklenenden büyük")
            h.update(parca)
            f.write(parca)
    if boyut and toplam != boyut:
        raise ValueError("eksik indirildi (%d / %d bayt)" % (toplam, boyut))
    if sha256 and h.hexdigest().lower() != sha256.lower():
        raise ValueError("doğrulama tutmadı (SHA-256)")


def eskileri_temizle(kok):
    """Önceki güncellemeden kalan KlinikKoc.exe.eski / KlinikKoc.app.eski (artık kullanılmıyorsa) silinir."""
    for ad in ("KlinikKoc.exe.eski", "KlinikKoc.app.eski"):
        yol = os.path.join(kok, ad)
        try:
            if os.path.isdir(yol):
                shutil.rmtree(yol)
            elif os.path.exists(yol):
                os.remove(yol)
        except OSError:
            pass  # hâlâ çalışan bir kopya (ör. Claude'un MCP sunucusu) kullanıyor: sonraki açılışta


def degistir(kok, indirilen):
    """İndirilen programı KlinikKoç klasöründeki programın yerine koyar. Çalışan program yeniden adlandırılabilir
    (Windows buna izin verir), üstüne yazılamaz: eskisi .eski adını alır, sonraki açılışta silinir."""
    if WIN:
        hedef = os.path.join(kok, "KlinikKoc.exe")
        eski = hedef + ".eski"
        eskileri_temizle(kok)
        if os.path.exists(hedef):
            os.replace(hedef, eski)
        try:
            shutil.move(indirilen, hedef)
        except BaseException:
            if os.path.exists(eski) and not os.path.exists(hedef):
                os.replace(eski, hedef)
            raise
        return hedef
    if MAC:
        acik = tempfile.mkdtemp(prefix="klinikkoc-guncelleme-")
        subprocess.check_call(["ditto", "-x", "-k", indirilen, acik])
        yeni = os.path.join(acik, "KlinikKoc.app")
        if not os.path.isdir(yeni):
            raise ValueError("zipte KlinikKoc.app yok")
        subprocess.call(["xattr", "-dr", "com.apple.quarantine", yeni])
        hedef = os.path.join(kok, "KlinikKoc.app")
        eski = hedef + ".eski"
        eskileri_temizle(kok)
        if os.path.exists(hedef):
            os.replace(hedef, eski)
        shutil.move(yeni, hedef)
        shutil.rmtree(acik, ignore_errors=True)
        return hedef
    raise ValueError("bu sistem desteklenmiyor")


_KILIT = threading.Lock()  # açılış denetimi ile elle denetim aynı anda indirmesin


def denetle_ve_sor(kok, simdiki, tur, elle=False):
    """Asıl iş (arka planda çağrılır). Döner: 'yok' | 'guncel' | 'reddedildi' | 'guncellendi' | 'hata: …'.
    elle=True: kullanıcı menüden istedi; kapalı ayarı ve daha önce "Hayır" denen sürüm yok sayılır."""
    if not elle and os.environ.get("KLINIK_KOC_GUNCELLEME") == "0":
        return "kapali"
    if not _KILIT.acquire(blocking=elle):
        return "suruyor"
    try:
        return _denetle_ve_sor(kok, simdiki, tur, elle)
    finally:
        _KILIT.release()


def _denetle_ve_sor(kok, simdiki, tur, elle):
    ad = dosya_adi(tur)
    son = son_surum()
    if not son or not ad or ad not in son["dosyalar"]:
        return "yok"
    if _sayilar(son["surum"]) <= _sayilar(simdiki):
        return "guncel"
    d = _durum(kok)
    if not elle and d.get("reddedilen") == son["surum"] and not os.environ.get("KLINIK_KOC_GUNCELLEME_YANIT"):
        return "reddedildi"
    if not _sor("KlinikKoç programının yeni sürümü var: %s (sizdeki: %s).\n\nŞimdi indirilsin mi? Dersleriniz, "
                "kayıtlarınız ve indirilen ses/dil modelleri olduğu gibi kalır. Yeni sürüm KlinikKoç'u bir sonraki "
                "açışınızda çalışır." % (son["surum"], simdiki)):
        d["reddedilen"] = son["surum"]
        _durum_yaz(kok, d)
        return "reddedildi"
    f = son["dosyalar"][ad]
    gecici = os.path.join(kok, ad + ".indiriliyor")
    try:
        _indir(f["adres"], gecici, f["boyut"], f["sha256"])
        if kurulu():
            # Program Files'a yalnız kurulum sihirbazı yazabilir: yeni sihirbaz sessizce çalışır (yönetici izni
            # ister), KlinikKoç'u kapatıp günceller ve yeniden açar. KlinikKoç dosyaları ve paketler değişmez.
            kurulum = gecici[:-len(".indiriliyor")]
            os.replace(gecici, kurulum)
            _bildir("KlinikKoç %s indirildi. Kurulum şimdi başlıyor; Windows izin isteyebilir. KlinikKoç kapanıp "
                    "yeniden açılacak; dersleriniz ve ses paketleriniz olduğu gibi kalır." % son["surum"])
            os.startfile(kurulum, arguments="/SILENT /CLOSEAPPLICATIONS /RESTARTAPPLICATIONS")  # noqa: S606
            return "guncellendi"
        degistir(kok, gecici)
        program_surumu_yaz(kok, son["surum"])
    except Exception as e:
        try:
            os.remove(gecici)
        except OSError:
            pass
        _bildir("KlinikKoç güncellenemedi (%s). Program olduğu gibi çalışmaya devam ediyor." % e)
        return "hata: %s" % e
    _bildir("KlinikKoç %s indirildi. KlinikKoç'u kapatıp yeniden açtığınızda yeni sürüm çalışır.\n\nClaude açıksa "
            "onu da tamamen kapatıp açın (Claude'un kullandığı program da yenilenir)." % son["surum"])
    return "guncellendi"


def arka_planda(kok, simdiki, tur):
    """Açılışı bekletmeden denetler (iş parçacığı). Döner: iş parçacığı."""
    sonuc = {}

    def calis():
        try:
            sonuc["durum"] = denetle_ve_sor(kok, simdiki, tur)
        except Exception as e:  # güncelleme hiçbir zaman programı düşürmez
            sonuc["durum"] = "hata: %s" % e
        print("Program güncellemesi: %s" % sonuc["durum"])

    t = threading.Thread(target=calis, daemon=True)
    t.sonuc = sonuc
    t.start()
    return t


def dosyalari_denetle(kok):
    """KlinikKoç'un dosyaları için programın kendi denetimi (tools/surum.py denetle, hemen). Döner: sözlük."""
    araclar = os.path.join(kok, "tools")
    if araclar not in sys.path:
        sys.path.insert(0, araclar)
    import surum  # noqa: E402  (KlinikKoç'un kendi modülü)
    return surum.denetle(zorla=True)


def elle_denetle(kok, simdiki, tur, ana_sayfaya_git=None):
    """Menüdeki "Güncellemeleri denetle": program ve KlinikKoç dosyaları; sonucu tek bir kutuda söyler."""
    satirlar = []
    p = denetle_ve_sor(kok, simdiki, tur, elle=True)
    if p == "guncel":
        satirlar.append("Program: güncel (%s)." % simdiki)
    elif p == "yok":
        satirlar.append("Program: yeni sürüme bakılamadı (internet yok ya da henüz yayımlanmış program sürümü yok). "
                        "Sizdeki: %s." % (simdiki or "?"))
    elif p == "guncellendi":
        satirlar.append("Program: yeni sürüm indirildi; KlinikKoç'u kapatıp açınca çalışır.")
    elif p == "reddedildi":
        satirlar.append("Program: yeni sürüm var, şimdilik indirilmedi.")
    elif p.startswith("hata"):
        satirlar.append("Program: güncellenemedi (%s)." % p[6:])
    try:
        d = dosyalari_denetle(kok)
        if d.get("gelistirici"):
            satirlar.append("KlinikKoç dosyaları: geliştirici kopyası (git ile güncellenir).")
        elif d.get("var"):
            satirlar.append("KlinikKoç dosyaları: yeni sürüm var: %s (sizdeki %s). Ana ekrandaki \"Güncelle\" "
                            "düğmesine basın; dersleriniz ve kayıtlarınız korunur." % (d.get("yeni_surum"), d.get("surum")))
            if ana_sayfaya_git:
                ana_sayfaya_git()
        elif d.get("hata"):
            satirlar.append("KlinikKoç dosyaları: yeni sürüme bakılamadı (internet yok olabilir). Sizdeki: %s." % d.get("surum"))
        else:
            satirlar.append("KlinikKoç dosyaları: güncel (%s)." % d.get("surum"))
    except Exception as e:
        satirlar.append("KlinikKoç dosyaları: denetlenemedi (%s)." % e)
    _bildir("\n\n".join(satirlar))
    return p, satirlar

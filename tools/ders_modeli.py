"""Tek ders modeli, okuma tarafı (4.1.3, Aşama 4).

Kurulu bir dersi diskteki dosyalarından okur ve tek bir nesnede sunar. Dosya biçimleri değişmez, bu modül hiçbir
dosyaya yazmaz:
  egitmen.json            ders kartı ve öğretim verisi (canlı eğitmenin asıl dosyası)
  ders.json               hazır anlatım bölümleri (oynatıcı)
  kaynaklar/kaynaklar.json  dersin makale listesi

  d = ders_modeli.oku(klasor)            klasor: dersin klasörü (lessons/<ders> ya da ornek-dersler/<ders>)
  d.var                                  klasörde ders var mı (iki dosyadan en az biri)
  d.baslik, d.duzey, d.egitmen, d.kaynak
  d.hedefler()                           [{id, baslik, bloom}]: önce egitmen.json, hedefi yoksa ders.json alt hedefleri
  d.alt_hedefler()                       [{id, baslik}]: yalnız ders.json alt hedefleri (egitmen.json'sız dersin yedeği)
  d.hedef_sayisi()
  d.hedef_kimlikleri()                   iki dosyadaki bütün hedef kimlikleri (üst hedefler dahil: H1 ve H1.a)
  d.bolum_kimlikleri(), d.yanilgi_kimlikleri()
  d.hazir_bolumler()                     ders.json bölümleri: [{id, baslik, hedefler, adim}]
  d.bolum_plani()                        tahtadaki "2 / 6" sayacının planı: {kaynak, bolumler: [{id, baslik}]} ya da None
  d.gorseller()                          {kimlik: {src, baslik, aciklama, altyazi, makaleden, hedef, nereden}}
  d.hedef_gorselleri()                   {hedef: [görsel]}: makale şekli → şablon → serbest çizim sırasıyla (4.1.3)
  d.kaynaklar()                          kaynaklar.json'daki makale kayıtları
  d.oynatici_gorunumu()                  ders.json; yoksa egitmen.json'dan kurulan özet ders (eski ders_json köprüsü)

Dosyalar ilk istendiğinde okunur ve nesnede saklanır; nesne kısa ömürlüdür (her araç çağrısı yeniden okur).
kati=True (varsayılan): bozuk dosya hata verir (OSError / ValueError). kati=False: bozuk dosya yok sayılır.
Yalnız Python'un kendi kitaplığını ve depo_json'u kullanır.
"""
import os

import depo_json

_YOK = object()


def _liste(x):
    return x if isinstance(x, list) else []


class Ders:
    def __init__(self, klasor, kimlik=None, kati=True):
        self.klasor = klasor
        self.kimlik = kimlik or os.path.basename(os.path.normpath(klasor))
        self.kati = kati
        self._eg = _YOK
        self._d = _YOK
        self._kaynaklar = _YOK

    # ---- dosyalar ----
    def _oku(self, *ad):
        yol = os.path.join(self.klasor, *ad)
        if not os.path.exists(yol):
            return None
        if self.kati:
            return depo_json.oku_kati(yol)
        v = depo_json.oku(yol, None)
        return v if isinstance(v, dict) else None

    @property
    def egitmen_json(self):
        """egitmen.json (yoksa None)."""
        if self._eg is _YOK:
            self._eg = self._oku("egitmen.json")
        return self._eg

    @property
    def ders_json(self):
        """ders.json (yoksa None)."""
        if self._d is _YOK:
            self._d = self._oku("ders.json")
        return self._d

    @property
    def var(self):
        return any(os.path.exists(os.path.join(self.klasor, a)) for a in ("egitmen.json", "ders.json"))

    # ---- ders kartı ----
    @property
    def baslik(self):
        return (self.egitmen_json or {}).get("baslik") or (self.ders_json or {}).get("title")

    @property
    def duzey(self):
        return (self.egitmen_json or {}).get("duzey") or (self.ders_json or {}).get("level")

    @property
    def egitmen(self):
        return (self.egitmen_json or {}).get("egitmen")

    @property
    def kaynak(self):
        return (self.egitmen_json or {}).get("kaynak") or (self.ders_json or {}).get("source")

    # ---- hedefler ----
    def hedefler(self):
        """[{id, baslik, bloom}]: önce egitmen.json; orada hedef yoksa ders.json'ın alt hedefleri."""
        eg = self.egitmen_json
        if eg is not None:
            h = eg.get("hedefler") or []
            if h:
                return [{"id": x["id"], "baslik": x.get("baslik"), "bloom": x.get("bloom")} for x in h]
        d = self.ders_json
        if d is not None:
            return [{"id": s["id"], "baslik": s.get("text"), "bloom": s.get("bloom")}
                    for g in d.get("goals") or [] for s in g.get("subgoals") or []]
        return []

    def alt_hedefler(self):
        """[{id, baslik}]: ders.json'ın alt hedefleri (egitmen.json'ı olmayan dersin eğitmen kartı için)."""
        return [{"id": s["id"], "baslik": s.get("text")}
                for g in (self.ders_json or {}).get("goals", []) for s in g.get("subgoals", [])]

    def hedef_sayisi(self):
        eg, d = self.egitmen_json or {}, self.ders_json or {}
        return len(eg.get("hedefler") or []) or sum(len(g.get("subgoals") or []) for g in d.get("goals") or [])

    def _ikisi(self):
        """Bulunan dosyalar, ders.json önce."""
        return [x for x in (self.ders_json, self.egitmen_json) if x is not None]

    def hedef_kimlikleri(self):
        """İki dosyadaki bütün hedef kimlikleri (ders.json'ın üst hedefleri de: H1 ve H1.a)."""
        out = set()
        for x in self._ikisi():
            for g in x.get("goals") or []:
                out.add(g.get("id"))
                out.update(s.get("id") for s in g.get("subgoals") or [])
            for h in x.get("hedefler") or []:
                out.add(h.get("id"))
        return out

    def bolum_kimlikleri(self):
        return {s.get("id") for x in self._ikisi() for s in x.get("sections") or []}

    def yanilgi_kimlikleri(self):
        return {y.get("id") for x in self._ikisi()
                for y in (x.get("yanilgilar") or []) + (x.get("misconceptions") or [])}

    # ---- bölümler ----
    def hazir_bolumler(self):
        """ders.json'daki hazır anlatım bölümleri: [{id, baslik, hedefler, adim}]."""
        return [{"id": s["id"], "baslik": s.get("title"), "hedefler": s.get("goals"), "adim": len(s.get("steps", []))}
                for s in (self.ders_json or {}).get("sections", [])]

    def bolum_plani(self):
        """Tahtadaki bölüm sayacının ("2 / 6 · başlık") planı; derste bölüm bilgisi yoksa None.
        Sıra (ilk bulunan): ders.json bölümleri → egitmen.json 'bolumler' → egitmen.json 'oturumlar'.
        {kaynak: 'ders.json' | 'bolumler' | 'oturumlar', bolumler: [{id, baslik}]}; başlığı olmayan bölüm plana girmez."""
        eg = self.egitmen_json or {}
        adaylar = (("ders.json", [{"id": s.get("id"), "baslik": s.get("title")}
                                  for s in _liste((self.ders_json or {}).get("sections")) if isinstance(s, dict)]),
                   ("bolumler", [x for x in _liste(eg.get("bolumler")) if isinstance(x, dict)]),
                   ("oturumlar", [x for x in _liste(eg.get("oturumlar")) if isinstance(x, dict)]))
        for kaynak, liste in adaylar:
            bolumler = []
            for x in liste:
                baslik = x.get("baslik")
                if not isinstance(baslik, str) or not baslik.strip():
                    continue
                b = {"baslik": baslik.strip()}
                if isinstance(x.get("id"), (str, int)) and not isinstance(x.get("id"), bool) and str(x["id"]).strip():
                    b = {"id": str(x["id"]).strip(), "baslik": b["baslik"]}
                bolumler.append(b)
            if bolumler:
                return {"kaynak": kaynak, "bolumler": bolumler}
        return None

    # ---- görseller ve kaynaklar ----
    def gorseller(self):
        """{kimlik: {src, baslik, aciklama, altyazi, makaleden, hedef, nereden}}: egitmen.json 'gorseller' ve ders.json
        'assets' tek sözlükte (aynı kimlik ikisinde de varsa egitmen.json'daki geçerlidir). Kaynak sayfa görüntüleri
        (sayfa-NN) buraya girmez. hedef (4.1.3): görselin bağlı olduğu öğrenme hedefi (yalnız egitmen.json'da)."""
        out = {}
        for k, v in ((self.ders_json or {}).get("assets") or {}).items():
            if isinstance(v, dict) and not str(k).startswith("sayfa-"):
                out[k] = {"src": v.get("src"), "baslik": None, "aciklama": v.get("alt"), "altyazi": v.get("caption"),
                          "makaleden": v.get("makaleden"), "hedef": None, "nereden": "ders.json"}
        for k, g in ((self.egitmen_json or {}).get("gorseller") or {}).items():
            if isinstance(g, dict):
                out[k] = {"src": g.get("src"), "baslik": g.get("baslik"), "aciklama": g.get("aciklama"),
                          "altyazi": None, "makaleden": g.get("makaleden"), "hedef": g.get("hedef") or None,
                          "nereden": "egitmen.json"}
        return out

    def hedef_gorselleri(self):
        """{hedef kimliği: [görsel]}: her hedef için eldeki görseller ÖNCELİK sırasıyla (4.1.3): önce makalenin kendi
        şekilleri, sonra öğretmenin seçtiği şablon çizimleri, sonra onaylı serbest çizimler. Yalnız bir hedefe
        bağlanmış olanlar; görseli olmayan hedef sözlükte yer almaz.
          makale şekli   {tur: "makale_sekli", gorsel, baslik?, kaynak, sayfa?}   (image komutunda asset = gorsel)
          şablon çizimi  {tur: "sablon", cizim, baslik?, sablon, varyant?, bitis?}
          serbest çizim  {tur: "serbest_cizim", cizim, baslik?}                    (komutu egitmen.json 'cizimler'de)"""
        sekiller, sablonlar, serbestler = [], [], []
        for k, g in self.gorseller().items():
            m = g.get("makaleden")
            if g.get("hedef") and isinstance(m, dict) and m.get("kaynak"):
                sekiller.append((g["hedef"], {a: v for a, v in (("tur", "makale_sekli"), ("gorsel", k), ("baslik", g.get("baslik")),
                                                               ("kaynak", m.get("kaynak")), ("sayfa", m.get("sayfa"))) if v}))
        for c in _liste((self.egitmen_json or {}).get("cizimler")):
            if not isinstance(c, dict) or not c.get("hedef"):
                continue
            if (c.get("tur") or "sablon") == "sablon":
                if c.get("sablon"):
                    sablonlar.append((c["hedef"], {a: v for a, v in (("tur", "sablon"), ("cizim", c.get("id")), ("baslik", c.get("baslik")),
                                                                    ("sablon", c.get("sablon")), ("varyant", c.get("varyant")),
                                                                    ("bitis", c.get("bitis"))) if v}))
            elif c.get("komut"):
                serbestler.append((c["hedef"], {a: v for a, v in (("tur", "serbest_cizim"), ("cizim", c.get("id")),
                                                                  ("baslik", c.get("baslik"))) if v}))
        out = {}
        for hedef, g in sekiller + sablonlar + serbestler:
            out.setdefault(str(hedef), []).append(g)
        return out

    def kaynaklar(self):
        """kaynaklar/kaynaklar.json'daki makale kayıtları (dosya yoksa boş liste)."""
        if self._kaynaklar is _YOK:
            k = self._oku("kaynaklar", "kaynaklar.json") or {}
            self._kaynaklar = _liste(k.get("kaynaklar") if isinstance(k, dict) else None)
        return self._kaynaklar

    # ---- oynatıcı görünümü (eski köprü) ----
    def oynatici_gorunumu(self):
        """ders.json; yoksa egitmen.json'dan kurulan özet ders (bölümsüz, '_canli': True). İkisi de yoksa None."""
        if self.ders_json is not None:
            return self.ders_json
        eg = self.egitmen_json
        if not eg:
            return None
        assets = {k: {"src": g["src"], "caption": "%s. %s" % (g.get("baslik", k), g.get("aciklama", "")),
                      "alt": g.get("aciklama")} for k, g in (eg.get("gorseller") or {}).items()}
        kay = eg.get("kaynak") or {}
        if kay.get("sayfaGorseli"):
            for i in range(1, int(kay.get("sayfaSayisi") or 0) + 1):
                nn = "%02d" % i
                assets["sayfa-" + nn] = {"src": kay["sayfaGorseli"].replace("{nn}", nn), "caption": "Kaynak, sayfa %d" % i}
        return {"id": self.kimlik, "title": eg.get("baslik"), "level": eg.get("duzey"), "source": kay,
                "goals": eg.get("hedefler"), "sections": [], "assets": assets, "_canli": True}


def oku(klasor, kimlik=None, kati=True):
    """Dersin modeli. klasor: dersin klasörü. Dosyalar ilk istendiğinde okunur."""
    return Ders(klasor, kimlik=kimlik, kati=kati)

"""Kural tablosu (4.1.3): eğitmenin uyması gereken kurallardan PROGRAMIN doğru anda hatırlattıkları ya da uyguladıkları.

Her kural üç şey söyler:
  - ne zaman bakılır   an ("once": araç çalışmadan önce | "sonra": araç sonucu belli olunca) ve araclar (hangi araçlar)
  - koşul              kosul(arac, a, sonuc): a aracın girdisi; sonuc aracın sonuç sözlüğü ("once" kurallarında None)
  - etki               "durdur":   koşul bir sözlük döndürürse araç ÇALIŞMAZ, o sözlük aracın sonucu olur
                       "hatirlat": koşul bir cümle (ya da cümleler) döndürürse sonuca tek satırlık `hatirlatma` eklenir

Kurallar tools/tahta-mcp.py'de tanımlanır (KURALLAR); bu dosya yalnız düzeneği taşır: sıra, açma-kapama, hata yutma.
Bir kuralın aynı vesileyle iki kez çalışmaması koşulun işidir (durumu Oturum'da tutar: tools/oturum.py).

Açma-kapama: her kural veri klasöründeki ayarlar.json'dan tek tek kapatılabilir. Anahtar "kural_<ad>"; değer false
(ya da 0, "kapali", "hayir") ise kural hiç bakılmaz. Anahtar yoksa kural AÇIKTIR.
    {"kural_bitis_onerisi": false}

Koşul hata verirse kural o çağrıda yok sayılır: kural yüzünden ders durmaz. Yalnız Python'un kendi kitaplığını kullanır.
"""

ONCE, SONRA = "once", "sonra"
DURDUR, HATIRLAT = "durdur", "hatirlat"
KAPALI = (False, 0, "kapali", "kapalı", "hayir", "hayır", "false", "0")


class Kural:
    def __init__(self, ad, an, araclar, kosul, etki, aciklama=""):
        if an not in (ONCE, SONRA):
            raise ValueError("an 'once' ya da 'sonra' olmalı: %r" % (an,))
        if etki not in (DURDUR, HATIRLAT):
            raise ValueError("etki 'durdur' ya da 'hatirlat' olmalı: %r" % (etki,))
        if etki == DURDUR and an != ONCE:
            raise ValueError("Yalnız araçtan ÖNCE bakılan kural aracı durdurabilir: %s" % ad)
        self.ad, self.an, self.araclar, self.kosul, self.etki, self.aciklama = ad, an, tuple(araclar), kosul, etki, aciklama

    @property
    def ayar(self):
        return "kural_" + self.ad


class Tablo:
    """Kuralların sıralı listesi. ayar_oku(anahtar, varsayılan): ayarlar.json'dan bir değer okur."""

    def __init__(self, kurallar, ayar_oku=None):
        self.kurallar = list(kurallar)
        adlar = [k.ad for k in self.kurallar]
        if len(set(adlar)) != len(adlar):
            raise ValueError("Kural adları ayrı olmalı: %s" % adlar)
        self.ayar_oku = ayar_oku or (lambda anahtar, varsayilan=None: varsayilan)

    def acik(self, kural):
        try:
            deger = self.ayar_oku(kural.ayar, True)
        except Exception:
            return True
        if isinstance(deger, str):
            deger = deger.strip().lower()
        return not any(deger is x or (not isinstance(deger, bool) and not isinstance(x, bool) and deger == x) for x in KAPALI)

    def ilgili(self, an, arac):
        return [k for k in self.kurallar if k.an == an and arac in k.araclar]

    def bakilir_mi(self, an, arac):
        return bool(self.ilgili(an, arac))

    def _bak(self, kural, arac, a, sonuc):
        if not self.acik(kural):
            return None
        try:
            return kural.kosul(arac, a, sonuc)
        except Exception:
            return None  # kural yüzünden ders durmaz

    def once(self, arac, a):
        """Araç çalışmadan önce. Döner: (engel, hatırlatmalar). engel bir sözlükse araç çalışmaz, sonuç odur."""
        hatirlatmalar = []
        for k in self.ilgili(ONCE, arac):
            r = self._bak(k, arac, a, None)
            if r is None or r is False:
                continue
            if k.etki == DURDUR:
                return r, []
            hatirlatmalar += _cumleler(r)
        return None, hatirlatmalar

    def sonra(self, arac, a, sonuc):
        """Araç sonucu belli olunca. Döner: sonuca eklenecek hatırlatma cümleleri (tablo sırasıyla)."""
        hatirlatmalar = []
        for k in self.ilgili(SONRA, arac):
            hatirlatmalar += _cumleler(self._bak(k, arac, a, sonuc))
        return hatirlatmalar


def _cumleler(r):
    if not r:
        return []
    if isinstance(r, str):
        return [r]
    return [str(x) for x in r if x]


def birlestir(cumleler):
    """Aynı sonuca düşen hatırlatmalar tek satırda, aralarında birer boşlukla verilir (cümleler değişmez)."""
    return " ".join(dict.fromkeys(c.strip() for c in cumleler if c and c.strip()))

/* Bölüm planı (4.1.3): canlı tahtadaki "2 / 6 · başlık" sayacının mantığı. Çizim ve sayfa bilgisi yoktur; yalnız
   veriyi hesaplar (js/canli.js gösterir). Node'da da çalışır (tools/testler/test_bolum_plani.py).

   Plan: { bolumler: [{ id?, baslik }], aktif }   aktif: 0'dan başlayan sıra; -1 = henüz bölüm seçilmedi.
   Bölüm gösterme kuralı (plan komutunun aktif alanı ve tahta aracının bolum alanı için aynı):
     - tam sayı: 1'den başlayan sıra (2 = ikinci bölüm);
     - yazı: bölümün id'si (önce birebir, sonra büyük/küçük harf ayırmadan); id'lerde yoksa ve yalnız rakamsa sıra. */
(function (kok) {
  'use strict';

  function yazi(v) { return (typeof v === 'string' || typeof v === 'number') ? String(v).trim() : ''; }

  // plan komutunun bolumler alanı → [{id?, baslik}] (başlığı olmayan bölüm atılır; yalnız yazı verilen bölüm başlık sayılır)
  function bolumler(liste) {
    const out = [];
    for (const b of Array.isArray(liste) ? liste : []) {
      const baslik = b && typeof b === 'object' ? yazi(b.baslik) : yazi(b);
      if (!baslik) continue;
      const id = b && typeof b === 'object' ? yazi(b.id) : '';
      out.push(id ? { id, baslik } : { baslik });
    }
    return out;
  }

  // Bölümün 0'dan başlayan sırası; bulunamazsa -1.
  function bul(plan, bolum) {
    const liste = plan && Array.isArray(plan.bolumler) ? plan.bolumler : [];
    if (bolum == null || typeof bolum === 'boolean') return -1;
    if (typeof bolum === 'number') return Number.isInteger(bolum) && bolum >= 1 && bolum <= liste.length ? bolum - 1 : -1;
    const ad = yazi(bolum);
    if (!ad) return -1;
    let i = liste.findIndex((b) => b.id === ad);
    if (i < 0) i = liste.findIndex((b) => b.id && b.id.toLowerCase() === ad.toLowerCase());
    if (i < 0 && /^\d+$/.test(ad)) i = bul(plan, Number(ad));
    return i;
  }

  function ayni(a, b) {
    return !!a && !!b && a.bolumler.length === b.bolumler.length &&
      a.bolumler.every((x, i) => x.baslik === b.bolumler[i].baslik && (x.id || '') === (b.bolumler[i].id || ''));
  }

  // plan komutu → yeni plan (bölüm yoksa null: plan kalkar). aktif verilmemişse: aynı plan yeniden geldiyse etkin
  // bölüm korunur, yeni plansa henüz bölüm seçilmemiştir (-1).
  function kur(komut, onceki) {
    const liste = bolumler(komut && komut.bolumler);
    if (!liste.length) return null;
    const plan = { bolumler: liste, aktif: -1 };
    if (komut.aktif != null) plan.aktif = bul(plan, komut.aktif);
    else if (ayni(plan, onceki)) plan.aktif = onceki.aktif;
    return plan;
  }

  // Etkin bölümü değiştirir; bölüm planda yoksa plan olduğu gibi kalır ve false döner.
  function sec(plan, bolum) {
    const i = bul(plan, bolum);
    if (i < 0) return false;
    plan.aktif = i;
    return true;
  }

  function satir(plan, i) { return (i + 1) + ' / ' + plan.bolumler.length + ' · ' + plan.bolumler[i].baslik; }

  // Üst çubuktaki sayaç: "2 / 6 · PICO"; bölüm seçilmemişse "6 bölüm"; plan yoksa ''.
  function sayac(plan) {
    if (!plan || !plan.bolumler.length) return '';
    return plan.aktif >= 0 ? satir(plan, plan.aktif) : plan.bolumler.length + ' bölüm';
  }

  // "Sıradaki bölüm hazırlanıyor…" işaretinin alt satırı: "3 / 6 · Kanıt düzeyleri"; son bölümdeyse ya da plan yoksa ''.
  function siradaki(plan) {
    if (!plan || !plan.bolumler.length) return '';
    const i = plan.aktif + 1;
    return i < plan.bolumler.length ? satir(plan, i) : '';
  }

  // Yan panel ve çubuk için: [{ no, baslik, durum: 'gecti' | 'simdi' | 'sirada' }]
  function liste(plan) {
    if (!plan) return [];
    return plan.bolumler.map((b, i) => ({ no: i + 1, baslik: b.baslik,
      durum: plan.aktif < 0 || i > plan.aktif ? 'sirada' : i === plan.aktif ? 'simdi' : 'gecti' }));
  }

  const api = { bolumler, bul, kur, sec, sayac, siradaki, liste, ayni };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else (kok.AT = kok.AT || {}).bolumPlani = api;
})(typeof window !== 'undefined' ? window : globalThis);

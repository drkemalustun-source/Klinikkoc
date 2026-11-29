/* Kavramsal şablonlar (4.1.3, Aşama 7): veriyle beslenen çizimler. Anatomik şablonlar (js/anatomi*.js) "sabit
 * durumlar" çizer; kavramsal şablon VERİ alır ve çizimi kendisi hesaplar. Komut aynıdır:
 *
 *     {type: "draw", template: "orman-grafigi", veri: {...}}
 *
 * Her şablon saf bir işlevdir: kur(veri) → { viewBox, gruplar: [{ad, shapes}], uyarilar, olcek }. Şekiller tahtanın
 * bildiği serbest şekillerdir (line, rect, path, text); tahta (js/board.js) onları kendi çizicisiyle çizer, böylece
 * renkler, açık/koyu zemin ve belirme canlandırması serbest çizimle aynıdır. Eksen, kare boyutu, elmas ve yazıların
 * yeri burada hesaplanır; eğitmen koordinat yazmaz. Bu dosya sayfaya (DOM) dokunmaz: Node ile sınanır
 * (tools/testler/test_kavram.py).
 *
 * Verinin şeması: schema/tahta-komutlari.json → kavram_sablonlari. Python aynı şemayla denetler
 * (tools/komut_denetle.py). Alan adları ve ölçü listesi iki yerde aynı kalmalıdır (test_kavram.py bunu denetler).
 */
(function (AT) {
  'use strict';

  // Kaynak kuralı: veri bir kaynağa (makale + sayfa) bağlı değilse grafiğin altına bu yazı yazılır.
  // ("Kaynakta olmayan ölçü tahtada gösterilmez" kuralının program karşılığı. Metin Kemal'in onayını bekliyor.)
  const TASLAK_YAZISI = 'Taslak: veriler kaynaktan doğrulanmadı';

  const ORAN_OLCULERI = ['RR', 'OR', 'HR'];      // oran: logaritmik eksen, etkisizlik 1
  const FARK_OLCULERI = ['MD', 'SMD'];           // fark: doğrusal eksen, etkisizlik 0
  const OLCULER = ORAN_OLCULERI.concat(FARK_OLCULERI);
  const EN_COK_CALISMA = 15;
  const LOG_CIZGILERI = [0.1, 0.2, 0.5, 1, 2, 5, 10];
  const GENIS_LOG_CIZGILERI = [0.01, 0.1, 1, 10, 100]; // nokta kestirimi 0,1–10 dışındaysa
  const ALANLAR = {
    veri: ['olcu', 'log_olcek', 'calismalar', 'ozet', 'etkisizlik', 'sol_etiket', 'sag_etiket', 'baslik', 'kaynak'],
    calisma: ['ad', 'etki', 'alt', 'ust', 'agirlik'],
    ozet: ['etki', 'alt', 'ust', 'etiket'],
    kaynak: ['makale', 'sayfa', 'ad']
  };

  // Yerleşim (viewBox 0 0 160 90; öteki çizimlerle aynı ölçü, üstüne ekle:true ile şekil eklenebilir).
  const Y = { EN: 160, BOY: 90, adX: 3, grafikSol: 52, grafikSag: 112, sayiX: 157, baslikY: 5.2, ustY: 11.2,
    satirUst: 13.5, eksenY: 71, cizgiBoyu: 1.3, cizgiYaziY: 76, yonY: 81.2, altY: 87.4 };

  const sayi = (v) => {
    if (typeof v === 'number') return Number.isFinite(v) ? v : null;
    if (typeof v === 'string' && v.trim() !== '') { const n = Number(v); return Number.isFinite(n) ? n : null; }
    return null;
  };
  const yuvarla = (v) => +v.toFixed(3);
  const metin = (v) => (v == null ? '' : String(v)).trim();

  // Sayının tahtadaki yazımı: Türkçe ondalık virgül, eksi işareti "−". Varsayılan iki basamak.
  function sayiYaz(v, basamak) {
    const n = sayi(v);
    if (n === null) return '';
    const b = basamak == null ? 2 : basamak;
    let s = Math.abs(n).toFixed(b);
    if (Number(s) === 0) return s.replace('.', ',');
    return (n < 0 ? '−' : '') + s.replace('.', ',');
  }
  // Eksen çizgisinin yazısı: gereksiz sıfır yok (0,5 · 1 · 10 · −0,25).
  function cizgiYaz(v) {
    const s = String(+Math.abs(v).toFixed(4)).replace('.', ',');
    return (v < 0 && Number(s.replace(',', '.')) !== 0 ? '−' : '') + s;
  }
  function kisalt(s, enCok) {
    const h = Array.from(metin(s));
    return h.length <= enCok ? h.join('') : h.slice(0, Math.max(1, enCok - 1)).join('').trimEnd() + '…';
  }

  // ---- Verinin denetimi ve varsayılanları ----
  // Döner: { olcu, log, etkisizlik, calismalar: [{ad, etki, alt, ust, agirlik}], ozet, agirlikli, kaynak, uyarilar }
  // uyarilar: [{kod, ileti}]; kodlar tools/komut_denetle.py'deki kodlarla aynıdır.
  function hazirla(veri) {
    const u = [];
    const uyar = (kod, ileti) => u.push({ kod, ileti });
    const v = veri && typeof veri === 'object' && !Array.isArray(veri) ? veri : null;
    if (!v) { uyar('veri-yok', 'veri alanı yok'); }
    const d = v || {};
    let olcu = metin(d.olcu).toUpperCase();
    if (!OLCULER.includes(olcu)) {
      if (v) uyar('olcu', 'olcu ' + OLCULER.join('|') + ' olmalı');
      olcu = '';
    }
    const oran = ORAN_OLCULERI.includes(olcu);
    let log = typeof d.log_olcek === 'boolean' ? d.log_olcek : oran;
    let etkisizlik = sayi(d.etkisizlik);
    if (d.etkisizlik != null && etkisizlik === null) uyar('etkisizlik', 'etkisizlik sayı olmalı');
    if (etkisizlik === null) etkisizlik = oran || (!olcu && log) ? 1 : 0;
    if (log && etkisizlik <= 0) { uyar('etkisizlik', 'logaritmik eksende etkisizlik sıfırdan büyük olmalı'); etkisizlik = 1; }

    const uclu = (x, yer) => {
      const etki = sayi(x.etki), alt = sayi(x.alt), ust = sayi(x.ust);
      if (etki === null || alt === null || ust === null) { uyar('sayi', yer + ': etki, alt ve ust sayı olmalı'); return null; }
      if (log && (etki <= 0 || alt <= 0 || ust <= 0)) { uyar('log', yer + ': logaritmik eksende değerler sıfırdan büyük olmalı'); return null; }
      if (!(alt <= etki && etki <= ust)) { uyar('sira', yer + ': alt ≤ etki ≤ ust olmalı'); return null; }
      return { etki, alt, ust };
    };

    const calismalar = [];
    const ham = Array.isArray(d.calismalar) ? d.calismalar : [];
    if (v && !Array.isArray(d.calismalar)) uyar('calisma-yok', 'calismalar bir liste olmalı');
    ham.forEach((x, i) => {
      const yer = (i + 1) + '. çalışma';
      if (!x || typeof x !== 'object' || Array.isArray(x)) { uyar('calisma', yer + ': {ad, etki, alt, ust} olmalı'); return; }
      if (!metin(x.ad)) uyar('ad', yer + ': ad yok');
      const s = uclu(x, yer);
      if (!s) return;
      let agirlik = null;
      if (x.agirlik != null) {
        agirlik = sayi(x.agirlik);
        if (agirlik === null || agirlik <= 0) { uyar('agirlik', yer + ': agirlik sıfırdan büyük bir sayı olmalı'); agirlik = null; }
      }
      calismalar.push({ ad: metin(x.ad) || '?', etki: s.etki, alt: s.alt, ust: s.ust, agirlik });
    });
    if (Array.isArray(d.calismalar) && !calismalar.length) uyar('calisma-yok', 'çizilecek çalışma yok');
    if (calismalar.length > EN_COK_CALISMA) uyar('cok-calisma', calismalar.length + ' çalışma var; ' + EN_COK_CALISMA + '\'ten çoğu okunaklı çizilemez');
    const agirlikSayisi = calismalar.filter((c) => c.agirlik !== null).length;
    const agirlikli = calismalar.length > 0 && agirlikSayisi === calismalar.length;
    if (agirlikSayisi > 0 && !agirlikli) uyar('agirlik-eksik', 'agirlik bazı çalışmalarda yok; kareler eşit çizildi');

    let ozet = null;
    if (d.ozet != null) {
      if (typeof d.ozet !== 'object' || Array.isArray(d.ozet)) uyar('ozet', 'ozet {etki, alt, ust} olmalı');
      else {
        const s = uclu(d.ozet, 'ozet');
        if (s) ozet = Object.assign(s, { etiket: metin(d.ozet.etiket) || 'Özet' });
      }
    }

    let kaynak = null;
    if (d.kaynak != null) {
      const k = d.kaynak && typeof d.kaynak === 'object' && !Array.isArray(d.kaynak) ? d.kaynak : {};
      const sayfa = sayi(k.sayfa);
      if (metin(k.makale) && sayfa !== null && sayfa >= 1 && Number.isInteger(sayfa)) kaynak = { makale: metin(k.makale), sayfa, ad: metin(k.ad) || metin(k.makale) };
      else uyar('kaynak', 'kaynak {makale, sayfa} olmalı (sayfa 1 ya da büyük tam sayı); grafik taslak notuyla çizildi');
    }
    return { olcu, log, etkisizlik, calismalar, ozet, agirlikli, kaynak, uyarilar: u,
      baslik: metin(d.baslik), sol: metin(d.sol_etiket), sag: metin(d.sag_etiket) };
  }

  // ---- Eksen ----
  // Aralık, bütün nokta kestirimlerini, özetin güven aralığını ve etkisizlik çizgisini kapsar. Güven sınırları da
  // kapsanır; yalnız ötekilerden çok geniş bir aralık (ortanca genişliğin 1,5 katından fazla taşan uç) ekseni
  // ezmesin diye kesilir ve ucu okla gösterilir. Logaritmik eksen 0,1–10 ile sınırlıdır (nokta kestirimi bunun
  // dışındaysa 0,01–100); dışarıda kalan uç yine okla gösterilir.
  function eksen(h) {
    const T = h.log ? Math.log10 : (x) => x;
    const satirlar = h.calismalar.concat(h.ozet ? [h.ozet] : []);
    const noktalar = [T(h.etkisizlik)];
    for (const s of satirlar) noktalar.push(T(s.etki));
    if (h.ozet) noktalar.push(T(h.ozet.alt), T(h.ozet.ust));
    const genislikler = h.calismalar.map((s) => T(s.ust) - T(s.alt)).sort((a, b) => a - b);
    const ortanca = genislikler.length ? genislikler[Math.floor((genislikler.length - 1) / 2)] : 0;
    const cekirdekAlt = Math.min(...noktalar), cekirdekUst = Math.max(...noktalar);
    const pay = 1.5 * ortanca;
    let alt = cekirdekAlt, ust = cekirdekUst;
    for (const s of h.calismalar) {
      const a = T(s.alt), b = T(s.ust);
      if (a >= cekirdekAlt - pay - 1e-9) alt = Math.min(alt, a);
      if (b <= cekirdekUst + pay + 1e-9) ust = Math.max(ust, b);
    }
    let cizgiler;
    if (h.log) {
      const nokta = satirlar.map((s) => s.etki).concat([h.etkisizlik]);
      const genis = nokta.some((x) => x < 0.1 || x > 10);
      const aday = genis ? GENIS_LOG_CIZGILERI : LOG_CIZGILERI;
      const enAlt = Math.log10(aday[0]), enUst = Math.log10(aday[aday.length - 1]);
      alt = Math.max(alt, enAlt); ust = Math.min(ust, enUst);
      if (ust < alt) { alt = enAlt; ust = enUst; }
      // Uçlar bir çizgiye oturur: alt uç kendinden küçük ya da eşit en büyük çizgiye, üst uç tersine.
      let i0 = 0, i1 = aday.length - 1;
      for (let i = 0; i < aday.length; i++) if (Math.log10(aday[i]) <= alt + 1e-9) i0 = i;
      for (let i = aday.length - 1; i >= 0; i--) if (Math.log10(aday[i]) >= ust - 1e-9) i1 = i;
      if (i1 <= i0) { if (i0 > 0) i0 -= 1; else i1 = Math.min(aday.length - 1, i0 + 1); }
      cizgiler = aday.slice(i0, i1 + 1);
      alt = Math.log10(cizgiler[0]); ust = Math.log10(cizgiler[cizgiler.length - 1]);
    } else {
      let aralik = ust - alt;
      if (!(aralik > 0)) { aralik = Math.max(Math.abs(alt), 1) * 0.5; alt -= aralik / 2; ust += aralik / 2; aralik = ust - alt; }
      const kaba = aralik / 5, us = Math.pow(10, Math.floor(Math.log10(kaba))), k = kaba / us;
      const adim = (k <= 1 ? 1 : k <= 2 ? 2 : k <= 5 ? 5 : 10) * us;
      alt = Math.floor(alt / adim + 1e-9) * adim; ust = Math.ceil(ust / adim - 1e-9) * adim;
      cizgiler = [];
      for (let x = alt; x <= ust + adim * 1e-6; x += adim) cizgiler.push(+x.toFixed(10));
    }
    const sol = Y.grafikSol, sag = Y.grafikSag;
    const x = (deger) => sol + (T(deger) - alt) / (ust - alt) * (sag - sol);
    return { alt, ust, cizgiler, x, T, sol, sag, log: h.log,
      altDeger: h.log ? cizgiler[0] : alt, ustDeger: h.log ? cizgiler[cizgiler.length - 1] : ust };
  }

  // ---- Orman grafiği ----
  function ormanGrafigi(veri) {
    const h = hazirla(veri);
    const gruplar = [];
    const cerceve = [];
    gruplar.push({ ad: 'cerceve', shapes: cerceve });
    if (h.baslik) cerceve.push({ kind: 'text', x: Y.EN / 2, y: Y.baslikY, text: kisalt(h.baslik, 70), size: 4, anchor: 'middle', color: 'accent' });
    const alt = () => {
      const yazi = h.kaynak ? 'Kaynak: ' + kisalt(h.kaynak.ad, 60) + ', s. ' + h.kaynak.sayfa : TASLAK_YAZISI;
      return { ad: 'alt', shapes: [{ kind: 'text', x: Y.adX, y: Y.altY, text: yazi, size: 2.9, anchor: 'start', color: h.kaynak ? 'muted' : 'warn' }] };
    };
    if (!h.calismalar.length) {
      cerceve.push({ kind: 'text', x: Y.EN / 2, y: 44, text: 'Orman grafiği: çizilecek çalışma verisi yok', size: 4, anchor: 'middle', color: 'muted' });
      gruplar.push(alt());
      return { viewBox: '0 0 ' + Y.EN + ' ' + Y.BOY, gruplar, uyarilar: h.uyarilar, olcek: null, satirlar: [], taslak: !h.kaynak };
    }
    const e = eksen(h);
    const n = h.calismalar.length;
    const bosluk = h.ozet ? 0.6 : 0;                       // özetten önce yarım satır boşluk
    const satirSayisi = n + (h.ozet ? 1 : 0) + bosluk;
    const satirH = Math.min(7.5, (Y.eksenY - 2 - Y.satirUst) / satirSayisi);
    const punto = Math.max(2.3, Math.min(3.6, satirH * 0.74));
    const enCokHarf = Math.floor((Y.grafikSol - Y.adX - 3) / (punto * 0.52));
    const xE = e.x(h.etkisizlik);

    // Çerçeve: sütun başlıkları, etkisizlik çizgisi, eksen ve çizgileri, yön yazıları.
    cerceve.push({ kind: 'text', x: Y.adX, y: Y.ustY, text: 'Çalışma', size: 3, anchor: 'start', color: 'muted' });
    cerceve.push({ kind: 'text', x: Y.sayiX, y: Y.ustY, text: (h.olcu || 'Etki') + ' [alt; üst]', size: 3, anchor: 'end', color: 'muted' });
    cerceve.push({ kind: 'line', x1: e.sol, y1: Y.eksenY, x2: e.sag, y2: Y.eksenY, color: 'chalk', width: 0.35 });
    for (const c of e.cizgiler) {
      const cx = yuvarla(e.x(c));
      cerceve.push({ kind: 'line', x1: cx, y1: Y.eksenY, x2: cx, y2: Y.eksenY + Y.cizgiBoyu, color: 'chalk', width: 0.3 });
      cerceve.push({ kind: 'text', x: cx, y: Y.cizgiYaziY, text: cizgiYaz(c), size: 2.8, anchor: 'middle', color: 'chalk' });
    }
    cerceve.push({ kind: 'line', x1: yuvarla(xE), y1: Y.satirUst - 1, x2: yuvarla(xE), y2: Y.eksenY, color: 'muted', width: 0.35 });
    if (h.sol) cerceve.push({ kind: 'text', x: yuvarla(Math.max(xE - 2.5, e.sol + 6)), y: Y.yonY, text: kisalt(h.sol, 26), size: 2.9, anchor: 'end', color: 'muted' });
    if (h.sag) cerceve.push({ kind: 'text', x: yuvarla(Math.min(xE + 2.5, e.sag - 6)), y: Y.yonY, text: kisalt(h.sag, 26), size: 2.9, anchor: 'start', color: 'muted' });

    // Kare: alanı ağırlıkla orantılı (kenar = en büyük kenar × √(ağırlık / en büyük ağırlık)); ağırlık yoksa eşit.
    const enBuyukKenar = Math.min(4.6, satirH * 0.82);
    const enBuyukAgirlik = h.agirlikli ? Math.max(...h.calismalar.map((c) => c.agirlik)) : 1;
    const kenar = (c) => (h.agirlikli ? enBuyukKenar * Math.sqrt(c.agirlik / enBuyukAgirlik) : enBuyukKenar * 0.62);
    const okBoyu = Math.min(1.5, satirH * 0.3);
    const satirlar = [];
    const aralikYaz = (s) => sayiYaz(s.etki) + ' [' + sayiYaz(s.alt) + '; ' + sayiYaz(s.ust) + ']';

    h.calismalar.forEach((c, i) => {
      const y = yuvarla(Y.satirUst + satirH * (i + 0.5));
      const sh = [];
      const solTasar = e.T(c.alt) < e.alt - 1e-9, sagTasar = e.T(c.ust) > e.ust + 1e-9;
      // Uçlar grafiğin içine kırpılır (aralığın tamamı eksenin dışındaysa çizgi kenarda bir ok olarak kalır).
      const kirp = (deger) => Math.min(e.sag, Math.max(e.sol, e.x(deger)));
      const x1 = yuvarla(solTasar ? e.sol : kirp(c.alt)), x2 = yuvarla(sagTasar ? e.sag : kirp(c.ust));
      const noktaIcinde = e.T(c.etki) >= e.alt - 1e-9 && e.T(c.etki) <= e.ust + 1e-9;
      sh.push({ kind: 'text', x: Y.adX, y: yuvarla(y + punto * 0.35), text: kisalt(c.ad, enCokHarf), size: yuvarla(punto), anchor: 'start', color: 'chalk' });
      sh.push({ kind: 'line', x1, y1: y, x2, y2: y, color: 'chalk', width: 0.4 });
      if (solTasar) sh.push({ kind: 'path', d: `M${x1 + okBoyu},${yuvarla(y - okBoyu * 0.6)} L${x1},${y} L${x1 + okBoyu},${yuvarla(y + okBoyu * 0.6)} Z`, color: 'chalk', fill: 'chalk', opacity: 1, width: 0.3 });
      if (sagTasar) sh.push({ kind: 'path', d: `M${x2 - okBoyu},${yuvarla(y - okBoyu * 0.6)} L${x2},${y} L${x2 - okBoyu},${yuvarla(y + okBoyu * 0.6)} Z`, color: 'chalk', fill: 'chalk', opacity: 1, width: 0.3 });
      const k = yuvarla(kenar(c));
      const xm = e.x(c.etki);
      if (noktaIcinde) sh.push({ kind: 'rect', x: yuvarla(xm - k / 2), y: yuvarla(y - k / 2), w: k, h: k, color: 'info', fill: 'info', opacity: 0.9, width: 0.25 });
      sh.push({ kind: 'text', x: Y.sayiX, y: yuvarla(y + punto * 0.35), text: aralikYaz(c), size: yuvarla(punto), anchor: 'end', color: 'chalk' });
      gruplar.push({ ad: 'satir', shapes: sh });
      satirlar.push({ y, x1, x2, xm: yuvarla(Math.min(e.sag, Math.max(e.sol, xm))), kenar: noktaIcinde ? k : 0, solOk: solTasar, sagOk: sagTasar });
    });

    let elmas = null;
    if (h.ozet) {
      const y = yuvarla(Y.satirUst + satirH * (n + bosluk + 0.5));
      const yari = yuvarla(Math.min(2.4, satirH * 0.4));
      const kirp = (deger) => yuvarla(Math.min(e.sag, Math.max(e.sol, e.x(deger))));
      const xa = kirp(h.ozet.alt), xm = kirp(h.ozet.etki), xu = kirp(h.ozet.ust);
      elmas = { y, x1: xa, xm, x2: xu, yari };
      gruplar.push({ ad: 'ozet', shapes: [
        { kind: 'text', x: Y.adX, y: yuvarla(y + punto * 0.35), text: kisalt(h.ozet.etiket, enCokHarf), size: yuvarla(punto), anchor: 'start', color: 'accent' },
        { kind: 'path', d: `M${xa},${y} L${xm},${yuvarla(y - yari)} L${xu},${y} L${xm},${yuvarla(y + yari)} Z`, color: 'accent', fill: 'accent', opacity: 0.85, width: 0.3 },
        { kind: 'text', x: Y.sayiX, y: yuvarla(y + punto * 0.35), text: aralikYaz(h.ozet), size: yuvarla(punto), anchor: 'end', color: 'accent' }
      ] });
    }
    gruplar.push(alt());
    return { viewBox: '0 0 ' + Y.EN + ' ' + Y.BOY, gruplar, uyarilar: h.uyarilar, satirlar, elmas, taslak: !h.kaynak,
      olcek: { log: e.log, alt: e.altDeger, ust: e.ustDeger, cizgiler: e.cizgiler, sol: e.sol, sag: e.sag, etkisizlikX: yuvarla(xE),
        x: (deger) => yuvarla(e.x(deger)) },
      satirH, punto: yuvarla(punto), enBuyukKenar };
  }

  const SABLONLAR = {
    'orman-grafigi': { ad: 'Orman grafiği', kur: ormanGrafigi }
  };

  function kur(ad, veri) {
    const s = SABLONLAR[ad];
    return s ? s.kur(veri) : null;
  }
  // Bütün şekiller, çizim sırasıyla (çerçeve, satırlar, özet, alt yazı).
  function sekiller(ad, veri) {
    const k = kur(ad, veri);
    return k ? k.gruplar.flatMap((g) => g.shapes) : null;
  }

  AT.kavram = { SABLONLAR, kur, sekiller, hazirla, sayiYaz, cizgiYaz, TASLAK_YAZISI, OLCULER, ORAN_OLCULERI, FARK_OLCULERI,
    EN_COK_CALISMA, LOG_CIZGILERI, ALANLAR };
})(window.AT = window.AT || {});
